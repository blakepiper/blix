"""Display parsing, layout planning and validation."""
import fnmatch
import hashlib
import json
import math
import os
import re

from errors import SettingsError


def parse_outputs(query):
    """Parse XRandR's mode table and transform, excluding property/EDID text."""
    outputs, current = [], None
    lines = query.splitlines()
    for index, line in enumerate(lines):
        match = re.match(r"^(\S+) (connected|disconnected)\b(.*)", line)
        if match:
            name, status, tail = match.groups()
            geometry = re.search(r"(\d+)x(\d+)([+-]\d+)([+-]\d+)", tail)
            rotation = re.search(r"\b(normal|left|right|inverted)\s+\(", tail)
            current = {"name": name, "connected": status == "connected", "enabled": bool(geometry),
                       "primary": bool(re.search(r"\bprimary\b", tail)), "modes": {},
                       "mode": None, "rate": None, "rotation": rotation.group(1) if rotation else "normal",
                       "x": int(geometry[3]) if geometry else 0, "y": int(geometry[4]) if geometry else 0,
                       "scale": 1.0, "transform": "1,0,0,0,1,0,0,0,1", "preferred": None}
            outputs.append(current)
        elif current and re.match(r"^\s+Transform:", line):
            matrix = line.split(":", 1)[1].split() + lines[index + 1].split() + lines[index + 2].split()
            if len(matrix) == 9:
                try:
                    values = list(map(float, matrix))
                    current["transform"] = ",".join(matrix)
                    if values[0] > 0:
                        current["scale"] = round(1 / values[0], 3)
                except ValueError:
                    pass
        elif current:
            mode = re.match(r"^\s+(\d+x\d+)\s+([\d.+*\s]+)$", line)
            if mode:
                rates = []
                for token in mode[2].split():
                    numeric = token.rstrip("*+")
                    if re.fullmatch(r"\d+(?:\.\d+)?", numeric):
                        rates.append(numeric)
                        if "*" in token:
                            current["mode"], current["rate"] = mode[1], numeric
                        if "+" in token:
                            current["preferred"] = mode[1]
                if rates:
                    current["modes"][mode[1]] = rates
    return outputs


def mode_size(mode, rotation="normal", scale=1):
    width, height = map(int, mode.split("x"))
    if rotation in ("left", "right"):
        width, height = height, width
    return max(1, round(width / scale)), max(1, round(height / scale))


def preferred_mode(output, wanted=None):
    modes = output["modes"]
    if not modes:
        raise SettingsError(f"{output['name']} has no advertised display modes.")
    return wanted if wanted in modes else output.get("preferred") or next(iter(modes))


def choose_rate(output, mode, wanted=None):
    rates = output["modes"][mode]
    return wanted if wanted in rates else max(rates, key=float)


def default_display(available, display=None, *, layout=None):
    display = display or {
        "layout": os.environ.get("BLIX_DISPLAY_LAYOUT", "extend"),
        "primaryOutput": os.environ.get("BLIX_PRIMARY_OUTPUT", ""),
        "primaryRotation": os.environ.get("BLIX_PRIMARY_ROTATION", "normal"),
        "externalOutput": os.environ.get("BLIX_EXTERNAL_OUTPUT", ""),
        "additionalExternalOutputs": os.environ.get("BLIX_ADDITIONAL_EXTERNAL_OUTPUTS", "").split(),
        "mirrorMode": os.environ.get("BLIX_MIRROR_MODE", "1920x1080"),
        "mirrorRate": os.environ.get("BLIX_MIRROR_RATE") or None,
        "primaryScaleFrom": os.environ.get("BLIX_PRIMARY_SCALE_FROM") or None,
    }
    connected = [item for item in available if item["connected"] and item["modes"]]
    if not connected:
        raise SettingsError("No connected displays were found.")
    primary = next((item for item in connected if item["name"] == display.get("primaryOutput")), connected[0])
    connected = [primary] + [item for item in connected if item is not primary]
    patterns = [display.get("externalOutput") or ""] + display.get("additionalExternalOutputs", [])
    mirrored = (layout or display.get("layout")) == "mirror" and any(
        item != primary and any(fnmatch.fnmatchcase(item["name"], pattern) for pattern in patterns) for item in connected)
    selected = connected if not mirrored else [primary] + [item for item in connected if item != primary and
        any(fnmatch.fnmatchcase(item["name"], pattern) for pattern in patterns)]
    common = set.intersection(*(set(item["modes"]) for item in selected)) if mirrored else set()
    mirror_mode = display.get("mirrorMode")
    if mirrored and mirror_mode not in common:
        if not common:
            raise SettingsError("The displays have no common resolution for mirroring.")
        mirror_mode = max(common, key=lambda mode: math.prod(map(int, mode.split("x"))))
    plan, x = [], 0
    for item in connected:
        enabled = item in selected
        mode = preferred_mode(item, mirror_mode if mirrored else None)
        rotation = display.get("primaryRotation", "normal") if item == primary else "normal"
        scale = 1.0
        if item == primary and not mirrored and display.get("primaryScaleFrom"):
            logical_width = int(display["primaryScaleFrom"].split("x")[0])
            scale = mode_size(mode, rotation)[0] / logical_width
        plan.append({"name": item["name"], "enabled": enabled, "primary": item == primary,
                     "mode": mode, "rate": choose_rate(item, mode, display.get("mirrorRate") if mirrored else None),
                     "rotation": rotation, "scale": scale, "x": 0 if mirrored else x, "y": 0})
        if enabled and not mirrored:
            x += mode_size(mode, rotation, scale)[0]
    return {"layout": "mirror" if mirrored else "extend", "outputs": plan}


