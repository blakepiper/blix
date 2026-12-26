# Wayland compositor and screen locker for the Hyprland session.
{ ... }:
{
  programs.hyprland.enable = true;
  security.pam.services.hyprlock = { };
}
