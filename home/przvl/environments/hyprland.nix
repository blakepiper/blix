# Blarchy Wayland session integrated with Blix hardware and settings.
{ config, lib, pkgs, osConfig, blixSettings, ... }:
let
  # Use the compositor's exact headers and toolchain, including host overrides.
  hyprglass = pkgs.callPackage ../../../packaging/hyprglass {
    inherit ((pkgs.hyprlandPlugins.override {
      hyprland = osConfig.programs.hyprland.package;
    })) mkHyprlandPlugin;
  };
  primaryOutput = config.blix.display.primaryOutput or null;
  wallpaper = config.blix.display.wallpaper or null;
  chromium = "${pkgs.chromium}/bin/chromium";
  wpctl = "${pkgs.wireplumber}/bin/wpctl";
  playerctl = "${pkgs.playerctl}/bin/playerctl";
  hyprlandLuaReplacements = {
    HYPRGLASS = "${hyprglass}/lib/libhyprglass.so";
    LAUNCHER = launcher;
    QUICKSHELL_BAR = "${pkgs.quickshell}/bin/quickshell --path ${barFiles}/shell.qml";
    TERMINAL = lib.getExe terminal;
    CONTROL_MENU = lib.getExe controlMenu;
    BLIX_SETTINGS = "${blixSettings}/bin/blix-settings";
    NAUTILUS = "${pkgs.nautilus}/bin/nautilus --new-window";
    FIREFOX_PRIVATE = "${lib.getExe config.programs.firefox.finalPackage} --private-window";
    FIREFOX = lib.getExe config.programs.firefox.finalPackage;
    YOUTUBE = "${chromium} --app=https://www.youtube.com/";
    X = "${chromium} --app=https://x.com/";
    CHATGPT = "${chromium} --app=https://chatgpt.com/";
    CLIPBOARD = lib.getExe clipboard;
    NIGHTLIGHT = lib.getExe nightlight;
    LOCK_SESSION = "${pkgs.systemd}/bin/loginctl lock-session";
    SCREENSHOT_FULL = "${lib.getExe screenshot} --full";
    SCREENSHOT = lib.getExe screenshot;
    TOUCHPAD_CONFIG = lib.optionalString osConfig.blix.machine.hasTouchpad "touchpad = { natural_scroll = true },";
    MONITOR_CONFIG = lib.optionalString (primaryOutput != null) (builtins.replaceStrings [ "@primary-output@" ] [ primaryOutput ] (builtins.readFile ../config/hyprland-monitors.lua));
    VOL_UP = "${wpctl} set-volume -l 1 @DEFAULT_AUDIO_SINK@ 5%+";
    VOL_DOWN = "${wpctl} set-volume @DEFAULT_AUDIO_SINK@ 5%-";
    MUTE = "${wpctl} set-mute @DEFAULT_AUDIO_SINK@ toggle";
    MIC_MUTE = "${wpctl} set-mute @DEFAULT_AUDIO_SOURCE@ toggle";
    PLAY_PAUSE = "${playerctl} play-pause";
    NEXT_TRACK = "${playerctl} next";
    PREVIOUS_TRACK = "${playerctl} previous";
    BACKLIGHT_BINDINGS = lib.optionalString config.blix.hardware.hasBacklight ''
      hl.bind("XF86MonBrightnessUp", exec("${pkgs.brightnessctl}/bin/brightnessctl --class=backlight set 5%+"), { repeating = true, locked = true, description = "Increase brightness" })
      hl.bind("XF86MonBrightnessDown", exec("${pkgs.brightnessctl}/bin/brightnessctl --class=backlight set 5%-"), { repeating = true, locked = true, description = "Decrease brightness" })
    '';
    STEAM_BINDING = lib.optionalString osConfig.programs.steam.enable ''
      hl.bind("SUPER + G", exec("${osConfig.programs.steam.package}/bin/steam"), { description = "Open Steam" })
    '';
    SET_CURSOR = "${osConfig.programs.hyprland.package}/bin/hyprctl setcursor capitaine-cursors 24";
    SESSION_START = lib.getExe sessionStart;
    START_BAR = lib.getExe bar;
    MAKO = "${pkgs.mako}/bin/mako";
    CLIPBOARD_TEXT_WATCH = "${pkgs.wl-clipboard}/bin/wl-paste --type text --watch ${pkgs.cliphist}/bin/cliphist store";
    CLIPBOARD_IMAGE_WATCH = "${pkgs.wl-clipboard}/bin/wl-paste --type image --watch ${pkgs.cliphist}/bin/cliphist store";
  };
  terminal = pkgs.writeShellApplication {
    name = "hyprland-ghostty";
    text = ''
      exec ${lib.getExe config.programs.ghostty.package} \
        --gtk-single-instance=false --quit-after-last-window-closed=true \
        --class=com.blix.ghostty-glass \
        --config-file=${../config/ghostty/glass.conf} "$@"
    '';
  };
  launcher = "${pkgs.wofi}/bin/wofi --show drun --allow-images --prompt 'Search applications'";
  screenshot = pkgs.writeShellApplication {
    name = "hyprland-screenshot";
    runtimeInputs = [ pkgs.grim pkgs.slurp pkgs.wl-clipboard pkgs.coreutils ];
    text = ''
      directory="$HOME/Pictures/Screenshots"
      mkdir -p "$directory"
      file="$directory/$(date +%Y-%m-%d_%H-%M-%S-%N).png"
      if [[ ''${1:-} == --full ]]; then
        grim "$file"
      else
        geometry=$(slurp) || exit 0
        grim -g "$geometry" "$file"
      fi
      wl-copy --type image/png < "$file"
    '';
  };
  barStatus = pkgs.writeShellApplication {
    name = "hyprland-bar-status";
    text = builtins.readFile ../config/quickshell/status.sh;
  };
  systemInfo = pkgs.writeShellApplication {
    name = "hyprland-system-info";
    text = ''
      exec ${pkgs.python3}/bin/python3 ${../config/quickshell/system-info.py} \
        ${lib.escapeShellArg (if builtins.elem "nvidia" osConfig.services.xserver.videoDrivers then "${osConfig.hardware.nvidia.package.bin}/bin/nvidia-smi" else "")}
    '';
  };
  barQml = pkgs.replaceVars ../config/quickshell/shell.qml {
    status-command = lib.getExe barStatus;
    system-info = lib.getExe systemInfo;
    power-mode-command = "${blixSettings}/bin/blix-settings-apply";
    brightness-command = "${pkgs.brightnessctl}/bin/brightnessctl";
    control-menu = lib.getExe controlMenu;
    udevadm = "${pkgs.systemd}/bin/udevadm";
    has-battery = lib.boolToString config.blix.hardware.hasBattery;
    has-backlight = lib.boolToString config.blix.hardware.hasBacklight;
    has-power-profiles = lib.boolToString config.blix.hardware.hasPowerProfiles;
  };
  barFiles = pkgs.runCommand "blix-quickshell" {} ''
    mkdir -p "$out"
    cp ${../config/quickshell}/*.qml "$out/"
    cp --remove-destination ${barQml} "$out/shell.qml"
  '';
  bar = pkgs.writeShellApplication {
    name = "blix-hyprland-bar";
    text = ''
      exec ${pkgs.quickshell}/bin/quickshell --path ${barFiles}/shell.qml
    '';
  };
  hypridleConfig = pkgs.writeText "blix-hypridle.conf" ''
    general {
      lock_cmd = ${pkgs.procps}/bin/pidof hyprlock || ${pkgs.hyprlock}/bin/hyprlock --grace 0 --immediate-render --no-fade-in
      before_sleep_cmd = ${pkgs.systemd}/bin/loginctl lock-session
      after_sleep_cmd = ${osConfig.programs.hyprland.package}/bin/hyprctl dispatch dpms on
      inhibit_sleep = 3
    }
  '';
  idle = pkgs.writeShellApplication {
    name = "blix-hypridle";
    runtimeInputs = [ pkgs.coreutils ];
    text = ''
      config="$XDG_RUNTIME_DIR/blix-hypridle.conf"
      cat ${hypridleConfig} > "$config"
      delay=$(${blixSettings}/bin/blix-settings-apply lock-delay) || delay=600
      if (( delay > 0 )); then
        cat >> "$config" <<EOF
      listener {
        timeout = $delay
        on-timeout = ${pkgs.systemd}/bin/loginctl lock-session
      }
      EOF
      fi
      exec ${pkgs.hypridle}/bin/hypridle -c "$config"
    '';
  };
  background = pkgs.writeShellApplication {
    name = "blix-hyprland-background";
    text = ''
      image="''${XDG_CONFIG_HOME:-$HOME/.config}/blix/wallpaper.png"
      if [[ ! -r $image ]]; then image=${lib.escapeShellArg (if wallpaper == null then "" else wallpaper)}; fi
      [[ -r $image ]] || exit 0
      exec ${pkgs.swaybg}/bin/swaybg -m fill -i "$image"
    '';
  };
  sessionStart = pkgs.writeShellApplication {
    name = "blix-hyprland-session-start";
    runtimeInputs = [ pkgs.dbus pkgs.systemd ];
    text = ''
      dbus-update-activation-environment --systemd DISPLAY WAYLAND_DISPLAY HYPRLAND_INSTANCE_SIGNATURE BLIX_HYPRLAND_SESSION XDG_CURRENT_DESKTOP XDG_SESSION_TYPE XDG_SESSION_ID
      systemctl --user start --no-block blix-hyprsunset.service blix-hypridle.service
      systemctl --user start --no-block blix-hyprland-wallpaper.service blix-hyprland-settings.service blix-polkit.service
    '';
  };
  controlMenu = pkgs.writeShellApplication {
    name = "hyprland-control-menu";
    runtimeInputs = [ pkgs.wofi pkgs.systemd pkgs.libnotify osConfig.programs.hyprland.package ];
    text = builtins.replaceStrings [ "@suspend@" ] [ config.blix.power.suspendCommand ]
      (builtins.readFile ../config/blix-bin/hyprland-control);
  };
  clipboard = pkgs.writeShellApplication {
    name = "hyprland-clipboard";
    runtimeInputs = with pkgs; [ cliphist wofi coreutils wl-clipboard ];
    text = builtins.readFile ../config/blix-bin/hyprland-clipboard;
  };
  nightlight = pkgs.writeShellApplication {
    name = "hyprland-nightlight";
    text = ''
      case $(${blixSettings}/bin/blix-settings-apply nightlight-level) in
        0) next=50 ;;
        50) next=100 ;;
        *) next=0 ;;
      esac
      exec ${blixSettings}/bin/blix-settings-apply nightlight-level --intensity "$next"
    '';
  };
  start = pkgs.writeShellApplication {
    name = "start-blix-hyprland";
    runtimeInputs = [ pkgs.dbus pkgs.systemd ];
    text = ''
      export BLIX_HYPRLAND_SESSION=1 XDG_CURRENT_DESKTOP=Hyprland XDG_SESSION_TYPE=wayland
      export XCURSOR_THEME=capitaine-cursors XCURSOR_SIZE=24
      session_units=(blix-hypridle.service blix-hyprland-wallpaper.service blix-hyprland-settings.service blix-polkit.service blix-hyprsunset.service)
      session_variables=(DISPLAY WAYLAND_DISPLAY HYPRLAND_INSTANCE_SIGNATURE BLIX_HYPRLAND_SESSION XDG_CURRENT_DESKTOP XDG_SESSION_TYPE XDG_SESSION_ID)
      ${builtins.readFile ./session-cleanup.sh}
      ${osConfig.programs.hyprland.package}/bin/start-hyprland "$@"
    '';
  };
in
{
  config.systemd.user.services = {
    blix-hypridle = {
      Unit.Description = "Lock Hyprland before system suspend";
      Service = {
        Type = "exec";
        ExecStart = lib.getExe idle;
        Restart = "on-failure";
        RestartSec = 1;
      };
    };
    blix-hyprland-settings = {
      Unit.Description = "Restore Hyprland display, input and power preferences";
      Service = {
        Type = "exec";
        ExecStart = "${blixSettings}/bin/blix-settings-apply watch-hyprland";
        Restart = "on-failure";
        RestartSec = 1;
      };
    };
    blix-hyprland-wallpaper = {
      Unit = {
        Description = "Blix Hyprland wallpaper";
      };
      Service = {
        Type = "exec";
        ExecStart = lib.getExe background;
        Restart = "on-failure";
        RestartSec = 1;
      };
    };
  };

  config.xdg.configFile."wofi/style.css".source = ../config/wofi-glass.css;
  config.xdg.configFile."wofi/config".text = ''
    width=560
    height=460
    location=center
    matching=fuzzy
    insensitive=true
    image_size=32
    gtk_dark=true
  '';

  config.home.packages = with pkgs; [ capitaine-cursors wofi hyprlock screenshot controlMenu bar sessionStart start ];
  config.xdg.configFile."hypr/hyprlock.conf".text = builtins.replaceStrings
    [ "@wallpaper@" "@date@" ] [ (if wallpaper == null then "" else wallpaper) "${pkgs.coreutils}/bin/date" ]
    (builtins.readFile ../config/hyprlock.conf);
  config.xdg.configFile."hypr/hyprland.lua".text = builtins.replaceStrings
    (map (name: "@${name}@") (builtins.attrNames hyprlandLuaReplacements))
    (builtins.attrValues hyprlandLuaReplacements)
    (builtins.readFile ../config/hyprland.lua);
}
