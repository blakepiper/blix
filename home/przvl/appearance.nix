{ config, lib, pkgs, ... }:

let
  tokyoGtk = pkgs.tokyonight-gtk-theme.override {
    colorVariants = [ "dark" ];
    sizeVariants = [ "standard" ];
    themeVariants = [ "default" ];
  };
in
{
  home.pointerCursor = {
    enable = true;
    package = pkgs.whitesur-cursors;
    name = "WhiteSur-cursors";
    size = lib.mkDefault 32;
    gtk.enable = true;
    x11.enable = true;
  };

  gtk.enable = true;
  gtk.font = { name = "JetBrainsMono Nerd Font"; size = 10; };
  gtk.theme = { name = "Tokyonight-Dark"; package = tokyoGtk; };
  gtk.gtk4.theme = config.gtk.theme;
  gtk.colorScheme = "dark";
  gtk.iconTheme = { name = "Adwaita"; package = pkgs.adwaita-icon-theme; };
  # Also expose the named theme to applications before a profile/session restart.
  xdg.dataFile."themes/Tokyonight-Dark".source = "${tokyoGtk}/share/themes/Tokyonight-Dark";
  dconf.settings."org/gnome/desktop/interface" = {
    color-scheme = "prefer-dark";
    gtk-theme = "Tokyonight-Dark";
    font-name = "JetBrainsMono Nerd Font 10";
    icon-theme = "Adwaita";
  };
  gtk.gtk3.extraConfig = lib.optionalAttrs (config.blix.display.dpi != null) {
    gtk-xft-dpi = config.blix.display.dpi * 1024;
  };
}
