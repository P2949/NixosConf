# Package-set construction: stable pkgs and unstable pkgs. `pkgsMesa` is the stable set:
# nixos-26.11 ships Mesa newer than the retired 26.2.6 backport.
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

  pkgsMesa = pkgs;
}
