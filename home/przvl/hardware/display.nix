{ lib, pkgs, blixDisplayEnvironment, blixSettings, ... }:

let
  displayHotplug = pkgs.writeShellApplication {
    name = "blix-display-hotplug";
    runtimeInputs = [ pkgs.coreutils pkgs.feh pkgs.gawk pkgs.systemd pkgs.util-linux pkgs.xrandr pkgs.xset ];
    text = lib.replaceStrings [ "@blix-settings-apply@" ]
      [ "${blixSettings}/bin/blix-settings-apply" ]
      (builtins.readFile ./display-hotplug.sh);
  };
in
{
  home.packages = [ displayHotplug ];

  systemd.user.targets.blix-session.Unit.Wants = [ "blix-display-hotplug.service" ];
  systemd.user.services.blix-display-hotplug = {
    # Restart during a Home Manager switch in an already-running session.
    Install.WantedBy = [ "blix-session.target" ];
    Unit = {
      Description = "Configure monitor layout on hotplug";
      PartOf = [ "blix-session.target" ];
      After = [ "blix-lock.service" ];
    };
    Service = {
      Type = "exec";
      ExecStart = "${displayHotplug}/bin/blix-display-hotplug";
      Environment = lib.mapAttrsToList (name: value: "${name}=${value}") blixDisplayEnvironment;
      Restart = "on-failure";
      RestartSec = 1;
    };
  };
}