def validate_display(plan, available):
    if not isinstance(plan, dict) or plan.get("layout") not in ("mirror", "extend"):
        raise SettingsError("Choose a valid display layout.")
    actual = {item["name"]: item for item in available if item["connected"]}
    enabled, names = [], set()
    for item in plan.get("outputs", []):
        name = item.get("name")
        if name in names or name not in actual:
            raise SettingsError("The connected displays changed. Refresh and try again.")
        names.add(name)
        if not item.get("enabled"):
            continue
        if item.get("mode") not in actual[name]["modes"]:
            raise SettingsError(f"{name} does not advertise this resolution.")
        if str(item.get("rate")) not in actual[name]["modes"][item["mode"]]:
            raise SettingsError(f"{name} does not advertise this refresh rate at the selected resolution.")
        if item.get("rotation") not in ("normal", "left", "right", "inverted"):
            raise SettingsError("Choose a valid display rotation.")
        if not isinstance(item.get("scale"), (int, float)) or not 0.5 <= item["scale"] <= 4:
            raise SettingsError("Display scale must be between 50% and 400%.")
        if any(not isinstance(item.get(axis), int) or not 0 <= item[axis] <= 16384 for axis in ("x", "y")):
            raise SettingsError("Display positions must be between 0 and 16384 pixels.")
        enabled.append(item)
    if not enabled or sum(bool(item.get("primary")) for item in enabled) != 1:
        raise SettingsError("Enable at least one display and choose one enabled primary display.")
    if plan["layout"] == "mirror" and len({item["mode"] for item in enabled}) != 1:
        raise SettingsError("Mirrored displays must use the same resolution; refresh rates can differ.")
    return plan


def display_args(plan, snapshot=False):
    args = []
    for item in plan["outputs"]:
        args += ["--output", item["name"]]
        if not item["enabled"]:
            args += ["--off"]
            continue
        args += ["--mode", item["mode"], "--rate", str(item["rate"]), "--rotate", item["rotation"]]
        if snapshot:
            args += ["--transform", item.get("transform", "1,0,0,0,1,0,0,0,1")]
        else:
            width, height = mode_size(item["mode"], item["rotation"], item["scale"])
            args += ["--scale-from", f"{width}x{height}"]
        x, y = (0, 0) if plan.get("layout") == "mirror" else (item["x"], item["y"])
        args += ["--pos", f"{x}x{y}"]
        if item["primary"]:
            args += ["--primary"]
    return args


def snapshot_display(available):
    plan = {"layout": "extend", "outputs": [dict(item) for item in available if item["connected"]]}
    active = [item for item in plan["outputs"] if item["enabled"]]
    if active and not any(item["primary"] for item in active):
        active[0]["primary"] = True
    return plan


def display_state_fingerprint(available):
    return hashlib.sha256(json.dumps([(item["name"], item["connected"], item["enabled"],
        item.get("mode"), item.get("rate"), item.get("rotation"), item.get("scale"),
        item.get("x"), item.get("y"), item.get("primary"), item.get("transform")) for item in available],
        sort_keys=True).encode()).hexdigest()


def saved_display(available, saved):
    """Keep per-connector choices; new dock connectors get advertised defaults."""
    if saved.get("layout") not in ("mirror", "extend"):
        raise SettingsError("The saved display layout is invalid.")
    # Seed connector defaults without requiring a common mode before we know
    # which outputs the saved layout actually enables.
    base = default_display(available, layout="extend")
    base["layout"] = saved["layout"]
    by_name = {item["name"]: item for item in saved.get("outputs", [])}
    actual_by_name = {item["name"]: item for item in available}
    new = []
    right = 0
    for item in base["outputs"]:
        actual = actual_by_name[item["name"]]
        remembered = by_name.get(item["name"])
        if not remembered:
            item.update(enabled=True, primary=False, y=0)
            if base["layout"] == "mirror":
                item["scale"] = 1.0
            new.append(item)
            continue
        item.update({key: remembered[key] for key in ("enabled", "primary", "rotation", "scale", "x", "y")})
        item["mode"] = preferred_mode(actual, remembered.get("mode"))
        item["rate"] = choose_rate(actual, item["mode"], remembered.get("rate"))
        if item["enabled"]:
            right = max(right, item["x"] + mode_size(item["mode"], item["rotation"], item["scale"])[0])
    for item in new:
        item["x"] = right
        right += mode_size(item["mode"], item["rotation"], item["scale"])[0]
    active = [item for item in base["outputs"] if item["enabled"]]
    if not active:
        base["outputs"][0]["enabled"] = True
        active = [base["outputs"][0]]
    primary = next((item for item in active if item["primary"]), active[0])
    for item in base["outputs"]:
        item["primary"] = item is primary
    if base["layout"] == "mirror":
        common = set.intersection(*(set(actual_by_name[item["name"]]["modes"]) for item in active))
        if not common:
            raise SettingsError("The connected displays have no common mirror resolution.")
        mode = primary["mode"] if primary["mode"] in common else max(common, key=lambda name: math.prod(map(int, name.split("x"))))
        for item in active:
            actual = actual_by_name[item["name"]]
            item.update(mode=mode, rate=choose_rate(actual, mode, item["rate"]), x=0, y=0)
    return validate_display(base, available)
