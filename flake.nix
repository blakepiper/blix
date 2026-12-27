{
  description = "Blake's NixOS configuration";

  inputs = {
    nixpkgs.url = "github:NixOS/nixpkgs/nixos-unstable";
    home-manager = {
      url = "github:nix-community/home-manager";
      inputs.nixpkgs.follows = "nixpkgs";
    };
  };

  outputs = { nixpkgs, home-manager, ... }:
    let
      mkHost = import ./lib/mk-host.nix { inherit nixpkgs home-manager; };
    in
    {
      nixosConfigurations = {
        t490 = mkHost { modules = [ ./hosts/t490 ]; };
        desktop = mkHost { modules = [ ./hosts/desktop ]; };
        zen = mkHost { modules = [ ./hosts/zen ]; };
      };

      packages = nixpkgs.lib.genAttrs [ "x86_64-linux" "aarch64-linux" ] (system: {
        codex = nixpkgs.legacyPackages.${system}.codex;
      });

      checks = nixpkgs.lib.genAttrs [ "x86_64-linux" ] (system:
        import ./tests {
          inherit mkHost;
          inherit (nixpkgs) lib;
          pkgs = nixpkgs.legacyPackages.${system};
        }
      );
    };
}
