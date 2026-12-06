# NixosConf

Declarative NixOS configuration for one desktop workstation. The productive desktop advances
independently of the immutable qualification baseline and frozen benchmark control.

## Where to start

- [Architecture](docs/architecture.md): ownership, dependency rules, semantic map.
- [Current system](docs/status.md) and [Stutter integration](docs/stutter.md).
  Application acceptance notes: [applications](docs/applications.md).
- [Local validation](docs/local-validation.md), [repository policy](docs/repository-policy.md), [contributing](CONTRIBUTING.md).
- Everything else, by topic: [documents by topic](docs/architecture.md#documents-by-topic).

## Commands

```bash
./scripts/repo map      # where things live; `affected --base REF` selects checks
./scripts/validate fast|affected|full|all
nix build .#module-docs # generated option reference, never committed
```

Building does not activate the configuration; review [activation safety](docs/activation-safety.md)
and [closure review](docs/closure-review.md) before deployment. Current state and pending gates:
[status](docs/status.md).
