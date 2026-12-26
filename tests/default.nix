{ lib, pkgs, mkHost }:

let
  fixture = import ./profile-fixture.nix { inherit mkHost; };
in
{
  desktop-host = import ./desktop-host.nix { inherit lib pkgs mkHost; };
  machine-profiles = import ./machine-profiles.nix { inherit lib pkgs fixture; };
  environment-composition = import ./environment-composition.nix { inherit lib pkgs fixture; };
  system-info = pkgs.runCommand "system-info-checks" { nativeBuildInputs = [ pkgs.python3 ]; } ''
    python3 ${./system-info.py} ${../home/przvl/config/quickshell/system-info.py}
    touch "$out"
  '';
  hyprland = import ./hyprland.nix { inherit lib pkgs fixture; };
  picker = import ./picker.nix { inherit lib pkgs fixture; };
  suspend = import ./suspend.nix { inherit pkgs; };
  session-settings = import ./session-settings.nix { inherit pkgs fixture; };
  clipboard = import ./clipboard.nix { inherit pkgs fixture; };
  notifications = import ./notifications.nix { inherit pkgs fixture; };
  keyboard-mapping = import ./keyboard-mapping.nix { inherit pkgs fixture; };
  firefox-video-opacity = import ./firefox-video-opacity.nix { inherit pkgs fixture; };
  blix-settings = import ./blix-settings.nix { inherit lib pkgs; };
  power-profiles = import ./power-profiles.nix { inherit lib pkgs mkHost fixture; };
  display-hotplug = pkgs.runCommand "display-hotplug-checks" {
    nativeBuildInputs = [ pkgs.python3 pkgs.bash pkgs.coreutils pkgs.gawk pkgs.util-linux ];
  } ''
    python3 ${./display-hotplug.py} ${../home/przvl/hardware/display-hotplug.sh}
    touch "$out"
  '';
}
