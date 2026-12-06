# Local validation

Validation execution is local-only on the NixOS development workstation.
GitHub is source hosting, not validation infrastructure. Hosted CI, GitHub
Actions (including self-hosted runners), and equivalent remote validation
services are prohibited. PRs may support human review or history but never
control validation, merge eligibility, or release qualification.

Install the tracked hooks in each checkout (setup refuses to run unless both exist and are
executable):

```bash
./scripts/setup-local-validation
```

`scripts/local-ci.py` is the same contract under the plan's vocabulary and owns no checks:
`fast`, `changed [--base REV]` (= `affected`), `full`, `policy` (hosted-CI rejection) and `setup`.
The selector itself accepts only `affected` and `full`; `main` is enforced at push time by requiring
a `full` receipt, not by a third selection mode.

The canonical interface is `scripts/validate`. Its trust chain is:

```text
scripts/validate
→ exact local Git revision
→ apps.x86_64-linux.validation
→ immutable Nix-store validator and Python from that locked flake
→ exact Git source for validation stages
→ strict exact-commit receipt
```

Bootstrap uses `nix run --builders ""` and never executes validator code from
the mutable checkout. The app embeds its source revision and verifies it against
HEAD for validation, or the requested commit for receipt admission. Thus
`require-receipt MODE COMMIT` uses COMMIT's own validator, even when COMMIT is
not HEAD. The small wrapper rejects repository paths needing URI encoding.

Supported modes:

- `fast` runs ordinary flake checks, including formatting, lint and policy tests.
  It allows a dirty tree and does not qualify a commit.
- `affected [--base REF] [--head REF]` runs fast checks, sequential path-selected
  integration builds and the desktop build when selected. The default base is
  the merge base with local `main`; head must be the checked-out commit.
- `full` runs fast checks, all storage, optimization and workstation
  integration targets, and the desktop build.
- `all` runs full plus the six automated developer/system-model tests; interactive
  and debugging artifacts remain explicit developer tools. The stock-contamination
  negative build must fail with the forbidden-dependency diagnostic naming its
  fixture; an unrelated failure or unexpected build success fails qualification.

Affected, full and all require clean committed source, including no untracked
files. Exact modes pass a local Git flake reference pinned to the commit SHA to
every Nix stage; transient checkout edits cannot change the qualified source.
Schema version 2 receipts record that reference and strictly validate field types
and time-zone-aware timestamps. Schema v2 rejects unknown or missing fields,
duplicate JSON keys at every object level, and unexpected stage fields. Receipts
are specific to this checkout location;
older receipt schemas require requalification. Bootstrap and validation stages
disable remote Nix builders; binary substitutes are allowed. The app pins Python
and validator source while retaining the host Nix, Git and NixOS-version tools.
Nix jobs use two cores, with two fast jobs or one integration/build job.
Tests and their derivations remain authoritative in `tests/default.nix` and
`flake.nix`. The [catalogue](../scripts/validation/catalogue.json) classifies every flake check and
package (kind, tier, domain, purpose); selection in `scripts/validation/selection.py` derives its
storage, optimization and workstation sets and the ordered extra stages from it, and
`validation-catalogue-integrity` (VAL001) rejects drift between the catalogue and the flake outputs and, through the catalogue loader, targets no mode would run: unknown or missing integration domains, wrong kind/tier pairs, extra stages without consecutive orders, unsupported expectation classes. Executed targets (integration and extra) must have an id equal to the output the runner builds (`#<id>`; non-executable aliases such as `proton-lab-package` may differ), and `stock-contamination-negative` is the only expected failure and must be the last extra stage, as the runner and receipt verifier assume.
Explicit tools such as the interactive recovery VM and the control-identity gate are catalogued with
tier `explicit` and never run by the ordinary modes.
The control-identity gate passes only on the frozen source (lock hash, nixpkgs revision and exact
system closures from `optimization/control/stock.nix`); productive branches whose lock has moved
fail it by design; its catalogue `expected` value is `fails-on-productive-source`
(the loader accepts only `pass`, `expected-failure` and that value). What stays checkable everywhere is the record itself: `scripts/repo doctor`
(`control:frozen-tag`) verifies `stock.nix` against its protected tag (tag object, tree, revision and
lock hash) and the record is never edited to follow productive sources.

