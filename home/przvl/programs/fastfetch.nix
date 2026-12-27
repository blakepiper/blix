{ config, lib, ... }:

{
  options.blix.fastfetch.showGpu = lib.mkEnableOption "GPU reporting in Fastfetch";

  config.programs.fastfetch = {
    enable = true;
    settings = {
      logo.source = "nixos";
      modules = [
        "title" "separator" "os" "kernel" "uptime" "packages" "shell" "terminal" "cpu"
      ] ++ lib.optional config.blix.fastfetch.showGpu "gpu"
        ++ [ "memory" ]
        ++ lib.optional config.blix.hardware.hasBattery "battery"
        ++ [ "colors" ];
    };
  };
}
