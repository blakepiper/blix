# Package policy and Home Manager integration are shared by every host.
{ nixpkgs, home-manager }:

{ modules, system ? "x86_64-linux", specialArgs ? { } }:
nixpkgs.lib.nixosSystem {
  inherit specialArgs;
  modules = [
    {
      nixpkgs.hostPlatform = nixpkgs.lib.mkDefault system;
    }
    home-manager.nixosModules.home-manager
  ] ++ modules;
}
