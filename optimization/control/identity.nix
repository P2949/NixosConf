# Explicit experiment admission gate. Ordinary workstation applications may change the desktop;
# measurements still require the frozen control, which this check compares against `stock.nix`.
{
  pkgs,
  inputs,
  repository,
  systemConfig,
  recoverySystem,
}:
let
  stock = import ./stock.nix;
in
pkgs.runCommand "check-optimization-control-identity"
  {
    actualLockSha256 = builtins.hashFile "sha256" (repository + "/flake.lock");
    expectedLockSha256 = stock.lockSha256;
    actualNixpkgsRevision = inputs.nixpkgs.rev;
    expectedNixpkgsRevision = stock.nixpkgsRevision;
    actualNormal = builtins.unsafeDiscardStringContext (
      toString systemConfig.config.system.build.toplevel
    );
    expectedNormal = stock.normal;
    actualPersistentRoot = builtins.unsafeDiscardStringContext (
      toString systemConfig.config.specialisation.persistent-root.configuration.system.build.toplevel
    );
    expectedPersistentRoot = stock.persistentRoot;
    actualRecoveryIso = builtins.unsafeDiscardStringContext (
      toString recoverySystem.config.system.build.isoImage
    );
    expectedRecoveryIso = stock.recoveryIso;
  }
  ''
    if [ "$actualLockSha256" != "$expectedLockSha256" ] ||
       [ "$actualNixpkgsRevision" != "$expectedNixpkgsRevision" ] ||
       [ "$actualNormal" != "$expectedNormal" ] ||
       [ "$actualPersistentRoot" != "$expectedPersistentRoot" ] ||
       [ "$actualRecoveryIso" != "$expectedRecoveryIso" ]; then
      echo "Evaluated system differs from frozen optimization control" >&2
      exit 1
    fi
    touch "$out"
  ''
