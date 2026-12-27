{ lib, ... }:

{
  imports = [ ./workstation.nix ];

  blix.machine.type = lib.mkDefault "desktop";
}
