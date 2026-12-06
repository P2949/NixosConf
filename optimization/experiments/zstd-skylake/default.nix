# zstd Skylake codegen experiment: the first, smallest experiment family.
{
  pkgs,
  inputs,
  repository,
  systemConfig,
  model,
}:
let
  specification = model.normalizeSpec (import ./spec.nix);
  corpus = import ../../corpora/silesia.nix { inherit pkgs; };
  candidate = import ../../stages/cpu-codegen.nix { inherit (pkgs) lib; } (
    { package = pkgs.zstd; } // specification.stage.parameters
  );
  buildManifest = import ../../provenance/build.nix {
    inherit
      pkgs
      inputs
      repository
      systemConfig
      specification
      corpus
      ;
    targets = {
      stock = pkgs.zstd;
      inherit candidate;
    };
  };
in
{
  packages = {
    zstd-stock = pkgs.zstd;
    zstd-cpu-target = candidate;
    silesia-corpus = corpus;
    optimization-spec = pkgs.writeText "experiment-spec.json" (builtins.toJSON specification + "\n");
    optimization-build-provenance = buildManifest;
    optimization-zstd-runner = pkgs.writeShellApplication {
      name = "nixos-optimization-zstd";
      runtimeInputs = [
        pkgs.python3
        pkgs.git
        pkgs.util-linux
        pkgs.systemd
      ];
      text = ''
        export PYTHONDONTWRITEBYTECODE=1
        export PYTHONPATH=${../../provenance}:${../../runners}
        exec python ${../../runners}/zstd.py "$@"
      '';
    };
  };
  checks.optimization-schema =
    assert import ../../experiment/test.nix { inherit (pkgs) lib; };
    assert pkgs.lib.hasInfix "-nixos-opt-cpu-" (toString candidate);
    pkgs.runCommand "check-optimization-schema" { } ''touch "$out"'';
}
