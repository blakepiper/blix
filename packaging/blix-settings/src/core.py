"""Runtime controls; Nix supplies defaults, services own their device state."""
import fcntl
from contextlib import closing, contextmanager
import hashlib
import json
import os
from pathlib import Path
import re
import select
import signal
import subprocess
import sys
import tempfile
import time

from display import (choose_rate, default_display, display_args, display_state_fingerprint,
                     mode_size, parse_outputs, preferred_mode, saved_display,
                     snapshot_display, validate_display)
from errors import SettingsError


TOOLS = json.loads((Path(__file__).parent / "tools.json").read_text()) if (Path(__file__).parent / "tools.json").exists() else {}


def command(name, *args, timeout=12):
    try:
        result = subprocess.run([TOOLS[name], *map(str, args)], capture_output=True,
                                text=True, timeout=timeout, env={**os.environ, "LC_ALL": "C"})
    except (OSError, subprocess.TimeoutExpired) as error:
        raise SettingsError(f"Could not run {name}: {error}") from error
    if result.returncode:
        raise SettingsError(result.stderr.strip() or f"{name} could not complete the change.")
    return result.stdout


def launch(name):
    try:
        subprocess.Popen([TOOLS[name]])
    except (KeyError, OSError) as error:
        raise SettingsError(f"Could not open {name}: {error}") from error


def config_root():
    return Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "blix"


def runtime_root():
    base = Path(os.environ.get("XDG_RUNTIME_DIR", tempfile.gettempdir()))
    root = base / f"blix-settings-{os.getuid()}"
    root.mkdir(mode=0o700, exist_ok=True)
    if root.stat().st_uid != os.getuid() or root.is_symlink():
        raise SettingsError("The settings runtime directory is not owned by this user.")
    root.chmod(0o700)
    return root


def read_json(path, default=None):
    try:
        return json.loads(Path(path).read_text())
    except FileNotFoundError:
        return {} if default is None else default
    except (OSError, ValueError) as error:
        raise SettingsError(f"Could not read {Path(path).name}: {error}") from error


def atomic_json(path, value):
    path = Path(path)
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(fd, "w") as stream:
            json.dump(value, stream, indent=2, ensure_ascii=False)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        Path(temporary).unlink(missing_ok=True)


@contextmanager
def lock_file(path, blocking=True):
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with path.open("a") as lock:
        flags = fcntl.LOCK_EX if blocking else fcntl.LOCK_EX | fcntl.LOCK_NB
        fcntl.flock(lock, flags)
        yield


