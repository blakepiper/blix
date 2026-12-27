# Workstation user composition, shared by zen, t490 and the desktop profile.
{ pkgs, ... }:

{
  imports = [
    ./base.nix
    ./packages.nix
    ./appearance.nix
    ./programs
    ./programs/power.nix
    ./hardware/display-options.nix
    ./programs/settings.nix
    ./environments/i3.nix
    ./environments/hyprland.nix
  ];

  home.packages = with pkgs; [ mpv ];
}
