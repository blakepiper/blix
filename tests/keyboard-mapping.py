"""Compile workstation maps and check their actual modifier symbols."""
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile


settings = json.loads(Path(sys.argv[1]).read_text())
assert not any("altwin:swap_alt_win" in rule for rule in settings["inputClassSections"]), \
    "Xorg must not apply the swap a second time"
assert "altwin:swap_alt_win" not in settings["options"], "Global layout would remap laptop Win"
with tempfile.TemporaryDirectory() as directory:
    hwdb_dir = Path(directory) / "etc/udev/hwdb.d"
    hwdb_dir.mkdir(parents=True)
    (hwdb_dir / "90-blix-keyboard.hwdb").write_text(settings["hwdb"])
    subprocess.run(["systemd-hwdb", "--root", directory, "--strict", "update"], check=True)

    def query(identity):
        result = subprocess.run(["systemd-hwdb", "--root", directory, "query", identity],
                                text=True, capture_output=True)
        return dict(line.split("=", 1) for line in result.stdout.splitlines())

    mapping = query("evdev:input:b0003v1FC9pE8C7e0100-e0,1,k")
    assert mapping == {
        "KEYBOARD_KEY_700e2": "leftmeta", "KEYBOARD_KEY_700e3": "leftalt",
        "KEYBOARD_KEY_700e6": "rightmeta", "KEYBOARD_KEY_700e7": "rightalt",
    }, mapping
    assert not query("evdev:input:b0003v046DpC08Be0111-e0,1,k"), "Other USB keyboards must not match"
    assert not query("evdev:input:b0011v0001p0001eAB41-e0,1,k"), "Built-in keyboard must not match"
    assert not query("evdev:input:b0005v1FC9pE8C7e0100-e0,1,k"), "Bluetooth must not match"


def compile_keymap(layout, options, configuration=settings, include=None):
    return subprocess.check_output([
        "xkbcli", "compile-keymap", "--rules", "evdev",
        *(["--include", str(include), "--include-defaults"] if include else []),
        "--model", configuration["model"], "--layout", layout,
        "--variant", configuration["variant"], "--options", options,
    ], text=True)


def check_key(keymap, name, symbol):
    key = re.search(r"key\s+<" + name + r">\s*\{(.*?)\};", keymap, re.S)
    assert key, f"Missing key {name}"
    symbols = re.search(r"symbols\[[^\]]+\]\s*=\s*\[\s*(\w+)", key.group(1))
    if not symbols:
        symbols = re.search(r"^\s*\[\s*(\w+)", key.group(1), re.M)
    assert symbols and symbols.group(1) == symbol, f"{name} did not resolve to {symbol}"


builtin = compile_keymap(settings["layout"], settings["options"])
# Resolve the remapped kernel modifier keycodes through the same XKB map used
# by Xorg, checking both sides of the physical Alt/Win positions.
keycode_names = {"leftmeta": "LWIN", "rightmeta": "RWIN", "leftalt": "LALT", "rightalt": "RALT"}
for suffix, alt_scan, win_scan in (("L", "700e2", "700e3"), ("R", "700e6", "700e7")):
    check_key(builtin, suffix + "WIN", "Super_" + suffix)
    check_key(builtin, suffix + "ALT", "Alt_" + suffix)
    check_key(builtin, keycode_names[mapping["KEYBOARD_KEY_" + alt_scan]], "Super_" + suffix)
    check_key(builtin, keycode_names[mapping["KEYBOARD_KEY_" + win_scan]], "Alt_" + suffix)
print("PASS X11 built-in Win stays Super and mechanical Cmd maps to Super")
check_key(builtin, "TLDE", "grave")

# Hyprland runs after hwdb. The same key that invokes i3 shortcuts must
# invoke Super bindings, even on the USB keyboard with Mac-mode firmware.
options = re.findall(r'\bkb_options\s*=\s*"([^"]*)"', settings["hyprland"])
assert options == ["altwin:swap_lalt_lwin"], options
hyprland = compile_keymap(settings["layout"], options[0])
check_key(hyprland, "LALT", "Super_L")
check_key(hyprland, "LWIN", "Alt_L")
check_key(hyprland, "RALT", "Alt_R")
check_key(hyprland, "RWIN", "Super_R")
check_key(hyprland, keycode_names[mapping["KEYBOARD_KEY_700e3"]], "Super_L")
check_key(hyprland, keycode_names[mapping["KEYBOARD_KEY_700e2"]], "Alt_L")
print("PASS Hyprland uses Left Alt for Super bindings and leaves right modifiers alone")
