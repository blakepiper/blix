# Evaluate the current profile selections and hardware overrides. Desktop
# independence is checked separately in environment-composition.nix.
{ lib, pkgs, fixture }:

let
  nativeFixture = profile: modules: fixture {
    inherit profile modules;
    system = pkgs.stdenv.hostPlatform.system;
  };

  inspect = host:
    let
      cfg = host.config;
      home = cfg.home-manager.users.przvl;
      neofetch = home.xdg.configFile."neofetch/config.conf".text;
    in
    builtins.seq cfg.system.build.toplevel.drvPath {
      inherit (cfg.blix.machine) type hasBattery hasBacklight hasTouchpad hasLid hasBluetooth;
      inherit (home.blix.display) layout primaryRotation dpi blankAfterSeconds mirrorRate;
      architecture = cfg.nixpkgs.hostPlatform.system;
      autologinUser = cfg.services.getty.autologinUser;
      touchpadScrolling = cfg.services.libinput.touchpad.naturalScrolling;
      lid = cfg.services.logind.settings.Login;
      suspendPolicy = cfg.systemd.sleep.settings.Sleep.AllowSuspend or null;
      suspendLauncher = home.blix.power.suspendCommand or null;
      bluetooth = cfg.hardware.bluetooth.enable && cfg.hardware.bluetooth.powerOnBoot;
      bluetoothManager = cfg.services.blueman.enable;
      bluetoothApplet = home.services.blueman-applet.enable;
      bluetoothInSession = builtins.elem "blueman-applet.service"
        home.systemd.user.targets.blix-session.Unit.Wants;
      bluetoothNoTray = !home.services.blueman-applet.enable || (
        lib.all (plugin: builtins.elem plugin
          (map (entry: entry.value) home.dconf.settings."org/blueman/general".plugin-list.value))
          [ "!StatusIcon" "!ShowConnected" "!StatusNotifierItem" ]
        && home.systemd.user.services.blueman-applet.Unit.Requires == [ ]
        && home.systemd.user.services.blueman-applet.Unit.After == [ "blix-lock.service" "dunst.service" ]
        && home.systemd.user.services.blueman-applet.Unit.PartOf ==
          [ "blix-session.target" ]
      );
      efiVariables = cfg.boot.loader.efi.canTouchEfiVariables;
      systemdBoot = cfg.boot.loader.systemd-boot.enable;
      picker = cfg.services.displayManager.sddm.enable && cfg.services.desktopManager.plasma6.enable
        && !cfg.services.displayManager.autoLogin.enable && !cfg.services.xserver.displayManager.startx.enable
        && home.xdg.configFile ? "i3/config" && !(home.home.file ? ".xinitrc");
      backlightBindings = lib.hasInfix "XF86MonBrightness" home.xdg.configFile."hypr/hyprland.lua".text;
      batteryReporting = lib.hasInfix ''info "Battery" battery'' neofetch;
      hyprland = cfg.programs.hyprland.enable;
      xresources = home.xresources.properties;
      gtkDpi = home.gtk.gtk3.extraConfig.gtk-xft-dpi or null;
      consistentEnvironment = lib.all (name:
        builtins.elem "${name}=${home.home.sessionVariables.${name}}"
          home.systemd.user.services.blix-display-hotplug.Service.Environment
      ) (lib.filter (lib.hasPrefix "BLIX_") (builtins.attrNames home.home.sessionVariables));
    };

  laptop = inspect (nativeFixture ../profiles/laptop.nix [ ]);
  desktop = inspect (nativeFixture ../profiles/desktop.nix [ ]);
  overrides = inspect (nativeFixture ../profiles/desktop.nix [
    {
      blix.machine.hasBattery = true;
      blix.machine.hasBacklight = true;
      blix.machine.hasLid = true;
      blix.machine.hasBluetooth = true;
      home-manager.users.przvl.blix.display.layout = "mirror";
      boot.loader.efi.canTouchEfiVariables = false;
    }
  ]);
  laptopOverrides = inspect (nativeFixture ../profiles/laptop.nix [
    {
      blix.machine.hasBattery = false;
      blix.machine.hasBacklight = false;
      blix.machine.hasLid = false;
      blix.machine.hasBluetooth = false;
      services.libinput.touchpad.naturalScrolling = false;
    }
  ]);
in
assert laptop.type == "laptop" && laptop.layout == "mirror";
assert laptop.hasBattery && laptop.hasBacklight && laptop.hasTouchpad && laptop.hasLid;
assert laptop.hasBluetooth && laptop.bluetooth && laptop.bluetoothManager && laptop.bluetoothApplet;
assert laptop.backlightBindings && laptop.batteryReporting;
assert laptop.lid.HandleLidSwitch == "suspend" && laptop.lid.HandleLidSwitchDocked == "ignore";
assert laptop.lid.HandleLidSwitchExternalPower == "suspend";
assert laptop.suspendPolicy && laptop.suspendLauncher != null;
assert desktop.suspendPolicy && desktop.suspendLauncher != null;
assert desktop.type == "desktop" && desktop.layout == "extend";
assert laptop.touchpadScrolling && desktop.touchpadScrolling;
assert !desktop.hasBattery && !desktop.hasBacklight && !desktop.hasTouchpad && !desktop.hasLid;
assert !desktop.bluetooth && !desktop.bluetoothManager && !desktop.bluetoothApplet;
assert !desktop.backlightBindings && !desktop.batteryReporting;
assert desktop.lid.HandleLidSwitch == "ignore";
assert overrides.batteryReporting;
assert overrides.layout == "mirror" && overrides.lid.HandleLidSwitch == "suspend";
assert overrides.bluetooth && !overrides.efiVariables;
assert !laptopOverrides.batteryReporting && !laptopOverrides.touchpadScrolling;
assert laptopOverrides.lid.HandleLidSwitch == "ignore";
assert !laptopOverrides.bluetooth && !laptopOverrides.bluetoothManager && !laptopOverrides.bluetoothApplet;
assert laptop.systemdBoot && desktop.systemdBoot && laptop.efiVariables && desktop.efiVariables;
assert laptop.autologinUser == null && desktop.autologinUser == null;
assert lib.all (profile: profile.picker && profile.hyprland && profile.consistentEnvironment)
  [ laptop desktop overrides laptopOverrides ];
assert lib.all (profile: profile.mirrorRate == null && profile.bluetoothNoTray
  && profile.bluetoothApplet == profile.bluetoothInSession)
  [ laptop desktop overrides laptopOverrides ];
pkgs.runCommand "machine-profile-checks" { } ''
  touch "$out"
''
