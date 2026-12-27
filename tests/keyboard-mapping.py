"""Compile workstation maps and check their actual modifier symbols."""
import json
from pathlib import Path
import re
import subprocess
import sys


settings = json.loads(Path(sys.argv[1]).read_text())
assert not any("altwin:swap_alt_win" in rule for rule in settings["inputClassSections"]), \
    "Xorg must not apply the swap a second time"
assert "altwin:swap_alt_win" not in settings["options"], "Global layout would remap laptop Win"


def compile_keymap(layout, options):
    return subprocess.check_output([
        "xkbcli", "compile-keymap", "--rules", "evdev",
        "--model", settings["model"], "--layout", layout,
        "--variant", settings["variant"], "--options", options,
    ], text=True)


def check_key(keymap, name, symbol):
    key = re.search(r"key\s+<" + name + r">\s*\{(.*?)\};", keymap, re.S)
    assert key, f"Missing key {name}"
    symbols = re.search(r"symbols\[[^\]]+\]\s*=\s*\[\s*(\w+)", key.group(1))
    if not symbols:
        symbols = re.search(r"^\s*\[\s*(\w+)", key.group(1), re.M)
    assert symbols and symbols.group(1) == symbol, f"{name} did not resolve to {symbol}"


builtin = compile_keymap(settings["layout"], settings["options"])
for suffix in ("L", "R"):
    check_key(builtin, suffix + "WIN", "Super_" + suffix)
    check_key(builtin, suffix + "ALT", "Alt_" + suffix)
check_key(builtin, "TLDE", "grave")
print("PASS X11 keeps standard Alt and Super keys")

options = re.findall(r'\bkb_options\s*=\s*"([^"]*)"', settings["hyprland"])
assert options == ["altwin:swap_lalt_lwin"], options
hyprland = compile_keymap(settings["layout"], options[0])
check_key(hyprland, "LALT", "Super_L")
check_key(hyprland, "LWIN", "Alt_L")
check_key(hyprland, "RALT", "Alt_R")
check_key(hyprland, "RWIN", "Super_R")
print("PASS Hyprland uses Left Alt for Super bindings and leaves right modifiers alone")
