{ config, osConfig, lib, pkgs, blixSettings, ... }:

let
  display = config.blix.display;
  xserver = osConfig.services.xserver;
  wallpaper = config.blix.display.wallpaper;
  primaryScaleFrom = config.blix.display.primaryScaleFrom;
  # One environment feeds shell startup, the X session and the hotplug unit.
  displayEnvironment = {
    BLIX_DISPLAY_LAYOUT = display.layout;
    BLIX_PRIMARY_OUTPUT = if display.primaryOutput == null then "" else display.primaryOutput;
    BLIX_PRIMARY_ROTATION = display.primaryRotation;
    BLIX_DISPLAY_DPI = if display.dpi == null then "" else toString display.dpi;
    BLIX_EXTERNAL_OUTPUT = if display.externalOutput == null then "" else display.externalOutput;
    BLIX_ADDITIONAL_EXTERNAL_OUTPUTS = lib.concatStringsSep " " display.additionalExternalOutputs;
    BLIX_MIRROR_MODE = display.mirrorMode;
    BLIX_MIRROR_RATE = if display.mirrorRate == null then "" else display.mirrorRate;
    BLIX_PRIMARY_SCALE_FROM = if primaryScaleFrom == null then "" else primaryScaleFrom;
    BLIX_WALLPAPER = if wallpaper == null then "" else wallpaper;
  };
  sessionSettings = pkgs.writeShellApplication {
    name = "blix-session-settings";
    runtimeInputs = [ pkgs.xset ] ++ lib.optional (display.dpi != null) pkgs.xrdb;
    text = ''
      xset r rate ${toString xserver.autoRepeatDelay} ${toString (builtins.div 1000 xserver.autoRepeatInterval)}
      xset s off
      xset +dpms
      xset dpms 0 0 ${toString display.blankAfterSeconds}
    '' + lib.optionalString (display.dpi != null) ''
      xrdb -merge ${config.home.file.${config.xresources.path}.source}
    '' + ''
      # The flake provides defaults; restore user choices after those defaults.
      ${blixSettings}/bin/blix-settings-apply apply-session
    '';
  };
in
{
  _module.args = {
    blixDisplayEnvironment = displayEnvironment;
    blixSessionSettings = sessionSettings;
  };

  # Firefox needs XInput2 scroll events for native two-finger history swipes.
  home.sessionVariables = displayEnvironment // { MOZ_USE_XINPUT2 = "1"; };
  xresources.properties = lib.mkIf (display.dpi != null) { "Xft.dpi" = display.dpi; };

  # Manual Gammastep commands should use X11 instead of probing Wayland first.
  xdg.configFile."gammastep/config.ini".text = ''
    [general]
    adjustment-method=randr
  '';
  home.file = {
    ".config/mimeapps.list".source = ./config/mimeapps.list;
    ".config/picom/picom.conf" = {
      source = ./config/picom/picom.conf;
      onChange = ''
        # First activation can run before a user bus or desktop session exists.
        if ${pkgs.systemd}/bin/systemctl --user is-active --quiet blix-picom.service 2>/dev/null; then
          ${pkgs.systemd}/bin/systemctl --user try-restart blix-picom.service
        fi
      '';
    };
    "Pictures/Screenshots/.keep".text = "";
  };
}
