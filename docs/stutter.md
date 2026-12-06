# Stutter integration

[Stutter](https://github.com/P2949/stutter) is a separate product. This repository only pins it,
renders its own systemd templates around an immutable binary and records the host policy around
it. Stutter source changes, campaigns and physical validation belong to Stutter, not here.

## Layout

| Concern | Path |
| --- | --- |
| Host instance: enablement, binary hash | [`hosts/desktop/stutter/default.nix`](../hosts/desktop/stutter/default.nix) |
| Reusable service: options, unit rendering | [`modules/workstation/stutter/default.nix`](../modules/workstation/stutter/default.nix) |
| Validation runner units and marker | [`hosts/desktop/stutter/validation.nix`](../hosts/desktop/stutter/validation.nix) |
| Evidence-phase tools, kernels | [`hosts/desktop/stutter/tools.nix`](../hosts/desktop/stutter/tools.nix), [`kernels.nix`](../hosts/desktop/stutter/kernels.nix) |
| Persisted state | [`hosts/desktop/persistence.nix`](../hosts/desktop/persistence.nix) |
| Assertions | [`tests/workstation/evaluation/stutter.nix`](../tests/workstation/evaluation/stutter.nix) |

## Bounded service

`services.stutterBounded` (options `enable`, `binarySha256`, `user`) renders the upstream
`stutter-privileged-worker@.service` and `stutter-autotune-bounded@.service` templates from the
`stutter` flake input, substituting `@BINARY@`, `@SYSTEMCTL@` and `@CONFIG_DIR@`. The input pins the
source revision of the templates only; the binary is pinned separately.

- The binary is `pkgs.requireFile` with the SHA-256 of the file. It is added to the store with
  `nix-store --add-fixed sha256`, so a writable checkout can never become root code.
- The worker starts with `multi-user.target`; it starts the controller after itself. The controller
  runs as the monitored desktop user.
- `/etc/stutter/autotune-bounded-<user>.toml` sets `worker_only_mutation = true`.
- Only the host sets the hash; the module's default is empty and an assertion requires 64 hex digits.

Never normalise the templates across Stutter pins: the worker and controller templates can differ
between revisions and the unit bytes are intentionally the pinned upstream text.

## Persistent validation runner

The runner is deliberately separate from repository validation and is never executed by it. Its
contract is `persistent-runner-v1`: the root-owned marker
`/etc/stutter-validation/persistent-runner-v1.json` (`contract_version = 1`, state root, services,
repository) tells Stutter's installer to use the persistent units instead of transient ones; a
mismatch falls back to transient units. Preserved invariants: the state root
`/var/lib/stutter-validation` (mode 0700, persisted), the runner and authorization paths below it,
`ConditionPathExists` on the authorization file, `restartIfChanged = false`, the minimal capability
set, `KillMode = process` for the resume unit and its dependency on the runner.

Pinned upstream references (contract only, not tasks to run here): `packaging/systemd/` templates,
`stutter-validation-runner/src/install.rs` and `docs/VALIDATION_CAMPAIGN.md`.

## Persistence

`/var/lib/stutter/autotune-<user>` and `/var/lib/stutter/worker-<user>` (mode 0700) hold the
controller ledger and worker rollback snapshots; they are separate from the runner state.
Persistence changes need an entry in the [state audit](ephemeral-state-audit.md).

## Branch variants

`main` carries the bounded service only. The research branches add research options, the Proton
dispatcher and the `stutter-research-config` check on top of this interface, with their own Stutter
pin and binary hash; see the branch's own copy of this document for those.
