# Local provenance of the pinned Stutter binary, checked against what this configuration actually pins. It records how
# the file was built on this machine; it is not an independent reproduction.
{
  config,
  inputs,
  lib,
  ...
}:

let
  attestation = lib.importJSON ./stutter-attestation.json;
in
{
  system.configurationRevision = inputs.self.rev or inputs.self.dirtyRev or null;

  assertions = [
    {
      assertion = attestation.sourceRevision == inputs.stutter.rev;
      message = "stutter-attestation.json was made for another Stutter revision than flake.nix pins";
    }
    {
      assertion = attestation.binarySha256 == config.services.stutterBounded.binarySha256;
      message = "stutter-attestation.json attests another binary than services.stutterBounded.binarySha256";
    }
    {
      assertion =
        attestation.cargoLockSha256 == builtins.hashFile "sha256" "${inputs.stutter}/Cargo.lock";
      message = "stutter-attestation.json was made with another Cargo.lock than the pinned source holds";
    }
    {
      assertion = attestation.cleanTree;
      message = "the pinned Stutter binary must come from a clean source tree";
    }
  ];
}
