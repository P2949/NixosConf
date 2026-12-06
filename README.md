# NixosConf

Declarative NixOS configuration for one desktop workstation. The productive desktop advances
independently of the immutable qualification baseline and frozen benchmark control.

## Where to start

- [Architecture](docs/architecture.md): ownership, dependency rules, semantic map.
- [Current system](docs/status.md) and [Stutter integration](docs/stutter.md).
  Application acceptance notes: [applications](docs/applications.md).
- [Local validation](docs/local-validation.md), [repository policy](docs/repository-policy.md), [contributing](CONTRIBUTING.md).
- Persistence: [contract](docs/persistence-contract.md), [architecture](docs/impermanence.md), [state audit](docs/ephemeral-state-audit.md).
- Recovery: [backup and restore](docs/backup-restore.md), [secrets bootstrap](docs/bootstrap-secrets.md), [reconstruction](docs/reconstruction.md).
- Experiments: [framework](docs/optimization.md), [stock control](docs/stock-control.md), [stock policy](docs/stock-policy.md), [optimization index](optimization/README.md).
- [Qualification baseline](docs/baselines/pre-optimization/baseline-final.md) and [history index](docs/history/README.md).
- [Development tooling](docs/development-validation.md); [GPU](docs/gpu-management.md); [Proton](docs/proton.md).

## Commands

```bash
./scripts/repo map                 # where things live
./scripts/repo affected --base REF # which checks a change selects
./scripts/validate fast            # all flake checks
./scripts/validate affected        # + path-selected integration builds, exact source
./scripts/validate full            # + all integration builds and the desktop
./scripts/validate all             # + developer and system-model tests
nix develop .#default
nix build .#module-docs            # generated option reference, never committed
```

Building does not activate the configuration; review [activation safety](docs/activation-safety.md)
and [closure review](docs/closure-review.md) before deployment.

## Persistence and recovery

Normal boots reset the disposable Btrfs root; the `persistent-root` specialisation disables the reset.
Home and system state persist only through explicit allow-lists, with the rationale and cache exceptions
in the [state audit](docs/ephemeral-state-audit.md) and physical evidence in the
[root validation record](docs/baselines/pre-optimization/evidence/physical-root-validation.md).

## Baseline and experiments

The [baseline collector](docs/baseline-capture.md) records evidence without activating the system or
starting stress tests. Optimization measurements use isolated experiment branches rooted in the frozen,
tagged benchmark source and retain source, toolchain, profile, derivation and workload identity. BOLT
outputs are new immutable derivations; existing store outputs are never modified. Readiness and status
live in [current status](docs/status.md).
