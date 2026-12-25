# Stutter integration

[Stutter](https://github.com/P2949/stutter) is a separate product. This repository only pins it,
renders its own systemd templates around an immutable binary and records the host policy around
it. Stutter source changes, campaigns and physical validation belong to Stutter, not here.

## Layout

| Concern | Path |
| --- | --- |
| Host instance: enablement, binary hash | [`hosts/desktop/stutter/default.nix`](../hosts/desktop/stutter/default.nix) |
| Reusable service: options, assertions, wiring | [`modules/workstation/stutter/default.nix`](../modules/workstation/stutter/default.nix) |
| Pure unit/TOML rendering and path-safety helpers | [`modules/workstation/stutter/render.nix`](../modules/workstation/stutter/render.nix) |
| Research dispatcher (branch only) | [`packages/proton/dispatcher.nix`](../packages/proton/dispatcher.nix) |
| Validation runner units and marker | [`hosts/desktop/stutter/validation.nix`](../hosts/desktop/stutter/validation.nix) |
| Evidence-phase tools, kernels | [`hosts/desktop/stutter/tools.nix`](../hosts/desktop/stutter/tools.nix), [`kernels.nix`](../hosts/desktop/stutter/kernels.nix) |
| Persisted state | [`hosts/desktop/persistence.nix`](../hosts/desktop/persistence.nix) |
| Assertions | [`tests/workstation/evaluation/stutter.nix`](../tests/workstation/evaluation/stutter.nix), [`stutter/service-config.nix`](../tests/workstation/stutter/service-config.nix) (`stutter-service-config`), [`stutter/research.nix`](../tests/workstation/stutter/research.nix) (`stutter-research-config`) |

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

### 26.11 local rebuilds

A Stutter binary built on 26.05 has a glibc-2.42 store path as its ELF interpreter. That path is not part of a 26.11
system, so the binary cannot be relied on to run there, and each pinned
source revision is rebuilt in Stutter's dev shell with `nixpkgs` overridden to this repository's
26.11 lock. These are local builds that upstream has not attested.

| Line | Source | 26.05 binary | 26.11 binary |
| --- | --- | --- | --- |
| `main` (bounded service) | `9cfca635` | `6922c7c6…` | `178b1507…` |
| Cyberpunk research (`wayland-probe`) | `511aade7` | `271fbe2a…` | `fda3f84d…` |

The research rebuild used the same rustc and bpf-linker versions, but its BPF object digest is `ac932eaa…`, not the
26.05 build's `6522fda0…`. The two differ only through build-path strings kept in the object's BTF (the source
directory and the Rust toolchain store path): disassembly is identical and, with debug information stripped, only
`.BTF` and `.BTF.ext` differ. Whether earlier campaign results carry over to the new binary remains the Stutter
owner's decision. The research rebuild passed the 26.11 physical acceptance cycles with its bounded services active
(the Wayland probe was not exercised); the `main` rebuild has not been
run physically.

Never normalise the templates across Stutter pins: the worker and controller templates can differ
between revisions and the unit bytes are intentionally the pinned upstream text.

### Before authorizing a campaign on 26.11

The validation runner authorizes one boot entry per distinct kernel image, newest first. Content-hashed systemd-boot
entry IDs satisfy its ID rule, but while 26.05 generations stay on the ESP some candidates are 26.05 entries (on
2026-12-25: 4 of 7 kernel versions on the ESP). A campaign on one of those boots a 26.05 system, on which the 26.11
Stutter binary has not been tested. Check the candidate list against the installed entries first. Stutter's own dev
shell cannot load the 26.11 Vulkan driver (`GLIBC_2.44`).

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

## Research control (this branch)

`main` carries the bounded service only; this branch adds `services.stutterBounded.research`.
The desktop enables it with `liveLaunch`; a campaign still needs its own consented intent, lease and
safe window, and nothing here activates one.

- Options: `enable`, `steamappsDir`, `protonManifest` (immutable proton-lab manifest in the store),
  `studyDir` (under `~/Development/`), `liveLaunch` (requires `enable`) and `childFunnel` (requires
  `liveLaunch`, default off).
- Assertions confine every path with `absoluteSafe`, forbid the study and Steam directories from
  overlapping, and require exactly one `ProtectHome=read-only` marker in the pinned controller
  template. Only the controller unit gains `ReadWritePaths` for the study directory; the worker
  never does.
- Campaign metadata lives in `/var/lib/stutter/autotune-<user>/research-campaign` (mode 0700, under
  the already persisted controller directory); the socket directory is recreated under `/run`.
- With `liveLaunch`, the immutable dispatcher is exposed as `/etc/stutter/research-dispatcher`. It is
  not added to `programs.steam.extraCompatPackages`; placing it in Steam's tool directory is a
  separate verified, reversible operational step.
- Pin and binary: the `stutter` input pins `511aade7bd6376330b93b8d1fb9bc14ef0081238`; the binary is
  the release build of that commit (`cargo build --release -p stutter --features wayland-probe`)
  and its SHA-256 is in `hosts/desktop/stutter/default.nix`.

Upstream contract references (not tasks to run here): `stutter/src/autotune/research` dispatch
planning and `docs/RESEARCH_CHILD_FUNNEL.md`.
