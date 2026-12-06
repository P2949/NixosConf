# Boehm GC ThinLTO variants and their functional and metadata checks.
{
  pkgs,
  repository,
  corpus,
}:
let
  experiment = import ./packages.nix { inherit pkgs repository; };
in
{
  packages = {
    boehmgc-lto-clang-stock = experiment.variants.clang-stock;
    boehmgc-lto-clang-cpu = experiment.variants.clang-cpu;
    boehmgc-lto-clang-thinlto = experiment.variants.clang-thinlto;
    boehmgc-lto-clang-cpu-thinlto = experiment.variants.clang-cpu-thinlto;
    boehmgc-lto-matrix = experiment.manifest;
    boehmgc-lto-functional = import ./functional.nix {
      inherit pkgs corpus;
      packages = experiment;
    };
  };
  checks.boehmgc-thinlto-metadata =
    let
      metadataClosure = pkgs.closureInfo { rootPaths = [ experiment.manifest ]; };
    in
    pkgs.runCommand "check-boehmgc-thinlto-metadata-boundary" { } ''
      # Provenance strings must not retain compiler/bootstrap closures.
      test "$(wc -l < ${metadataClosure}/store-paths)" -eq 1
      grep -Fx '${experiment.manifest}' ${metadataClosure}/store-paths
      touch "$out"
    '';
}
