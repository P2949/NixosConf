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
    binarySha256 = "05f5a748727d92072d41ff04ae09f469c184ed0c25c0de92ae939d66e116f656";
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
