import argparse
import json
import os
import sys

from core import nightlight_settings, set_nightlight, SettingsError, command, power_profiles, set_power_profile, run_nightlight, apply_hyprland_nightlight, apply_saved_display, apply_session_preferences, prepare_picom_configuration, preview_display, watch_input


def main(gui=True):
    parser = argparse.ArgumentParser(description="Blix desktop settings")
    parser.add_argument("action", nargs="?", choices=["watch-hyprland", "lock-delay", "display-hotplug", "apply-session", "watch-input", "display-preview", "prepare-picom", "apply-hyprland-nightlight", "nightlight", "nightlight-level", "power-mode"])
    parser.add_argument("profile", nargs="?", choices=["performance", "balanced", "power-saver"])
    parser.add_argument("--intensity", type=int, help="Night light warmth from 0 (off) to 100")
    parser.add_argument("--demo", action="store_true", help="Preview the interface with simulated devices; changes stay in memory")
    parser.add_argument("--page", choices=["display", "wallpaper", "timezone", "audio", "network", "bluetooth", "power", "input", "shortcuts", "about"])
    args = parser.parse_args()
    try:
        if gui:
            from ui import Application
            sys.exit(Application(demo=args.demo).run([sys.argv[0]] + ([args.page] if args.page else [])))
        if args.action == "watch-hyprland":
            import hyprland
            hyprland.watch_session()
        elif args.action == "lock-delay":
            from core import lock_delay
            print(lock_delay())
        elif args.action == "display-hotplug":
            sys.exit(apply_saved_display())
        elif args.action == "apply-session":
            if os.environ.get("DISPLAY"):
                apply_session_preferences()
        elif args.action == "watch-input":
            if os.environ.get("DISPLAY"):
                watch_input()
        elif args.action == "display-preview":
            import core
            import hyprland
            backend = hyprland if core.hyprland_session() else core
            backend.preview_display(json.loads(sys.stdin.readline()))
        elif args.action == "nightlight":
            run_nightlight()
        elif args.action == "nightlight-level":
            if args.intensity is None:
                value = nightlight_settings()
                print(value["intensity"] if value["enabled"] else 0)
            else:
                # Zero means off, not forgetting the warmth to restore next time.
                intensity = args.intensity if args.intensity != 0 else nightlight_settings()["intensity"] or 50
                set_nightlight(args.intensity > 0, intensity)
        elif args.action == "prepare-picom":
            prepare_picom_configuration()
        elif args.action == "apply-hyprland-nightlight":
            apply_hyprland_nightlight()
        elif args.action == "power-mode":
            if args.profile:
                set_power_profile(args.profile)
            else:
                print(power_profiles()["active"])
        else:
            parser.error("a runtime action is required")
    except (SettingsError, ValueError, OSError) as error:
        print(str(error), file=sys.stderr)
        if (args.action == "power-mode" and args.profile) or args.action == "nightlight-level":
            try:
                command("notify-send", "--urgency=critical", "Setting could not be changed", str(error))
            except SettingsError:
                pass
        sys.exit(1)


if __name__ == "__main__":
    main(gui="--runtime" not in sys.argv)
