{ lib, ... }:

{
  options.blix.display = {
    layout = lib.mkOption {
      type = lib.types.enum [ "mirror" "extend" ];
      default = "extend";
      description = "Mirror configured external outputs or extend across all connected monitors.";
    };
    primaryOutput = lib.mkOption {
      type = lib.types.nullOr lib.types.str;
      description = "Primary XRandR connector; null selects the first connected output at runtime.";
    };
    primaryRotation = lib.mkOption {
      type = lib.types.enum [ "normal" "left" "right" "inverted" ];
      default = "normal";
      description = "XRandR rotation of the primary panel, applied on startup and hotplug.";
    };
    dpi = lib.mkOption {
      type = lib.types.nullOr lib.types.ints.positive;
      default = null;
      description = "Optional X11 and Xft DPI for fonts and application UI sizing.";
    };
    blankAfterSeconds = lib.mkOption {
      type = lib.types.ints.unsigned;
      default = 0;
      description = "Idle time before DPMS powers off the display; zero disables automatic blanking.";
    };
    externalOutput = lib.mkOption {
      type = lib.types.nullOr lib.types.str;
      default = null;
      description = "External XRandR connector to mirror; null when none is configured.";
    };
    additionalExternalOutputs = lib.mkOption {
      type = lib.types.listOf lib.types.str;
      default = [];
      description = "Additional XRandR connector glob patterns to mirror, including dynamic dock outputs.";
    };
    mirrorMode = lib.mkOption {
      type = lib.types.str;
      default = "1920x1080";
      description = "Mode used for the mirrored external output.";
    };
    mirrorRate = lib.mkOption {
      type = lib.types.nullOr lib.types.str;
      default = null;
      description = "Optional fixed mirrored refresh rate; null selects each output's highest available rate.";
    };
    primaryScaleFrom = lib.mkOption {
      type = lib.types.nullOr lib.types.str;
      default = null;
      description = "Logical XRandR mode used for the primary output outside mirror mode.";
    };
    wallpaper = lib.mkOption {
      type = lib.types.nullOr lib.types.str;
      default = null;
      description = "Path to the host wallpaper used by X11 and Wayland sessions.";
    };
  };
}