class Preferences:
    def __init__(self, path=None):
        self.path = Path(path) if path else config_root() / "settings.json"

    def read(self):
        value = read_json(self.path)
        if not isinstance(value, dict) or value.get("version", 1) != 1:
            raise SettingsError("The saved settings format is not supported.")
        return value

    def update(self, key, value):
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with (self.path.parent / ".settings.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            state = self.read()
            if value is None:
                state.pop(key, None)
            else:
                state[key] = value
            state["version"] = 1
            atomic_json(self.path, state)


def defaults(path=None):
    return read_json(path or os.environ.get("BLIX_SETTINGS_DEFAULTS", config_root() / "defaults.json"))


def nightlight_settings(preferences=None):
    value = (preferences or Preferences()).read().get("nightlight", {"enabled": False, "intensity": 50})
    if (not isinstance(value, dict) or not isinstance(value.get("enabled"), bool)
            or type(value.get("intensity")) is not int or not 0 <= value["intensity"] <= 100):
        raise SettingsError("The saved night light setting is invalid.")
    return value


def run_nightlight():
    value = nightlight_settings()
    if value["enabled"]:
        temperature = 6500 - value["intensity"] * 40
        os.execv(TOOLS["gammastep"], [TOOLS["gammastep"], "-m", "randr", "-l", "0:0",
                                    "-t", f"{temperature}:{temperature}", "-P", "-r"])


def set_nightlight(enabled, intensity, preferences=None):
    if not isinstance(enabled, bool) or type(intensity) is not int or not 0 <= intensity <= 100:
        raise SettingsError("Choose a night light intensity between 0 and 100.")
    preferences = preferences or Preferences()
    previous = nightlight_settings(preferences)
    def apply():
        if not hyprland_session():
            command("systemctl", "--user", "restart", "blix-nightlight.service")
            return
        # Keep the daemon alive while dragging: restarting on each update
        # flashes neutral colors and eventually hits systemd's start limit.
        try:
            apply_hyprland_nightlight(preferences, attempts=1)
        except SettingsError:
            command("systemctl", "--user", "reset-failed", "blix-hyprsunset.service")
            command("systemctl", "--user", "start", "blix-hyprsunset.service")
            apply_hyprland_nightlight(preferences)
    preferences.update("nightlight", {"enabled": enabled, "intensity": intensity})
    try:
        apply()
    except SettingsError:
        preferences.update("nightlight", previous)
        try:
            apply()
        except SettingsError:
            pass
        raise


def apply_hyprland_nightlight(preferences=None, attempts=20):
    if "hyprctl" not in TOOLS:
        raise SettingsError("Hyprland night light controls are not available.")
    value = nightlight_settings(preferences)
    request = ("temperature", str(6500 - value["intensity"] * 40)) if value["enabled"] else ("identity",)
    error = None
    for attempt in range(attempts):
        try:
            command("hyprctl", "hyprsunset", *request, timeout=2)
            return
        except SettingsError as failure:
            error = failure
            if attempt < attempts - 1:
                time.sleep(0.1)
    raise error


def transparency_enabled(preferences=None):
    enabled = (preferences or Preferences()).read().get("transparency", False)
    if not isinstance(enabled, bool):
        raise SettingsError("The saved window transparency setting is invalid.")
    return enabled


def hyprland_session():
    desktop = os.environ.get("XDG_CURRENT_DESKTOP", "").lower().split(":")
    if os.environ.get("XDG_SESSION_TYPE") == "x11" or "i3" in desktop:
        return False
    if "hyprland" in desktop:
        return True
    if any(desktop):
        return False
    return (os.environ.get("BLIX_HYPRLAND_SESSION") == "1"
            or bool(os.environ.get("HYPRLAND_INSTANCE_SIGNATURE")))


def prepare_picom_configuration(enabled=None):
    if enabled is None:
        enabled = transparency_enabled()
    if not isinstance(enabled, bool):
        raise SettingsError("Window transparency must be on or off.")
    text = Path(__file__).with_name("picom.conf").read_text()
    marker = "# @blix-opacity-override@"
    if text.count(marker) != 1:
        raise SettingsError("The compositor configuration has no transparency override slot.")
    if not enabled:
        # The last matching rule wins, including over client opacity properties.
        text = text.replace(marker, ", { opacity = 1.0; opacity-override = true; }")
    path = runtime_root() / "picom.conf"
    fd, temporary = tempfile.mkstemp(prefix=".picom.conf.", dir=path.parent)
    try:
        with os.fdopen(fd, "w") as stream:
            stream.write(text)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        Path(temporary).unlink(missing_ok=True)
    return path


def set_transparency(enabled, preferences=None):
    if not isinstance(enabled, bool):
        raise SettingsError("Window transparency must be on or off.")
    if hyprland_session():
        raise SettingsError("Window transparency is configured by the Hyprland session.")
    preferences = preferences or Preferences()
    previous = transparency_enabled(preferences)
    prepare_picom_configuration(enabled)
    try:
        # ExecStartPre reads the saved preference when restarting Picom.
        preferences.update("transparency", True if enabled else None)
        command("systemctl", "--user", "restart", "blix-picom.service")
    except (SettingsError, OSError):
        preferences.update("transparency", True if previous else None)
        prepare_picom_configuration(previous)
        try:
            command("systemctl", "--user", "restart", "blix-picom.service")
        except SettingsError:
            pass
        raise


def outputs():
    # The regular table includes all refresh rates; verbose output has transforms.
    result = parse_outputs(command("xrandr", "--query"))
    transforms = {item["name"]: item for item in parse_outputs(command("xrandr", "--verbose"))}
    for item in result:
        other = transforms.get(item["name"], {})
        item["transform"] = other.get("transform", item["transform"])
        item["scale"] = other.get("scale", 1.0)
    return result


def display_state(backlight=True):
    state = {"outputs": outputs(), "brightness": None, "brightness_error": None,
             "transparency": transparency_enabled()}
    resources = command("xrdb", "-query")
    dpi = re.search(r"^Xft\.dpi:\s*([\d.]+)\s*$", resources, re.M)
    state["dpi"] = float(dpi[1]) if dpi else None
    if backlight:
        try:
            state["brightness"] = brightness()
        except SettingsError as error:
            state["brightness_error"] = str(error)
    return state


def session_state():
    query = command("xset", "q")
    keyboard = re.search(r"auto repeat delay:\s*(\d+)\s+repeat rate:\s*(\d+)", query)
    off = re.search(r"Standby:\s*\d+\s+Suspend:\s*\d+\s+Off:\s*(\d+)", query)
    if not keyboard:
        raise SettingsError("Could not read the X11 keyboard repeat settings.")
    return {"keyboard": {"delay": int(keyboard[1]), "rate": int(keyboard[2])},
            "blank_seconds": int(off[1]) if off and "DPMS is Enabled" in query else 0}


def input_state():
    return {"devices": input_devices(), "keyboard": session_state()["keyboard"]}


LOCK_DELAYS = {600: "10 minutes", 1800: "30 minutes", 3600: "1 hour", 0: "Never"}


def lock_delay(wayland=True, preferences=None):
    key = "hyprland_lock_seconds" if wayland else "i3_lock_seconds"
    seconds = (preferences or Preferences()).read().get(key, 600 if wayland else 0)
    if type(seconds) is not int or seconds not in LOCK_DELAYS:
        raise SettingsError("The saved automatic lock delay is invalid.")
    return seconds


def save_lock_delay(wayland, seconds, preferences):
    key = "hyprland_lock_seconds" if wayland else "i3_lock_seconds"
    if seconds is not None and seconds not in LOCK_DELAYS:
        raise SettingsError("Choose a valid automatic lock delay.")
    previous = preferences.read().get(key)

    def apply():
        if wayland:
            command("systemctl", "--user", "restart", "blix-hypridle.service")
        else:
            command("xset", "s", lock_delay(False, preferences) or "off")

    preferences.update(key, seconds)
    try:
        apply()
    except SettingsError:
        preferences.update(key, previous)
        apply()
        raise


def power_state():
    wayland = hyprland_session()
    state = {"batteries": batteries(), "lock_seconds": lock_delay(wayland)}
    if not wayland:
        state["blank_seconds"] = session_state()["blank_seconds"]
    state["power_profiles"] = {"available": False}
    if defaults().get("capabilities", {}).get("hasPowerProfiles", False):
        try:
            state["power_profiles"] = power_profiles()
        except SettingsError as error:
            state["power_profiles"]["error"] = str(error)
    return state


POWER_PROFILES = {
    "performance": ("Performance", "Maximum performance and turbo boost."),
    "balanced": ("Balanced", "Balance performance and battery life, with turbo available."),
    "power-saver": ("Power Saver", "Favor battery life and quieter operation; turbo is disabled."),
}
POWER_PROFILES_BUS = "org.freedesktop.UPower.PowerProfiles"
POWER_PROFILES_PATH = "/org/freedesktop/UPower/PowerProfiles"


def power_profile_call(method, *args):
    # Each worker owns its connection; never share the GTK radio adapters' bus.
    import dbus
    try:
        with closing(dbus.SystemBus(private=True)) as bus:
            proxy = bus.get_object(POWER_PROFILES_BUS, POWER_PROFILES_PATH, introspect=False)
            properties = dbus.Interface(proxy, "org.freedesktop.DBus.Properties")
            signature = "ssv" if method == "Set" else "s"
            return getattr(properties, method)(POWER_PROFILES_BUS, *args, signature=signature, timeout=4)
    except dbus.DBusException as error:
        raise SettingsError(f"Power mode control is unavailable: {error.get_dbus_message()}") from error


def power_profiles():
    properties = power_profile_call("GetAll")
    available = [str(item["Profile"]) for item in properties.get("Profiles", [])]
    active = str(properties.get("ActiveProfile", ""))
    if active not in POWER_PROFILES or active not in available:
        raise SettingsError("The power service reported an unknown mode.")
    return {"available": True, "active": active,
            "profiles": [profile for profile in POWER_PROFILES if profile in available]}


def set_power_profile(profile, preferences=None, persist=True):
    if not isinstance(profile, str) or profile not in POWER_PROFILES:
        raise SettingsError("Choose Performance, Balanced or Power Saver.")
    if profile not in power_profiles()["profiles"]:
        raise SettingsError("This power mode is not available on this device.")
    power_profile_call("Set", "ActiveProfile", profile)
    # tlp-pd acknowledges the request before its detached TLP process applies it.
    # Save only after the daemon confirms the new active profile.
    deadline = time.monotonic() + 8
    while power_profiles()["active"] != profile:
        if time.monotonic() >= deadline:
            raise SettingsError("The power service did not confirm the selected mode. Try again.")
        time.sleep(0.1)
    if persist:
        (preferences or Preferences()).update("power_mode", profile)


def restore_display(snapshot):
    available = outputs()
    names = {item["name"] for item in available if item["connected"]}
    restored = {"layout": "extend", "outputs": [item for item in snapshot["outputs"] if item["name"] in names]}
    active = [item for item in restored["outputs"] if item["enabled"] and item["mode"]]
    if not active:
        command("xrandr", *display_args(default_display(available)))
        return
    if not any(item["primary"] for item in active):
        active[0]["primary"] = True
    command("xrandr", *display_args(restored, snapshot=True))


def preview_display(request, input_stream=sys.stdin, output_stream=sys.stdout, seconds=15):
    """Separate watchdog: a dead GUI closes stdin and triggers immediate rollback."""
    root = runtime_root()
    marker = root / "display-preview.json"
    with (root / "display.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise SettingsError("Another display change is awaiting confirmation.") from error
        available = outputs()
        plan = validate_display(request["plan"], available)
        previous = snapshot_display(available)
        def interrupted(*_):
            raise SettingsError("The display preview was interrupted.")
        signal.signal(signal.SIGTERM, interrupted)
        signal.signal(signal.SIGINT, interrupted)
        atomic_json(marker, {"pid": os.getpid(), "expires": time.time() + seconds + 15})
        kept = False
        try:
            command("xrandr", *display_args(plan))
            deadline = time.monotonic() + seconds
            print(json.dumps({"ready": True, "seconds": seconds}), file=output_stream, flush=True)
            ready, _, _ = select.select([input_stream], [], [], max(0, deadline - time.monotonic()))
            answer = input_stream.readline().strip() if ready else "revert"
            if answer == "keep" and time.monotonic() <= deadline:
                Preferences().update("display", None if request.get("restore") else plan)
                kept = True
                (root / "display-cache.json").unlink(missing_ok=True)
        finally:
            try:
                if not kept:
                    restore_display(previous)
            finally:
                marker.unlink(missing_ok=True)
        print(json.dumps({"kept": kept}), file=output_stream, flush=True)


def apply_saved_display():
    root = runtime_root()
    marker = read_json(root / "display-preview.json")
    if marker and marker.get("expires", 0) > time.time():
        try:
            os.kill(int(marker["pid"]), 0)
            return 3
        except (ProcessLookupError, ValueError, KeyError):
            marker = {}
    saved = Preferences().read().get("display")
    if not saved:
        return 2
    available = outputs()
    fingerprint = hashlib.sha256(json.dumps([saved, [(item["name"], item["connected"], item["modes"])
        for item in available], os.environ.get("DISPLAY")], sort_keys=True).encode()).hexdigest()
    plan = saved_display(available, saved)
    cache = read_json(root / "display-cache.json")
    if (cache.get("fingerprint") == fingerprint
            and cache.get("state") == display_state_fingerprint(available)):
        return 0
    if plan["layout"] == "mirror" and cache.get("fingerprint") != fingerprint:
        # Preserve the existing dock-link recovery policy on a new topology.
        # The fingerprint prevents resetting again for duplicate notifications.
        for item in plan["outputs"]:
            if item["enabled"] and not item["primary"]:
                command("xrandr", "--output", item["name"], "--off")
                try:
                    command("xrandr", "--output", item["name"], "--set", "max bpc", 8)
                except SettingsError:
                    pass  # Older connectors may not expose this link property.
    try:
        command("xrandr", *display_args(plan))
    except SettingsError:
        # Dock bandwidth can reject an advertised maximum. Let XRandR choose
        # timings independently at each output's requested resolution.
        args = display_args(plan)
        retry, index = [], 0
        while index < len(args):
            if args[index] == "--rate":
                index += 2
            else:
                retry.append(args[index])
                index += 1
        command("xrandr", *retry)
    atomic_json(root / "display-cache.json", {"fingerprint": fingerprint,
                                               "state": display_state_fingerprint(outputs())})
    return 0


def input_devices():
    devices = []
    for line in command("xinput", "--list", "--short").splitlines():
        match = re.search(r"(.+?)\s+id=(\d+).*slave\s+pointer", line)
        if not match:
            continue
        name = match[1].strip(" ⎜⎡⎣↳\t")
        properties = command("xinput", "list-props", match[2])
        props = {}
        for row in properties.splitlines():
            prop = re.match(r"\s+(.+?) \(\d+\):\s*(.*)", row)
            if prop:
                props[prop[1]] = prop[2]
        if "libinput Accel Speed" not in props:
            continue
        # A tablet or pointing stick is not an ordinary mouse. Do not offer
        # scrolling overrides that bypass Blix's device-specific Xorg rules.
        touchpad = "libinput Tapping Enabled" in props
        natural = "libinput Natural Scrolling Enabled" in props and (touchpad or
            not any(word in name.lower() for word in ("trackpoint", "pointing stick", "tablet", "stylus")))
        product = props.get("Device Product ID", name)
        devices.append({"id": match[2], "name": name, "key": f"{name}|{product}", "touchpad": touchpad,
                        "speed": float(props["libinput Accel Speed"].split(",")[0]),
                        "natural": props.get("libinput Natural Scrolling Enabled", "0") == "1" if natural else None,
                        "tapping": props.get("libinput Tapping Enabled") == "1" if touchpad else None})
    return devices


def set_input(device, values):
    allowed = {"speed": ("libinput Accel Speed", lambda value: isinstance(value, (float, int)) and -1 <= value <= 1),
               "natural": ("libinput Natural Scrolling Enabled", lambda value: isinstance(value, bool)),
               "tapping": ("libinput Tapping Enabled", lambda value: isinstance(value, bool))}
    for key, value in values.items():
        if key not in allowed or not allowed[key][1](value):
            raise SettingsError("The saved pointing-device setting is invalid.")
        if key != "speed" and device.get(key) is None:
            continue
        command("xinput", "set-prop", device["id"], allowed[key][0], int(value) if isinstance(value, bool) else value)


def apply_input_preferences():
    saved = Preferences().read().get("input_devices", {})
    if not saved:
        return
    for device in input_devices():
        if device["key"] in saved:
            with restore_setting(device["key"]):
                set_input(device, saved[device["key"]])


@contextmanager
def restore_setting(name):
    """A missing device or unavailable backend must not abort the rest of login."""
    try:
        yield
    except SettingsError as error:
        print(f"Could not restore {name}: {error}", file=sys.stderr)


def apply_session_preferences():
    saved = Preferences().read()
    keyboard = saved.get("keyboard")
    if keyboard is not None:
        with restore_setting("keyboard repeat"):
            if not isinstance(keyboard, dict):
                raise SettingsError("Expected a keyboard settings object.")
            delay, rate = keyboard.get("delay"), keyboard.get("rate")
            if type(delay) is not int or not 0 <= delay <= 65535 or type(rate) is not int or not 1 <= rate <= 1000:
                raise SettingsError("The saved keyboard repeat setting is invalid.")
            command("xset", "r", "rate", delay, rate)
    if "i3_lock_seconds" in saved:
        with restore_setting("automatic lock"):
            command("xset", "s", lock_delay(False) or "off")
    blank = saved.get("blank_seconds")
    if blank is not None:
        with restore_setting("screen-off timer"):
            if type(blank) is not int or not 0 <= blank <= 86400:
                raise SettingsError("The saved screen-off timer is invalid.")
            command("xset", "+dpms")
            command("xset", "dpms", 0, 0, blank)
    with restore_setting("input devices"):
        apply_input_preferences()

    profile = saved.get("power_mode")
    if profile is not None and defaults().get("capabilities", {}).get("hasPowerProfiles", False):
        with restore_setting("power mode"):
            set_power_profile(profile, persist=False)


def watch_input():
    apply_input_preferences()
    process = subprocess.Popen([TOOLS["udevadm"], "monitor", "--udev", "--property", "--subsystem-match=input"],
                               stdout=subprocess.PIPE, text=True)
    def stop(*_):
        process.terminate()
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    event = {}
    try:
        for line in process.stdout:
            line = line.strip()
            if not line:
                if event.get("ACTION") == "add" and event.get("DEVNAME", "").startswith("/dev/input/event"):
                    time.sleep(0.8)
                    try:
                        apply_input_preferences()
                    except SettingsError as error:
                        print(error, file=sys.stderr)
                event = {}
            elif "=" in line:
                key, value = line.split("=", 1)
                event[key] = value
    finally:
        process.terminate()
        process.wait(timeout=5)


def audio_state():
    def devices(kind):
        result = []
        for item in json.loads(command("pactl", "--format=json", "list", kind)):
            if kind == "sources" and (item.get("name", "").endswith(".monitor") or
                                     item.get("properties", {}).get("device.class") == "monitor"):
                continue
            volumes = [channel["value"] for channel in item.get("volume", {}).values()]
            result.append({"name": item["name"], "description": item.get("description", item["name"]),
                           "volume": round(sum(volumes) / len(volumes) / 65536 * 100) if volumes else 0,
                           "mute": item.get("mute", False)})
        return result
    return {"sinks": devices("sinks"), "sources": devices("sources"),
            "sink": command("pactl", "get-default-sink").strip(),
            "source": command("pactl", "get-default-source").strip()}


def brightness():
    result = command("brightnessctl", "--class=backlight", "--machine-readable").strip().split(",")
    return int(result[3].rstrip("%")) if len(result) >= 4 else None


def batteries():
    result = []
    for path in Path("/sys/class/power_supply").glob("*"):
        def read(name):
            try:
                return (path / name).read_text().strip()
            except OSError:
                return ""
        if read("type") != "Battery" or read("scope") == "Device":
            continue
        result.append({"name": path.name, "capacity": read("capacity"), "status": read("status"),
                       "charge_limit": read("charge_control_end_threshold")})
    return result
