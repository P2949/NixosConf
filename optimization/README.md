# Optimization

Isolated experiments, the frozen benchmark control and the evidence machinery. Nothing here is
injected into the productive desktop (rule ARCH004 in [architecture](../docs/architecture.md#arch004)).

| Path | Role |
| --- | --- |
| `default.nix` | Assembles the disjoint package and check sets exported by the flake |
| `experiments/` | Experiment families (zstd, Boehm GC variants) |
| `control/` | Frozen stock control and its qualification pins |
| `corpora/` | Pinned workload corpora |
| `experiment/`, `stages/`, `provenance/` | Shared model, stage and provenance code |
| `runners/` | Measurement runners and their verifiers |
| `results/` | Immutable recorded evidence; never edited or reformatted |

Procedure and policy live in [optimization framework](../docs/optimization.md),
[stock control](../docs/stock-control.md) and [stock policy](../docs/stock-policy.md).
The frozen control is checked against its own tag; it is never revised to match the productive source.
