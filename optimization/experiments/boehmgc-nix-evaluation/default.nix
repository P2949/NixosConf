# Boehm GC measured through Nix evaluation: stock versus CPU-target libgc consumers.
# `corpus` is shared with the ThinLTO functional check.
{
  pkgs,
  inputs,
  repository,
  systemConfig,
  model,
}:
let
  experiment = import ./packages.nix { inherit pkgs; };
  specification = model.normalizeSpec (import ./spec.nix);
  corpus = import ../../corpora/nix-evaluation.nix { inherit pkgs; };
  build = import ./build.nix {
    inherit
      pkgs
      inputs
      repository
      systemConfig
      specification
      corpus
      ;
    packages = experiment;
  };
in
{
  inherit corpus;
  packages = {
    boehmgc-stock = experiment.stock;
    boehmgc-cpu-target = experiment.candidate;
    nix-evaluation-corpus = corpus;
    nix-evaluation-spec = pkgs.writeText "nix-evaluation-specification.json" (
      builtins.toJSON specification + "\n"
    );
    nix-evaluation-build-provenance = build;
    optimization-nix-evaluation-runner = pkgs.writeShellApplication {
      name = "nixos-optimization-nix-evaluation";
      runtimeInputs = [
        pkgs.python3
        pkgs.git
        pkgs.util-linux
        pkgs.systemd
      ];
      text = ''
        export PYTHONDONTWRITEBYTECODE=1
        export PYTHONPATH=${../../provenance}:${../../runners}
        exec python ${../../runners}/nix_evaluation.py "$@"
      '';
    };
    nix-evaluation-stock = experiment.stockCommand;
    nix-evaluation-candidate = experiment.candidateCommand;
  };
  checks.nix-evaluation-gc-consumers =
    pkgs.runCommand "check-nix-evaluation-gc-consumers" { nativeBuildInputs = [ pkgs.gnugrep ]; }
      ''
        export NIX_REMOTE=local
        export NIX_STATE_DIR="$TMPDIR/nix-state"
        export NIX_STORE_DIR="$TMPDIR/nix-store"
        export NIX_LOG_DIR="$TMPDIR/nix-log"
        LD_DEBUG=libs ${experiment.stockCommand}/bin/nix-evaluation --version > stock.version 2> stock.loader
        LD_DEBUG=libs ${experiment.candidateCommand}/bin/nix-evaluation --version > candidate.version 2> candidate.loader
        grep -F 'calling init: ${experiment.stock}/lib/libgc.so.1' stock.loader
        grep -F 'calling init: ${experiment.candidate}/lib/libgc.so.1' candidate.loader
        cmp stock.version candidate.version
        test "$(cat stock.version)" = 'nix (Nix) ${experiment.consumer.version}'
        ${experiment.stockCommand}/bin/nix-evaluation --extra-experimental-features nix-command eval --raw --expr "builtins.toString (builtins.foldl' (a: b: a + b) 0 (builtins.genList (x: x) 100000))" > stock.evaluation
        ${experiment.candidateCommand}/bin/nix-evaluation --extra-experimental-features nix-command eval --raw --expr "builtins.toString (builtins.foldl' (a: b: a + b) 0 (builtins.genList (x: x) 100000))" > candidate.evaluation
        cmp stock.evaluation candidate.evaluation
        test "$(cat stock.evaluation)" = 4999950000
        touch "$out"
      '';
}
