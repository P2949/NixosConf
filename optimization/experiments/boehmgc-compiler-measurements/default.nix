# Boehm GC compiler-comparison measurements (clang, ThinLTO, CPU target, toolchain bridge).
{
  pkgs,
  inputs,
  repository,
  systemConfig,
}:
let
  comparisonNames = [
    "clang-cpu"
    "thinlto"
    "cpu-thinlto"
    "toolchain-bridge"
  ];
  measurements = pkgs.lib.genAttrs comparisonNames (
    comparison:
    import ./measurement.nix {
      inherit
        pkgs
        inputs
        repository
        systemConfig
        comparison
        ;
      targetAttributes = {
        stock = "boehmgc-${comparison}-measurement-stock";
        candidate = "boehmgc-${comparison}-measurement-candidate";
      };
    }
  );
  expressionMeasurement = import ./measurement.nix {
    inherit
      pkgs
      inputs
      repository
      systemConfig
      ;
    comparison = "thinlto";
    expressionTargets = true;
    targetAttributes = {
      stock = "commands.stock";
      candidate = "commands.candidate";
    };
  };
in
{
  packages = pkgs.lib.concatMapAttrs (comparison: experiment: {
    "boehmgc-${comparison}-measurement-stock" = experiment.commands.stock;
    "boehmgc-${comparison}-measurement-candidate" = experiment.commands.candidate;
    "boehmgc-${comparison}-measurement-spec" = experiment.spec;
    "boehmgc-${comparison}-measurement-build" = experiment.build;
  }) measurements;
  checks.boehmgc-compiler-preparation =
    let
      comparisons = map (
        comparison: import ./build.nix { inherit pkgs repository comparison; }
      ) comparisonNames;
      audits = pkgs.lib.concatMap (
        comparison:
        map (package: package.audit) (
          pkgs.lib.filter (package: package ? audit) (builtins.attrValues comparison.libraries)
        )
      ) comparisons;
    in
    pkgs.runCommand "check-boehmgc-compiler-preparation"
      {
        nativeBuildInputs = [ pkgs.python3 ];
        GC_COMPILER_ARTIFACTS = builtins.toJSON (map (comparison: comparison.metadata) comparisons);
        GC_COMPILER_MEASUREMENT_ARTIFACTS = builtins.toJSON (
          map (experiment: experiment.build) (builtins.attrValues measurements)
        );
        GC_COMPILER_EXPRESSION_ARTIFACTS = builtins.toJSON [ expressionMeasurement.build ];
        GC_COMPILER_EXPRESSION_SOURCE = ./measurement.nix;
        requiredAuditOutputs = audits;
        requiredLibraryOutputs = pkgs.lib.concatMap (
          comparison: builtins.attrValues comparison.libraries
        ) comparisons;
      }
      ''
        export PYTHONDONTWRITEBYTECODE=1
        export PYTHONPATH=${../../provenance}:${../../runners}
        python ${../../runners}/test_gc_compiler.py
        touch "$out"
      '';
}
