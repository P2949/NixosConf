# Architecture

This is the contract for where things live and what may depend on what. Policy rules are
enforced mechanically by `scripts/repository`; the checks print the rule ID, `path:line`, the
offending edge, the reason and the correction. [Repository policy](repository-policy.md) covers
workflow and [local validation](local-validation.md) covers admission.

## Ownership

| Area | Owns |
| --- | --- |
| `flake.nix`, `flake/` | Explicit construction of hosts, images, packages, validation and research outputs |
| `hosts/` | Physical facts and instance policy; the only place that selects devices, hashes and flags |
| `profiles/` | Role composition from reusable modules, never one specific host |
| `modules/` | Reusable features, their options and package APIs |
| `home/` | User and session policy (Home Manager) |
| `packages/` | Custom derivations with explicit sources, patches and build inputs |
| `images/` | Recovery, benchmark and diagnostic images |
| `optimization/` | Isolated experiment framework, frozen control and pinned corpus |
| `tests/` | Production definitions plus fixtures; never runtime implementation |
| `scripts/` | Local development and operator tooling |

## Dependency rules

An area may depend only on the areas listed; `flake/` and `tests/` compose everything. The data lives
in [`rules.json`](../scripts/repository/rules.json) together with the few reasoned exceptions
(the host allow-list consuming the home data manifests).

| Area | May depend on |
| --- | --- |
| `hosts/` | `hosts`, `profiles`, `modules`, `packages` |
| `profiles/` | `profiles`, `modules`, `packages` |
| `modules/` | `modules`, `packages` |
| `home/` | `home`, `packages` |
| `packages/` | `packages` |
| `images/` | `images`, `modules`, `packages` (the benchmark runner is passed in by the flake) |
| `optimization/` | `optimization`, `packages` |
| `scripts/` | `scripts` |

## Rules

Each rule is a flake check named below and a fixture in [`tests/architecture`](../tests/architecture).

### ARCH001
`architecture-boundaries`: a forbidden static dependency, a missing or escaping path, or a new
unresolved dynamic edge. Directory imports resolve to `default.nix`. Unresolved edges that already
exist are listed in `rules.json` and may not grow.

### ARCH002
`architecture-cycles`: an explicit structural import cycle, reported as the file chain. NixOS
configuration fixed-point references are not path edges and are not cycles.

### ARCH003
`architecture-ownership`: a selected USB identity, serial, pinned Stutter hash or physical disk in
reusable code. Declare a typed option with a neutral default and set it in `hosts/`.

### ARCH004
`architecture-optimization-isolation`: productive areas must not depend on `optimization/`. The
evaluated-closure exclusions in `modules/workstation/optimization-boundary.nix` and the negative
fixture `stock-contamination-negative` remain the semantic proof.

### ARCH005
`architecture-test-isolation`: production importing `tests/`, a VM fixture naming a real credential
path, or a fixture addressing a physical disk.

### REPO001
`repository-hygiene`: committed caches, build results, secrets, local receipts or scratch plans and logs.
Canonical evidence under `docs/baselines/` and `optimization/results/` is exempt.

### REPO002
`local-validation-policy`: hosted-CI detection and the admission tests; see
[local validation](local-validation.md).

### NIX001
`module-contracts`: every `mkOption` in reusable modules has a `type` and a `description`; the
domain checks for assertions and invalid combinations stay with their modules.

### VAL001
`validation-catalogue-integrity`: the [catalogue](../scripts/validation/catalogue.json) and the flake
outputs describe exactly the same targets, and fast-tier targets are checks.

### DOC001
`markdown-links`: every local Markdown link resolves, including heading anchors.

## Semantic map

Start at the entry, change the owner, expose through the interface, then run the focused check.
`./scripts/repo map` prints the same routes from [`domains.json`](../scripts/repository/domains.json).

