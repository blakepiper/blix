# Minarch's Alt bindings, i3bar and plain VSync compositor.
{ config, lib, pkgs, blixSettings, osConfig, ... }:
let
  menu = pkgs.writeShellApplication {
    name = "i3-session-menu";
    runtimeInputs = with pkgs; [ dmenu systemd i3 xset coreutils ];
    text = builtins.replaceStrings [ "@suspend@" ] [ config.blix.power.suspendCommand ] (builtins.readFile ../config/i3/session-menu);
  };
  commands = with pkgs; {
    flock = "${util-linux}/bin/flock";
    autotiling-rs = lib.getExe autotiling-rs;
    alacritty = lib.getExe alacritty;
    dmenu_run = "${dmenu}/bin/dmenu_run";
    session-menu = lib.getExe menu;
    settings = "${blixSettings}/bin/blix-settings";
    firefox = lib.getExe config.programs.firefox.finalPackage;
    thunar = "${thunar}/bin/thunar";
    clipmenu = "${clipmenu}/bin/clipmenu";
    loginctl = "${systemd}/bin/loginctl";
    xdotool = lib.getExe xdotool;
    wpctl = "${wireplumber}/bin/wpctl";
    playerctl = lib.getExe playerctl;
    brightnessctl = lib.getExe brightnessctl;
    maim = lib.getExe maim;
    xclip = lib.getExe xclip;
    i3bar = "${i3}/bin/i3bar";
    i3status = "${i3status}/bin/i3status";
  };
  session = pkgs.writeShellApplication {
    name = "start-blix-i3";
    runtimeInputs = with pkgs; [ i3 systemd jq coreutils dmenu ];
    text = ''
      export XDG_CURRENT_DESKTOP=i3 XDG_SESSION_TYPE=x11 MOZ_USE_XINPUT2=1
      export CM_SELECTIONS=clipboard CM_MAX_CLIPS=100 CM_LAUNCHER=dmenu
      export TERMINAL=${commands.alacritty}
      session="''${XDG_SESSION_ID:-$(loginctl show-session self -p Id --value)}"
      export XDG_SESSION_ID="$session"
      systemctl --user import-environment DISPLAY XAUTHORITY XDG_SESSION_ID XDG_CURRENT_DESKTOP XDG_SESSION_TYPE
      trap 'systemctl --user stop blix-session.target' EXIT
      systemctl --user start blix-session.target
      locker=$(systemctl --user show blix-lock.service -p MainPID --value)
      [[ $locker =~ ^[1-9][0-9]*$ ]] || exit 1
      # Wait for the locker's own sleep inhibitor before showing the desktop.
      for ((n=0; n<50; n++)); do
        kill -0 "$locker" || exit 1
        if busctl --timeout=2 --json=short call org.freedesktop.login1 /org/freedesktop/login1 \
          org.freedesktop.login1.Manager ListInhibitors |
          jq -e --argjson pid "$locker" '.data[0][] | select(.[5] == $pid and .[3] == "delay" and (.[0] | split(":") | index("sleep")))' >/dev/null; then
          i3
          exit 0
        fi
        sleep 0.1
      done
      echo "Suspend locking unavailable. Check xss-lock and logind." >&2
      exit 1
    '';
  };
  helpers = import ../scripts/blix.nix { inherit pkgs; };
in {
  imports = [ ../hardware/bluetooth.nix ../hardware/display.nix ../programs/settings.nix ../x11.nix ../services ];
  _module.args = { inherit (helpers) clipboardTextProbe lockService blixLock; };
  home.packages = with pkgs; [ session helpers.stats helpers.blixLock alacritty dmenu gammastep playerctl ];
  xdg.configFile."i3/config".text = builtins.replaceStrings
    (map (name: "@${name}@") (builtins.attrNames commands)) (builtins.attrValues commands)
    (lib.concatStringsSep "\n" (lib.filter
      (line: config.blix.hardware.hasBacklight || !(lib.hasInfix "XF86MonBrightness" line))
      (lib.splitString "\n" (builtins.readFile ../config/i3/config))))
    + lib.optionalString osConfig.programs.steam.enable "bindsym $mod+g exec ${osConfig.programs.steam.package}/bin/steam\n";
  xdg.configFile."i3status/config".source = ../config/i3/status;
}
