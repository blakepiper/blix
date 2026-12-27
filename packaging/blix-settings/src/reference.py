"""Read-only system information and i3 shortcut reference for Blix Settings."""
import os
from pathlib import Path
import re
import shutil


def system_info(session):
    info = {}
    for line in Path("/etc/os-release").read_text().splitlines():
        if "=" in line:
            key, value = line.split("=", 1)
            info[key] = value.strip('"')
    memory = re.search(r"MemTotal:\s+(\d+)", Path("/proc/meminfo").read_text())
    cpu = re.search(r"(?:model name|Hardware)\s*:\s*(.+)", Path("/proc/cpuinfo").read_text())
    disk = shutil.disk_usage("/")
    return [("System", info.get("PRETTY_NAME", "NixOS")), ("Device", os.uname().nodename),
            ("Kernel", os.uname().release), ("Processor", cpu[1] if cpu else os.uname().machine),
            ("Memory", f"{int(memory[1]) / 1024 ** 2:.1f} GiB" if memory else "Unknown"),
            ("Storage available", f"{disk.free / 1024 ** 3:.1f} / {disk.total / 1024 ** 3:.1f} GiB"),
            ("Session", session), ("Blix Settings", "0.1.0")]


def shortcut_reference(path=None):
    """Read i3 bindings without running their commands."""
    candidate = Path(path) if path else Path(__file__).with_name("shortcuts.i3")
    if not candidate.is_file():
        candidate = Path(__file__).with_name("shortcuts.i3")
    result = []
    for line in candidate.read_text().splitlines():
        match = re.match(r"bindsym (?:--release )?(\S+) (.+)", line)
        if not match:
            continue
        key, action = match.groups()
        key = key.replace("$mod", "Alt").replace("+", " + ")
        if action.startswith("exec "):
            command = action.removeprefix("exec ").removeprefix("--no-startup-id ")
            name = Path(command.split()[0]).name.strip("@")
            action = {"maim": "Screenshot", "dmenu_run": "Launcher", "loginctl": "Lock screen",
                      "settings": "Blix Settings", "clipmenu": "Clipboard history"}.get(name, name.replace("-", " ").title())
        result.append((key, action))
    return result
