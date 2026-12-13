# Desktop instance of Stutter: service selection, pinned binary hash and host-local tooling.
# The reusable service (options, unit rendering) lives in modules/workstation/stutter.
{ ... }:

{
  imports = [
    ./kernels.nix
    ./stutter-attestation.nix
    ./validation.nix
    ./tools.nix
    ../../../modules/workstation/stutter
  ];

  # Stutter's bounded always-on service (controller as the desktop account plus a root worker).
  # The binary is the release build of the Stutter commit pinned in flake.nix, added to the store
  # with `nix-store --add-fixed sha256` and pinned here by the hash of the file.
  stutterValidationKernels.enable = true;

  services.stutterBounded = {
    enable = true;
    binarySha256 = "7b7da89e07d1260dbbeedc2f1ec7dc611a4c4657bad6c855ee6159a2a9850a49";
    # The separately authorized Stutter research control. liveLaunch selects the composed launch
    # host and childFunnel the child-study funnel; a campaign still needs its own consented intent,
    # lease and safe window.
    research = {
      enable = true;
      liveLaunch = true;
      childFunnel = true;
    };
  };
}
