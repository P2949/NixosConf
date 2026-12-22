{
  inputs,
  pkgs,
  pkgsUnstable,
  username,
  desktopSystem,
  repoSource,
}:
let
  architectureChecks =
    pkgs.lib.genAttrs
      [
        "architecture-boundaries"
        "architecture-cycles"
        "architecture-ownership"
        "architecture-optimization-isolation"
        "architecture-test-isolation"
        "repository-hygiene"
        "module-contracts"
      ]
      (
        name:
        pkgs.runCommand "check-${name}"
          {
            src = repoSource;
            nativeBuildInputs = [ pkgs.python3 ];
          }
          ''
            cd "$src"
            export PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$src/scripts"
            python -P -m repository check ${name} .
            touch "$out"
          ''
      )
    // {
      architecture-fixtures =
        pkgs.runCommand "check-architecture-fixtures"
          {
            src = repoSource;
            nativeBuildInputs = [
              pkgs.python3
              pkgs.git
              pkgs.ruff
            ];
          }
          ''
            cd "$src"
            export PYTHONDONTWRITEBYTECODE=1
            ruff format --no-cache --check scripts/repository tests/architecture
            # E4,E7,E9,F pins the previous default set: 26.11's ruff widened its defaults.
            ruff check --no-cache --select E4,E7,E9,F scripts/repository tests/architecture
            python tests/architecture/test_rules.py
            python tests/architecture/test_domains.py
            touch "$out"
          '';
    };
