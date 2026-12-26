# Test the foundation alone and with a replacement user composition.
{ lib, pkgs, fixture }:

let
  foundation = fixture {
    profile = ../modules/common;
    system = pkgs.stdenv.hostPlatform.system;
    display = false;
    modules = [ { blix.machine.type = "desktop"; } ];
  };
  alternative = fixture {
    profile = ../modules/common;
    system = pkgs.stdenv.hostPlatform.system;
    display = false;
    modules = [ {
      blix.machine.type = "laptop";
      blix.machine.hasBattery = true;
      home-manager.users.przvl = { pkgs, ... }: {
        programs.bash.enable = true;
        home.packages = with pkgs; [ hello ];
        home.file."alternative-environment-check".text = "alternative-only configuration";
      };
    } ];
  };
  laptop = fixture {
    profile = ../profiles/laptop.nix;
    system = pkgs.stdenv.hostPlatform.system;
  };
  withoutDesktop = host:
    let
      cfg = host.config;
      home = cfg.home-manager.users.przvl;
      packages = map lib.getName home.home.packages;
    in
    builtins.seq cfg.system.build.toplevel.drvPath (
      !cfg.services.xserver.enable
      && !cfg.services.blueman.enable
      && !home.services.blueman-applet.enable
      && !home.programs.firefox.enable
      && !home.programs.ghostty.enable
      && !(home.blix ? display)
      && !(home.home.file ? ".xinitrc")
      && !(home.systemd.user.targets ? blix-session)
      && !(home.systemd.user.services ? blix-display-hotplug)
      && !(home.systemd.user.services ? blix-picom)
      && !lib.any (name: builtins.elem name packages)
        [ "blix-settings" "thunar" "start-blix-i3" "start-blix-hyprland" "dmenu" ]
    );
  alternativeHome = alternative.config.home-manager.users.przvl;
  laptopHome = laptop.config.home-manager.users.przvl;
in
assert withoutDesktop foundation && withoutDesktop alternative;
assert alternative.config.blix.machine.type == "laptop";
assert alternativeHome.blix.hardware.hasBattery;
assert alternativeHome.home.username == laptopHome.home.username;
assert alternativeHome.home.stateVersion == laptopHome.home.stateVersion;
assert builtins.elem "hello" (map lib.getName alternativeHome.home.packages);
assert !builtins.elem "hello" (map lib.getName laptopHome.home.packages);
assert !(laptopHome.home.file ? "alternative-environment-check");
pkgs.runCommand "environment-composition-checks" { } ''
  touch "$out"
''