| Domain | Entry | Owner | Interface | Focused checks |
| --- | --- | --- | --- | --- |
| `cpu-cooling` | [`hosts/desktop/default.nix`](../hosts/desktop/default.nix) | [`modules/hardware/intel-package-power`](../modules/hardware/intel-package-power), [`modules/hardware/commander-core`](../modules/hardware/commander-core) | `hardware.intelPackagePower, hardware.commanderCore` | `commander-core-config`, `commander-core-python` |
| `gpu` | [`hosts/desktop/gpu-policy.nix`](../hosts/desktop/gpu-policy.nix) | [`modules/hardware/lact-policy`](../modules/hardware/lact-policy), [`modules/gaming/default.nix`](../modules/gaming/default.nix) | `hardware.lactPolicy, programs.gamemode.gpuProfile` | `gpu-policy`, `gamemode-gpu-profile`, `desktop-evaluation` |
| `retained-state` | [`hosts/desktop/persistence.nix`](../hosts/desktop/persistence.nix) | [`home/p2949/persistence/default.nix`](../home/p2949/persistence/default.nix), [`home/p2949/persistence/ephemeral-directories.nix`](../home/p2949/persistence/ephemeral-directories.nix) | `workstation.ephemeralApplicationState` | `desktop-evaluation`, `granular-impermanence` |
| `root-reset` | [`hosts/desktop/ephemeral-root.nix`](../hosts/desktop/ephemeral-root.nix) | [`modules/storage/ephemeral-btrfs-root/default.nix`](../modules/storage/ephemeral-btrfs-root/default.nix), [`hosts/desktop/disko.nix`](../hosts/desktop/disko.nix) | `boot.ephemeralBtrfsRoot` | `ephemeral-root-config`, `ephemeral-root-shell`, `reset-control` |
| `compositor` | [`home/p2949/desktop/hyprland.nix`](../home/p2949/desktop/hyprland.nix) | [`home/p2949/desktop`](../home/p2949/desktop), [`modules/desktop`](../modules/desktop) | `wayland.windowManager.hyprland` | `desktop-evaluation`, `workstation-smoke` |
| `stutter` | [`hosts/desktop/stutter/default.nix`](../hosts/desktop/stutter/default.nix) | [`modules/workstation/stutter/default.nix`](../modules/workstation/stutter/default.nix), [`hosts/desktop/stutter/validation.nix`](../hosts/desktop/stutter/validation.nix) | `services.stutterBounded` | `desktop-evaluation` |
| `proton` | [`packages/proton/default.nix`](../packages/proton/default.nix) | [`packages/proton`](../packages/proton), [`packages/mesa`](../packages/mesa) | `packages proton-*, proton-lab` | `proton-lab` |
| `optimization` | [`optimization/default.nix`](../optimization/default.nix) | [`optimization/experiments`](../optimization/experiments), [`optimization/control`](../optimization/control) | `packages optimization-*, boehmgc-*, nix-evaluation-*` | `optimization-schema`, `optimization-runtime-statistics`, `boehmgc-compiler-preparation` |
| `validation` | [`scripts/validate`](../scripts/validate) | [`scripts/validation`](../scripts/validation), [`scripts/validation/catalogue.json`](../scripts/validation/catalogue.json) | `scripts/validate fast|affected|full|all` | `local-validation-policy`, `validation-selection`, `validation-catalogue-integrity` |
| `recovery` | [`images/recovery.nix`](../images/recovery.nix) | [`images/recovery.nix`](../images/recovery.nix), [`tests/storage/ephemeral-root/reconstruction.nix`](../tests/storage/ephemeral-root/reconstruction.nix) | `packages recovery-iso` | `recovery-iso`, `blank-disk-reconstruction` |

Generated option documentation is built on demand with `nix build .#module-docs` and never committed.
Quality thresholds (about 500-800 lines per file, 80-100 per function, complexity above 15) are
advisory and reported by `./scripts/repo report-quality`; they are not hard caps.

## Documents by topic

- Persistence: [contract](persistence-contract.md), [architecture](impermanence.md), [state audit](ephemeral-state-audit.md).
- Recovery: [backup and restore](backup-restore.md), [secrets bootstrap](bootstrap-secrets.md), [reconstruction](reconstruction.md).
- Experiments: [framework](optimization.md), [stock control](stock-control.md), [stock policy](stock-policy.md), [optimization index](../optimization/README.md).
- [Qualification baseline](baselines/pre-optimization/baseline-final.md) and [history index](history/README.md).
- [Development tooling](development-validation.md); [GPU](gpu-management.md); [Proton](proton.md).
