# Package-set construction: stable pkgs, unstable pkgs and the graphics-only Mesa set.
{ inputs, system }:
let
  pkgs = inputs.nixpkgs.legacyPackages.${system};
in
{
  inherit pkgs;

  pkgsUnstable = import inputs.nixpkgs-unstable {
    inherit system;
    config.allowUnfree = true;
  };

  pkgsMesa = import ../packages/mesa {
    inherit pkgs;
    nixpkgsMesa = inputs.nixpkgs-mesa;
  };
}