Console output is concise: one start and one result line per stage with its duration, and on failure
at most 80 tail lines (2 KiB per line) plus the log location; `--verbose` streams everything. The
complete output of every stage, including `fast`, is kept in a private log. The same commit and mode
are serialized by a lock and a concurrent run fails closed. Interruption or SIGTERM stops only the
stage process group the runner started and leaves no receipt.

Successful qualification writes machine-readable PASS receipts under
`git rev-parse --git-path local-validation`, alongside stage logs. Receipts bind
repository identity, exact commit and tree, lock hash, mode, selection, stages,
tool/system provenance and timestamps. Failed or interrupted runs cannot qualify
source. These local artifacts are never committed or added to system persistence.

Admission has three layers:

- `pre-commit` runs the hosted-CI policy and the Nix formatting check (`nix fmt -- --ci`) only;
  it never runs `fast`.
- Pushing a feature branch requires an exact `affected` PASS for the pushed commit **whose base is
  the merge base of that commit and local `main`**. The hook passes that base to
  `require-receipt`, so a receipt generated with a different base (for example `affected --base
  HEAD`, which selects nothing) is rejected. The hook uses local `main` and never the remote SHA,
  `origin/main` or the network, and fails closed if local `main` or the merge base is unresolvable.
- Pushing `main` requires an exact `full` PASS and does not accept `affected`.

Inspect admission without a push:

```bash
./scripts/validate require-receipt full HEAD
./scripts/validate require-receipt affected HEAD --base "$(git merge-base HEAD main)"
```

`--base` applies only to `affected`; `full` and `all` reject it. `affected --base` also remains
available for reproduction and debugging.

Develop on a feature branch, commit, then run `./scripts/validate affected`.
Merge locally into `main`, run `./scripts/validate full` against the exact merge
commit, then push `main`. Earlier feature receipts do not qualify a merge commit.
Use `all` for exhaustive qualification when needed. No GitHub API, Actions
runner, status check, PR or other remote validation service participates in
qualification. If locked dependencies/substitutes are already present,
qualification can run with GitHub unavailable. A cold Nix store may require
network access to acquire locked inputs or substitutes; dependency acquisition
is not remote validation. No human validation step decides PASS. Building never
activates the workstation.

## Trust boundary

Hooks, the candidate-owned validator and the writable receipt directory are consistency controls
for a sole owner, not independent adversarial boundaries. Anyone who can edit the checkout and Git
metadata can edit the validator or forge a receipt. Local-only exact-source admission is retained;
branch protection and the immutable tag rules are neither changed nor investigated here.

Within that boundary the tooling still defends against accidents. The validator, `proton-lab` and
`scripts/repo` start Python with `-P`, so a same-named module in the current directory cannot shadow
the pinned implementation (`entry-point-isolation` builds the real wrappers beside shadow modules).
Receipt admission reads under a shared lock and is refused while a qualification of the same commit
and mode holds the exclusive one; the qualifier verifies its own fresh receipt without it.

An *external local trusted publisher* is a design option, not a requirement and not provisioned: a
separate restricted account or VM that fetches the exact candidate commit, validates it with a
validator whose policy and credentials the candidate cannot edit, and publishes the receipt itself.
It would remain local-only, with no hosted or remote validation service. Adopt it only if the threat
model changes; until then document, do not simulate, its guarantees.

Objective violations (architecture rules, catalogue integrity, formatting, links) are hard gates.
Subjective measures from `scripts/repo report-quality` are advisory only.
