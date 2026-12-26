final: prev:

{
  # Retain the original tool after its removal from nixpkgs.
  neofetch = final.callPackage ../packaging/neofetch { };
}
