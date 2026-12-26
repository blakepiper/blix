{ pkgs, fixture, lib }:
let
  cfg = (fixture { profile = ../profiles/laptop.nix; }).config;
  picker = cfg.services.displayManager.sddm.settings;
  i3 = cfg.home-manager.users.przvl.xdg.configFile."i3/config".text;
in
assert lib.hasInfix "set $mod Mod1" i3;
assert lib.hasInfix "/bin/autotiling-rs" i3;
assert cfg.programs.i3lock.enable;
assert !cfg.programs.kde-pim.enable;
assert cfg.services.displayManager.sddm.theme == "breeze";
assert builtins.elem pkgs.kdePackages.elisa cfg.environment.plasma6.excludePackages;
pkgs.runCommand "session-picker-checks" { nativeBuildInputs = [ pkgs.i3 pkgs.desktop-file-utils ]; } ''
  set -- ${picker.X11.SessionDir}/*.desktop ${picker.Wayland.SessionDir}/*.desktop
  test "$#" = 3
  for entry in "$@"; do
    test -s "$entry"
    case "$entry" in
      */plasma.desktop) continue ;;
      */i3.desktop) name=start-blix-i3 ;;
      */hyprland.desktop) name=start-blix-hyprland ;;
      *) exit 1 ;;
    esac
    # DesktopNames is an SDDM session key outside the application entry spec.
    grep -Eq "^DesktopNames=(i3|Hyprland)$" "$entry"
    sed "/^DesktopNames=/d" "$entry" > session.desktop
    desktop-file-validate session.desktop
    launcher=$(sed -n 's/^Exec=//p' "$entry")
    test -x "$launcher"
    test "$(basename "$launcher")" = "$name"
  done
  i3 -C -c ${pkgs.writeText "i3-config" i3}
  touch "$out"
''
