# Optimization subsystem root: assembles the disjoint package and check sets of each family.
# Families live in experiments/; the frozen control identity gate lives in control/.
{
  pkgs,
  inputs,
  repository,
  systemConfig,
  recoverySystem,
}:
let
  model = import ./experiment/model.nix { inherit (pkgs) lib; };
  common = {
    inherit
      pkgs
      inputs
      repository
      systemConfig
      ;
  };

  families = {
    zstd-skylake = import ./experiments/zstd-skylake (common // { inherit model; });
    boehmgc-nix-evaluation = import ./experiments/boehmgc-nix-evaluation (common // { inherit model; });
    boehmgc-compiler-measurements = import ./experiments/boehmgc-compiler-measurements common;
    boehmgc-pgo = import ./experiments/boehmgc-pgo { inherit pkgs repository; };
  };
  thinlto = import ./experiments/boehmgc-thinlto {
    inherit pkgs repository;
    inherit (families.boehmgc-nix-evaluation) corpus;
  };
  all = families // {
    boehmgc-thinlto = thinlto;
  };

  # `//` silently overwrites on a name clash; family outputs must be disjoint.
  disjoint =
    what: sets:
    let
      names = builtins.concatMap builtins.attrNames sets;
      duplicated = builtins.filter (n: builtins.length (builtins.filter (m: m == n) names) > 1) names;
    in
    assert duplicated == [ ] || throw "optimization ${what}: conflicting names: ${toString duplicated}";
    builtins.foldl' (a: b: a // b) { } sets;

  checks = disjoint "checks" (
    map (family: family.checks) (builtins.attrValues all)
    ++ [
      {
        optimization-runtime-statistics =
          pkgs.runCommand "check-optimization-runtime-statistics"
            {
              nativeBuildInputs = [
                pkgs.python3
                pkgs.ruff
              ];
            }
            ''
              cp -r ${./provenance} provenance
              cp -r ${./runners} runners
              chmod -R u+w provenance runners
              python -m py_compile provenance/*.py runners/*.py
              ruff format --check provenance runners
              ruff check --select E4,E7,E9,F provenance runners
              export PYTHONDONTWRITEBYTECODE=1
              python ${./provenance}/test_runtime.py
              python ${./runners}/test_statistics.py
              PYTHONPATH=${./provenance}:${./runners} python ${./runners}/test_zstd.py
              PYTHONPATH=${./provenance}:${./runners} python ${./runners}/test_nix_evaluation.py
              touch "$out"
            '';
      }
    ]
  );
  integrationNames = [
    "boehmgc-compiler-preparation"
    "nix-evaluation-gc-consumers"
  ];
in
{
  packages = disjoint "packages" (
    map (family: family.packages) (builtins.attrValues all)
    ++ [
      {
        optimization-control-identity = import ./control/identity.nix {
          inherit
            pkgs
            inputs
            repository
            systemConfig
            recoverySystem
            ;
        };
      }
    ]
  );
  fastChecks = builtins.removeAttrs checks integrationNames;
  integrationChecks = pkgs.lib.filterAttrs (name: _: builtins.elem name integrationNames) checks;
}
