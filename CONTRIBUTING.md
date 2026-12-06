# Contributing

Single-owner workstation repository; changes are local-first. Read [architecture](docs/architecture.md)
for ownership and [repository policy](docs/repository-policy.md) for workflow.

1. Find the owner: `./scripts/repo map` (or the [semantic map](docs/architecture.md#semantic-map)).
2. Make a bounded change on a feature branch; keep refactors separate from behaviour changes.
3. Run the focused check for the domain, then `./scripts/validate fast`.
4. Commit cleanly, then `./scripts/validate affected`; merge locally and run `./scripts/validate full`
   on the exact merge commit. See [local validation](docs/local-validation.md).
5. New persisted state needs an entry in the [state audit](docs/ephemeral-state-audit.md) and a test.

Hosted CI and remote validation are prohibited. Building never activates the system.