in
{
  fastChecks = architectureChecks // {
    proton-lab =
      pkgs.runCommand "check-proton-lab"
        {
          src = repoSource;
          nativeBuildInputs = [
            pkgs.python3
            pkgs.ruff
          ];
        }
        ''
          cd "$src"
          export PYTHONDONTWRITEBYTECODE=1
          ruff format --no-cache --check packages/proton/lab scripts/proton-lab tests/packages/proton
          ruff check --no-cache --select E4,E7,E9,F packages/proton/lab scripts/proton-lab tests/packages/proton
          python tests/packages/proton/test_lab.py
          touch "$out"
        '';

    ephemeral-root-scripts =
      pkgs.runCommand "check-ephemeral-root-scripts"
        {
          src = repoSource;
          nativeBuildInputs = [
            pkgs.python3
            pkgs.ruff
          ];
        }
        ''
          cd "$src"
          export PYTHONDONTWRITEBYTECODE=1
          ruff format --no-cache --check tests/storage/ephemeral-root
          ruff check --no-cache --select E4,E7,E9,F tests/storage/ephemeral-root
          # The VM driver executes probes.py then driver.py after an injected data prefix; both
          # must compile together without Nix interpolation.
          cat tests/storage/ephemeral-root/probes.py tests/storage/ephemeral-root/driver.py > "$TMPDIR/script.py"
          python -c 'import sys; compile(open(sys.argv[1]).read(), "ephemeral-root", "exec")' "$TMPDIR/script.py"
          ! grep -n '\$\{' tests/storage/ephemeral-root/probes.py tests/storage/ephemeral-root/driver.py
          touch "$out"
        '';

    gpu-policy = import ./workstation/gpu-policy { inherit pkgs; };
    gamemode-gpu-profile = import ./packages/gamemode-gpu-profile { inherit pkgs; };
    validation-selection =
      pkgs.runCommand "check-validation-selection"
        {
          src = repoSource;
          nativeBuildInputs = [ pkgs.python3 ];
        }
        ''
          cd "$src"
          export PYTHONDONTWRITEBYTECODE=1
          python tests/validation/test_selection.py
          python tests/validation/test_ci_targets.py
          touch "$out"
        '';

    local-validation-policy =
      pkgs.runCommand "check-local-validation-policy"
        {
          src = repoSource;
          nativeBuildInputs = [
            pkgs.python3
            pkgs.git
            pkgs.bash
            pkgs.shellcheck
            pkgs.ruff
          ];
        }
        ''
          cd "$src"
          export PYTHONDONTWRITEBYTECODE=1
          shellcheck scripts/validate scripts/setup-local-validation scripts/repo .githooks/pre-commit .githooks/pre-push
          ruff format --no-cache --check scripts/validation tests/validation
          ruff check --no-cache --select E4,E7,E9,F scripts/validation tests/validation
          python scripts/validation/policy.py .
          python tests/validation/test_admission.py
          python tests/validation/test_source_binding.py
          python tests/validation/test_hooks.py
          python tests/validation/test_output.py
          python tests/validation/test_policy.py
          touch "$out"
        '';

    repo-discovery =
      pkgs.runCommand "check-repo-discovery"
        {
          src = repoSource;
          nativeBuildInputs = [
            pkgs.python3
            pkgs.git
            pkgs.ruff
            pkgs.shellcheck
          ];
        }
        ''
          cd "$src"
          export PYTHONDONTWRITEBYTECODE=1
          shellcheck scripts/repo
          ruff format --no-cache --check tests/discovery
          ruff check --no-cache --select E4,E7,E9,F tests/discovery
          python tests/discovery/test_repo.py
          touch "$out"
        '';

    markdown-links =
      pkgs.runCommand "check-markdown-links"
        {
          src = repoSource;
          nativeBuildInputs = [ pkgs.python3 ];
        }
        ''
          cd "$src"
          export PYTHONDONTWRITEBYTECODE=1
          python tests/test_markdown_links.py
          python scripts/check-markdown-links.py .
          touch "$out"
        '';
    activation-safety-config = import ./workstation/activation-safety/config.nix { inherit pkgs; };
    btrfs-maintenance-config = import ./storage/btrfs-maintenance/config.nix { inherit pkgs; };

    activation-safety = import ./workstation/activation-safety/guard.nix { inherit pkgs; };
    ephemeral-root-shell = import ../modules/storage/ephemeral-btrfs-root/check.nix { inherit pkgs; };
    btrfs-maintenance-shell = import ../modules/storage/btrfs-maintenance/check.nix { inherit pkgs; };
    maintenance-guard = import ./storage/btrfs-maintenance/guard.nix {
      inherit pkgs;
    };

    commander-core-config = import ./hardware/commander-core/config.nix {
      inherit pkgs inputs;
    };

    commander-core-python = import ./hardware/commander-core/python.nix {
      inherit pkgs;
      src = inputs.liquidctl-pr886;
    };

    baseline-collector =
      pkgs.runCommand "check-baseline-collector"
        {
          nativeBuildInputs = [
            pkgs.bash
            pkgs.shellcheck
          ];
        }
        ''
          bash -n ${../scripts/nixos-baseline-info.sh}
          shellcheck ${../scripts/nixos-baseline-info.sh}
          touch "$out"
        '';

    desktop-evaluation = import ./workstation/evaluation {
      inherit pkgs pkgsUnstable username;
      inherit (desktopSystem) config;
    };

    stutter-service-config = import ./workstation/stutter/service-config.nix {
      inherit pkgs username desktopSystem;
    };

    stutter-validation-units = import ./workstation/stutter/validation-units.nix {
      inherit pkgs desktopSystem;
      stutterSource = inputs.stutter;
    };

    stutter-research-config = import ./workstation/stutter/research.nix {
      inherit pkgs username desktopSystem;
    };

    ephemeral-root-config = import ./storage/ephemeral-root/config.nix {
      inherit pkgs;
    };

    formatting =
      pkgs.runCommand "check-nix-formatting"
        {
          src = repoSource;
          nativeBuildInputs = [
            pkgs.nixfmt-tree
          ];
        }
        ''
          cp -r "$src" source
          chmod -R u+w source
          cd source

          treefmt             --ci             --tree-root .             --walk filesystem

          touch "$out"
        '';

    statix =
      pkgs.runCommand "check-statix"
        {
          src = repoSource;
          nativeBuildInputs = [
            pkgs.statix
          ];
        }
        ''
          cd "$src"

          statix check .

          touch "$out"
        '';

    deadnix =
      pkgs.runCommand "check-deadnix"
        {
          src = repoSource;
          nativeBuildInputs = [
            pkgs.deadnix
          ];
        }
        ''
          cd "$src"

          deadnix             --fail             --exclude hosts/desktop/hardware-configuration.nix             --             .

          touch "$out"
        '';
  };

  packages = {
    benchmark-appliance-test = import ./images/benchmark-appliance.nix { inherit inputs pkgs; };
    immutable-etc-userborn = import ./system-models/immutable-etc.nix { inherit pkgs; };
    aarch64-binfmt = import ./system-models/aarch64-binfmt.nix { inherit pkgs; };
    kexec-diagnostic-test = import ./images/kexec-diagnostic.nix { inherit inputs pkgs; };
    distributed-builds = import ./build/distributed-builds.nix { inherit pkgs; };
    granular-impermanence = import ./storage/granular-impermanence.nix {
      inherit inputs pkgs;
    };
    blank-disk-reconstruction = import ./storage/ephemeral-root/reconstruction.nix {
      inherit
        desktopSystem
        inputs
        pkgs
        username
        ;
    };
    activation-safety-actions = import ./workstation/activation-safety/actions.nix { inherit pkgs; };
    stock-contamination-negative = import ./workstation/stock-contamination.nix { inherit pkgs; };
    workstation-smoke = import ./workstation/smoke.nix {
      inherit
        inputs
        pkgs
        pkgsUnstable
        username
        ;
    };

    reset-control = import ./storage/ephemeral-root/reset-control.nix {
      inherit inputs pkgs;
    };

    impermanence-root-safety = import ./storage/ephemeral-root/safety.nix {
      inherit pkgs;
    };

    interrupted-recovery-debug = import ./storage/ephemeral-root/interrupted-recovery-debug.nix {
      inherit inputs pkgs;
    };
    interrupted-recovery = import ./storage/ephemeral-root/interrupted-recovery.nix {
      inherit inputs pkgs;
    };

    persistent-identity = import ./storage/ephemeral-root/persistent-identity.nix {
      inherit inputs pkgs;
    };

    persistent-fallback = import ./storage/ephemeral-root/persistent-fallback.nix {
      inherit inputs pkgs;
    };
  };

}
