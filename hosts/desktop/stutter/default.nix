# Desktop instance of Stutter: service selection, pinned binary hash and host-local tooling.
# The reusable service (options, unit rendering) lives in modules/workstation/stutter.
{ ... }:

{
  imports = [
    ./kernels.nix
    ./validation.nix
    ./tools.nix
    ../../../modules/workstation/stutter
  ];

  # Stutter's bounded always-on service (controller as the desktop account plus a root worker).
  # The binary is the release build of the Stutter commit pinned in flake.nix, added to the store
  # with `nix-store --add-fixed sha256` and pinned here by the hash of the file.
  # 26.11: rebuilt locally from the same pinned source (9cfca635) in the Stutter dev shell with nixpkgs
  # overridden to the 26.11 lock, because the 26.05 build's interpreter was a glibc-2.42 store path.
  services.stutterBounded = {
    enable = true;
    binarySha256 = "178b15070bfd390f66747cb22bc39f0d250b6e458ee2453f5a9e0881f37319b5";
  };
}
