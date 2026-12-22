# Boehm GC profile-guided optimization: instrumented builds, training and profile merge.
{ pkgs, repository }:
let
  experiment = import ./packages.nix { inherit pkgs; };
  training = import ./training.nix {
    inherit pkgs repository;
    packages = experiment;
  };
in
{
  packages = {
    boehmgc-pgo-instrumented = experiment.instrumented.generic;
    boehmgc-pgo-cpu-instrumented = experiment.instrumented.skylake;
    boehmgc-pgo-training = training;
    boehmgc-pgo-profile = import ./merge.nix {
      inherit pkgs training;
      variant = "generic";
    };
    boehmgc-pgo-cpu-profile = import ./merge.nix {
      inherit pkgs training;
      variant = "skylake";
    };
  };
  checks.boehmgc-pgo-tools =
    pkgs.runCommand "check-boehmgc-pgo-profile-tools"
      {
        nativeBuildInputs = [
          pkgs.python3
          pkgs.ruff
        ];
      }
      ''
        cp ${./merge.py} merge.py
        python -m py_compile merge.py
        ruff check --select E4,E7,E9,F merge.py
        ruff format --check merge.py
        touch "$out"
      '';
}
