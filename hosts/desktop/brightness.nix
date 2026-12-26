# External monitors use DDC/CI rather than the laptop backlight interface.
{ pkgs, ... }:

let
  brightness = pkgs.writeShellApplication {
    name = "blix-monitor-brightness";
    text = ''
      exec ${pkgs.python3}/bin/python3 ${./monitor-brightness.py} ${pkgs.ddcutil}/bin/ddcutil "$@"
    '';
  };
in
{
  home.packages = [ brightness ];
  systemd.user.services.blix-monitor-brightness = {
    Unit = {
      Description = "Coalesce monitor brightness updates outside the window manager";
      PartOf = [ "blix-session.target" ];
    };
    Service = {
      ExecStart = "${brightness}/bin/blix-monitor-brightness serve";
      RuntimeDirectory = "blix-monitor-brightness";
      RuntimeDirectoryMode = "0700";
      Restart = "on-failure";
      RestartSec = 2;
    };
    Install.WantedBy = [ "blix-session.target" ];
  };
}
