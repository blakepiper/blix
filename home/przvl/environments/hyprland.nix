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
  barQml = pkgs.writeText "shell.qml" (builtins.replaceStrings
    [ "@status-command@" "@system-info@" "@power-mode-command@" "@brightness-command@" "@control-menu@" "@udevadm@" "@has-battery@" "@has-backlight@" "@has-power-profiles@" ]
    [ (lib.getExe barStatus) (lib.getExe systemInfo) "${blixSettings}/bin/blix-settings-apply" "${pkgs.brightnessctl}/bin/brightnessctl" (lib.getExe controlMenu) "${pkgs.systemd}/bin/udevadm" (lib.boolToString config.blix.hardware.hasBattery) (lib.boolToString config.blix.hardware.hasBacklight) (lib.boolToString config.blix.hardware.hasPowerProfiles) ]
    (builtins.readFile ../config/quickshell/shell.qml));
  barFiles = pkgs.runCommand "blix-quickshell" {} ''
    mkdir -p "$out"
    cp ${barQml} "$out/shell.qml"
    cp ${../config/quickshell/StatusButton.qml} "$out/StatusButton.qml"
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
      restore_environment() {
        dbus-update-activation-environment --systemd BLIX_HYPRLAND_SESSION=
        systemctl --user unset-environment BLIX_HYPRLAND_SESSION
        dbus-update-activation-environment --systemd HYPRLAND_INSTANCE_SIGNATURE=
        systemctl --user unset-environment HYPRLAND_INSTANCE_SIGNATURE
      }
      # Invoked indirectly by the EXIT trap.
      # shellcheck disable=SC2329
      restore_session() {
        systemctl --user stop blix-hypridle.service >/dev/null 2>&1 || true
        systemctl --user stop blix-hyprland-wallpaper.service blix-hyprland-settings.service blix-polkit.service >/dev/null 2>&1 || true
        systemctl --user stop blix-hyprsunset.service >/dev/null 2>&1 || true
        restore_environment
      }
      trap restore_session EXIT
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
  config.xdg.configFile."hypr/hyprland.lua".text = ''
    -- Load before configuring the plugin. Whitelist the glass-enabled app and layer surfaces.
    hl.plugin.load("${hyprglass}/lib/libhyprglass.so")
    if hl.plugin.hyprglass then
      local hg = hl.plugin.hyprglass
      hg.config({
        enabled = false,
        default_theme = "dark",
        default_preset = "blix-glass",
        layers = { enabled = true },
      })
      hg.preset("blix-glass", {
        inherits = "pomme",
        blur_strength = 0.7,
        edge_thickness_px = 18,
        edge_height = 24,
        refraction_strength = 0.8,
        chromatic_aberration = 0.12,
        dark = {
          tint_color = 0x10182738,
          brightness = 0.85,
          contrast = 1.05,
          saturation = 1.0,
          adaptive_dim = 0.25,
        },
      })
      -- Shared material for the bar, launchers and Settings.
      hg.preset("blix-bar-glass", {
        inherits = "blix-glass",
        blur_strength = 0.25,
        edge_thickness_px = 5,
        edge_height = 8,
        refraction_strength = 0.25,
        chromatic_aberration = 0.02,
        dark = {
          tint_color = 0x10182718,
          brightness = 1.0,
          contrast = 1.0,
          saturation = 1.0,
          adaptive_dim = 0.08,
        },
      })
      for _, namespace in ipairs({ "blix-workspace-glass", "blix-clock-glass", "blix-controls-glass", "wofi" }) do
        hg.layer(namespace, {
          preset = "blix-bar-glass",
          mask_mode = "contour",
          mask_threshold = 0.05,
          mask_feather = 0.03,
        })
      end
    end
    hl.window_rule({
      name = "blix-settings-glass",
      match = { class = "^[.]blix-settings-wrapped$", title = "^Blix Settings$" },
      tag = "+hyprglass_enabled",
      opacity = "1.0 override 1.0 override 1.0 override",
    })
    hl.window_rule({
      name = "blix-settings-clear-material",
      match = { class = "^[.]blix-settings-wrapped$", title = "^Blix Settings$" },
      tag = "+hyprglass_preset_blix-bar-glass",
    })
    hl.window_rule({
      name = "ghostty-glass",
      match = { class = "^com[.]blix[.]ghostty-glass$" },
      tag = "+hyprglass_enabled",
      -- Ghostty supplies background alpha; preserve opaque, readable glyphs.
      opacity = "1.0 override 1.0 override 1.0 override",
    })

    hl.window_rule({
      name = "ghostty-clear-material",
      match = { class = "^com[.]blix[.]ghostty-glass$" },
      tag = "+hyprglass_preset_blix-bar-glass",
    })

    local exec = hl.dsp.exec_cmd

    hl.env("XCURSOR_THEME", "capitaine-cursors")
    hl.env("XCURSOR_SIZE", "24")
    local normalGaps = {
      gaps_in = 5,
      gaps_out = { top = 4, right = 10, bottom = 10, left = 10 },
    }

    hl.config({
      -- Composite the pointer into each frame so docks cannot retain a stale cursor plane.
      cursor = { no_hardware_cursors = 1, enable_hyprcursor = false },
      general = {
        layout = "dwindle",
        gaps_in = normalGaps.gaps_in,
        gaps_out = normalGaps.gaps_out,
      },
      decoration = {
        active_opacity = 0.85,
        inactive_opacity = 0.80,
        rounding = 10,
      },
      dwindle = { force_split = 2, preserve_split = true },
      input = {
        -- Use the same physical shortcut key as i3 after device normalization.
        kb_options = "altwin:swap_lalt_lwin",
        natural_scroll = true,
        ${lib.optionalString osConfig.blix.machine.hasTouchpad "touchpad = { natural_scroll = true },"}
        repeat_delay = 250,
        repeat_rate = 45,
      },
    })

    -- A short spring on entry, with a smaller travel distance for workspace changes.
    hl.curve("windowSpring", { type = "spring", mass = 1, stiffness = 430, damping = 31 })
    hl.curve("glide", { type = "bezier", points = { { 0.18, 0.85 }, { 0.25, 1 } } })
    hl.animation({ leaf = "windowsIn", enabled = true, speed = 3, spring = "windowSpring", style = "popin 82%" })
    hl.animation({ leaf = "windowsOut", enabled = true, speed = 1.5, bezier = "glide", style = "popin 94%" })
    hl.animation({ leaf = "fadeIn", enabled = true, speed = 1.6, bezier = "glide" })
    hl.animation({ leaf = "fadeOut", enabled = true, speed = 1.4, bezier = "glide" })
    hl.animation({ leaf = "workspaces", enabled = true, speed = 2.8, bezier = "glide", style = "slidefade 28%" })

    hl.layer_rule({
      name = "wofi-glass",
      match = { namespace = "^wofi$" },
      blur = true,
      ignore_alpha = 0.0,
    })
    for _, namespace in ipairs({ "blix-workspace-glass", "blix-clock-glass", "blix-controls-glass" }) do
      hl.layer_rule({
        name = namespace,
        match = { namespace = "^" .. namespace .. "$" },
        blur = true,
        ignore_alpha = 0.0,
      })
    end

    ${lib.optionalString (primaryOutput != null) (builtins.replaceStrings
      [ "@primary-output@" ] [ primaryOutput ]
      (builtins.readFile ../config/hyprland-monitors.lua))}

    hl.window_rule({
      name = "opaque-blix-video",
      match = { class = "^firefox$", title = "^\\[blix-video\\] " },
      opacity = "1.0 override 1.0 override 1.0 override",
    })
    hl.window_rule({
      name = "opaque-youtube",
      match = { class = "^chrome-www[.]youtube[.]com__-.*$" },
      opacity = "1.0 override 1.0 override 1.0 override",
    })
    hl.window_rule({
      name = "opaque-steam-games",
      match = { class = "^steam_app_.*$" },
      opacity = "1.0 override 1.0 override 1.0 override",
    })

    local launcher = "${launcher}"
    local compact = false
    local function sync_bar()
      hl.exec_cmd("${pkgs.quickshell}/bin/quickshell --path ${barFiles}/shell.qml ipc call bar setHidden " .. tostring(compact))
    end

    -- A config reload restores normal gaps while Quickshell may still be running.
    sync_bar()
    function toggle_compact()
      compact = not compact
      hl.config({ general = compact and { gaps_in = 0, gaps_out = 0 } or normalGaps })
      sync_bar()
    end
    hl.bind("SUPER + T", toggle_compact, { description = "Toggle bar and window gaps" })

    hl.bind("SUPER + Return", exec("${lib.getExe terminal}"), { description = "Open Ghostty" })
    hl.bind("SUPER + Space", exec(launcher), { description = "Open launcher" })
    hl.bind("SUPER + D", exec(launcher), { description = "Open launcher" })
    hl.bind("SUPER + SHIFT + Space", exec("${lib.getExe controlMenu}"), { description = "Open session menu" })
    hl.bind("SUPER + S", exec("${blixSettings}/bin/blix-settings"),
      { description = "Open Blix Settings" })
    hl.bind("SUPER + F", exec("${pkgs.nautilus}/bin/nautilus --new-window"), { description = "Open Nautilus" })
    hl.bind("SUPER + B", exec("${lib.getExe config.programs.firefox.finalPackage}"), { description = "Open Firefox" })
    hl.bind("SUPER + SHIFT + B", exec("${lib.getExe config.programs.firefox.finalPackage} --private-window"), { description = "Open private Firefox window" })
    hl.bind("SUPER + Y", exec("${pkgs.chromium}/bin/chromium --app=https://www.youtube.com/"), { description = "Open YouTube" })
    hl.bind("SUPER + X", exec("${pkgs.chromium}/bin/chromium --app=https://x.com/"), { description = "Open X" })
    hl.bind("SUPER + C", exec("${pkgs.chromium}/bin/chromium --app=https://chatgpt.com/"), { description = "Open ChatGPT" })
    hl.bind("SUPER + Q", hl.dsp.window.close(), { description = "Close window" })
    -- Give an overlapping workspace move priority over the physical Q key.
    local pending_tty
    hl.bind("SUPER + SHIFT + code:24", function()
      if not hl.is_key_down(24) then return end
      for code = 10, 19 do
        if hl.is_key_down(code) then return end
      end
      local request = {}
      pending_tty = request
      hl.timer(function()
        if pending_tty ~= request then return end
        pending_tty = nil
        hl.exec_cmd("${lib.getExe controlMenu} tty")
      end, { timeout = 180, type = "oneshot" })
    end, { description = "Switch to TTY6" })
    hl.bind("SUPER + P", hl.dsp.window.float(), { description = "Toggle floating" })
    hl.bind("SUPER + SHIFT + F", hl.dsp.window.fullscreen(), { description = "Toggle fullscreen" })
    hl.bind("SUPER + Tab", hl.dsp.focus({ workspace = "e-1" }), { description = "Previous workspace" })
    hl.bind("SUPER + V", exec("${lib.getExe clipboard}"), { description = "Clipboard history" })
    hl.bind("SUPER + N", exec("${lib.getExe nightlight}"), { description = "Cycle night light" })
    hl.bind("SUPER + L", exec("${lib.getExe controlMenu} lock"), { description = "Lock screen" })
    hl.bind("switch:on:Lid Switch", exec("${pkgs.systemd}/bin/loginctl lock-session"), { description = "Lock screen" })
    hl.bind("SUPER + SHIFT + S", exec("${lib.getExe screenshot}"), { description = "Capture a region" })
    hl.bind("Print", exec("${lib.getExe screenshot} --full"), { description = "Capture screen" })

    local function tile_focused(axis, first)
      local window = hl.get_active_window()
      if not window or window.floating or window.fullscreen ~= 0 then return end

      local others = {}
      for _, other in ipairs(hl.get_windows()) do
        if other ~= window and other.mapped and not other.hidden and not other.floating
            and other.workspace.id == window.workspace.id then
          table.insert(others, other)
        end
      end
      if #others == 0 then return end

      -- A root tile spans either the full width or the full height.
      local left, right, above, below = false, false, false, false
      local at, size = window.at, window.size
      for _, other in ipairs(others) do
        left = left or other.at.x < at.x
        right = right or other.at.x + other.size.x > at.x + size.x
        above = above or other.at.y < at.y
        below = below or other.at.y + other.size.y > at.y + size.y
      end
      if (left or right) and (above or below) then
        hl.dispatch(hl.dsp.layout("movetoroot"))
      end

      -- Matching starts on the requested axis mean the split needs rotating.
      local other_start = math.huge
      for _, other in ipairs(others) do
        other_start = math.min(other_start, other.at[axis])
      end
      if window.at[axis] == other_start then
        hl.dispatch(hl.dsp.layout("togglesplit"))
      end
      if (window.at[axis] < others[1].at[axis]) ~= first then
        hl.dispatch(hl.dsp.layout("swapsplit"))
      end
    end

    for _, binding in ipairs({
      { "Left", "x", true }, { "Right", "x", false },
      { "Up", "y", true }, { "Down", "y", false },
    }) do
      local key, axis, first = table.unpack(binding)
      hl.bind("SUPER + " .. key, hl.dsp.focus({ direction = key:lower() }), { description = "Focus " .. key })
      hl.bind("SUPER + SHIFT + " .. key, function() tile_focused(axis, first) end, { description = "Tile window " .. key })
    end
    for _, pair in ipairs({ { "Left", "-1" }, { "Right", "+1" } }) do
      hl.bind("SUPER + CTRL + " .. pair[1], hl.dsp.focus({ monitor = pair[2] }), { description = "Focus monitor " .. pair[1] })
      hl.bind("SUPER + CTRL + SHIFT + " .. pair[1], hl.dsp.window.move({ monitor = pair[2] }), { description = "Move to monitor " .. pair[1] })
    end
    -- XKB codes 10–19 are the number row (1–9, 0), independent of Shift.
    for i = 1, 10 do
      local key = "code:" .. (9 + i)
      hl.bind("SUPER + " .. key, hl.dsp.focus({ workspace = i }), { description = "Show workspace " .. i })
      hl.bind("SUPER + SHIFT + " .. key, function()
        pending_tty = nil
        hl.dispatch(hl.dsp.window.move({ workspace = i }))
      end, { description = "Move focused window to workspace " .. i })
    end

    local function resize_focused(step)
      local window = hl.get_active_window()
      if not window or (window.fullscreen or 0) ~= 0 then return end
      local function resize(x, y)
        hl.dispatch(hl.dsp.window.resize({ x = x, y = y, relative = true }))
      end
      if window.floating then
        resize(step, step)
        return
      end

      -- Dwindle moves split boundaries. Probe their directions before committing
      -- the rest of the step, since either axis can be on the far side of a split.
      local before = window.size
      resize(1, 1)
      local after = window.size
      local function remaining(delta)
        if delta < 0 then return -step - 1 end
        if delta > 0 then return step - 1 end
        return 0
      end
      resize(remaining(after.x - before.x), remaining(after.y - before.y))
    end

    -- The main plus key is unshifted equal. Reserve Shift for application zoom.
    for _, binding in ipairs({
      { "equal", 48, "equal" }, { "minus", -48, "minus" },
      { "KP_Add", 48, "equal" }, { "KP_Subtract", -48, "minus" },
    }) do
      local key, step, zoom = table.unpack(binding)
      hl.bind("SUPER + " .. key, function() resize_focused(step) end,
        { repeating = true, description = step > 0 and "Grow focused window" or "Shrink focused window" })
      hl.bind("SUPER + SHIFT + " .. key, hl.dsp.send_shortcut({ mods = "CTRL", key = zoom }),
        { description = step > 0 and "Zoom in" or "Zoom out" })
    end

    hl.bind("SUPER + mouse:272", hl.dsp.window.drag(), { mouse = true, description = "Drag window" })
    hl.bind("SUPER + mouse:273", hl.dsp.window.resize(), { mouse = true, description = "Resize window" })
    hl.bind("XF86AudioRaiseVolume", exec("${pkgs.wireplumber}/bin/wpctl set-volume -l 1 @DEFAULT_AUDIO_SINK@ 5%+"), { repeating = true, locked = true, description = "Raise volume" })
    hl.bind("XF86AudioLowerVolume", exec("${pkgs.wireplumber}/bin/wpctl set-volume @DEFAULT_AUDIO_SINK@ 5%-"), { repeating = true, locked = true, description = "Lower volume" })
    hl.bind("XF86AudioMute", exec("${pkgs.wireplumber}/bin/wpctl set-mute @DEFAULT_AUDIO_SINK@ toggle"), { locked = true, description = "Mute audio" })
    hl.bind("XF86AudioMicMute", exec("${pkgs.wireplumber}/bin/wpctl set-mute @DEFAULT_AUDIO_SOURCE@ toggle"), { locked = true, description = "Mute microphone" })
    hl.bind("XF86AudioPlay", exec("${pkgs.playerctl}/bin/playerctl play-pause"), { locked = true, description = "Play or pause" })
    hl.bind("XF86AudioNext", exec("${pkgs.playerctl}/bin/playerctl next"), { locked = true, description = "Next track" })
    hl.bind("XF86AudioPrev", exec("${pkgs.playerctl}/bin/playerctl previous"), { locked = true, description = "Previous track" })
    ${lib.optionalString config.blix.hardware.hasBacklight ''
      hl.bind("XF86MonBrightnessUp", exec("${pkgs.brightnessctl}/bin/brightnessctl --class=backlight set 5%+"), { repeating = true, locked = true, description = "Increase brightness" })
      hl.bind("XF86MonBrightnessDown", exec("${pkgs.brightnessctl}/bin/brightnessctl --class=backlight set 5%-"), { repeating = true, locked = true, description = "Decrease brightness" })
    ''}
    ${lib.optionalString osConfig.programs.steam.enable ''
      hl.bind("SUPER + G", exec("${osConfig.programs.steam.package}/bin/steam"), { description = "Open Steam" })
    ''}
    hl.on("hyprland.start", function()
      hl.exec_cmd("${osConfig.programs.hyprland.package}/bin/hyprctl setcursor capitaine-cursors 24")
      hl.exec_cmd("${lib.getExe sessionStart}")
      hl.exec_cmd("${lib.getExe bar}")
      hl.exec_cmd("${pkgs.mako}/bin/mako")
      hl.exec_cmd("${pkgs.wl-clipboard}/bin/wl-paste --type text --watch ${pkgs.cliphist}/bin/cliphist store")
      hl.exec_cmd("${pkgs.wl-clipboard}/bin/wl-paste --type image --watch ${pkgs.cliphist}/bin/cliphist store")
    end)
  '';
}
