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
  services.stutterBounded = {
    enable = true;
    binarySha256 = "d654fb9be1fd3478e51fc73d4c050d32b8c3277f85d0eb7d85366ba73d0af827";
    # The separately authorized Stutter research control. liveLaunch only selects the composed
    # launch host; a campaign still needs its own consented intent, lease and safe window.
    research = {
      enable = true;
      liveLaunch = true;
    };
  };
}
