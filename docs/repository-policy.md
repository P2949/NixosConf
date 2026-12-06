# Repository change policy

Every file on `main` must remain useful after the feature that created it is
finished. Implementation chronology belongs in Git, tags and PRs. General
repository organization is finished after the post-Prism maintainability work;
normal development follows the rules below.

## Ownership and scope

The architecture, ownership and dependency rules are defined in [architecture](architecture.md)
and enforced by executable checks. A new top-level directory requires a new responsibility and an
entry in the rules.

Do not introduce flake-parts, flake-utils, a host/user framework, automatic discovery, individual
application persistence modules or tiny option-only modules without a concrete new need. Reorganisation
is a bounded, reviewed change like any other: it keeps behaviour, updates path selectors, tests and
documentation in the same commits, and is not an open-ended activity.

One conceptual feature belongs to one branch. Separate runtime changes from cleanup claimed to
preserve behavior or closures. Compare desktop outputs before and after such cleanup and classify
each difference (exact, packaging or path only with built-content proof, intentional developer-only,
or drift to fix). Tests protect real invariants and regressions. VM/physical acceptance is required
only when it resolves uncertainty that automated checks cannot cover.

## Permanent rules

- Ownership is explicit: every output is registered in the validation catalogue and every module
  option is typed and described.
- Rule exceptions are exact (path and target), carry a reason and fail when stale; folder-wide
  exemptions are not allowed.
- New persisted state is classified in the state audit and covered by a test.
- A fact has one owner; other documents link to it.
- Objective violations are hard-gated by checks; size and complexity measures are advisory.
- Changes to admission, receipts or the frozen control need an independent negative test.
- No scheduled daemon and no remote workflow: the same local commands apply to every future task.

## Workstation privilege and recovery

Unrestricted passwordless sudo (`ALL NOPASSWD`) and Nix trusted-user capability
are intentional workstation policy. Agents running as the workstation user
therefore potentially have root capability. Generic hardening must not narrow
these privileges.

Integrity and availability recovery relies on declarative configuration, Git,
system generations, ephemeral-root reset, activation checks and the documented
recovery procedures. Rollback cannot undo confidentiality loss. Operational
behavioral restrictions, including those in `AGENTS.md`, still apply unless a
task explicitly authorizes the action.

## Documentation and artifacts

Plans stay outside the committed source tree. Before merge, move permanent operating
policy into normal documentation and remove implementation journals, temporary
scripts and evidence. Retain tooling only when it has recurring operational value.
Git, tags and PRs preserve history; `docs/history` is an index, not an archive dump.
Do not commit generated files that Nix can produce. Raw evidence stays outside
Git except canonical baseline evidence; remove credentials and machine-private
identifiers before publishing any receipt.

One authoritative location owns each current fact:

| Fact | Owner |
| --- | --- |
| Qualification identities/evidence | `docs/baselines/pre-optimization/baseline-final.md` |
| Benchmark control identities/policy | `docs/stock-policy.md` |
| Optimization closure exclusions | `docs/stock-control.md` |
| Productive desktop state and pending gates | `docs/status.md` |
| Application acceptance and untested limits | `docs/applications.md` |
| Experiment procedure | `docs/optimization.md` |

README provides navigation. Other documents link to the fact owner rather than
copying exact hashes or detailed policy. The productive desktop, qualification
baseline and benchmark control are distinct identities.

## Feature completion gate

Before merge:

- Decide ownership and implement the bounded feature.
- Run necessary checks; classify application persistence where applicable.
- Record VM or physical acceptance when needed; never label an unexercised
  workflow as tested.
- Update permanent documentation and current status.
- Remove temporary plans, scripts and raw evidence from the live tree.
- Run `./scripts/validate affected` on the clean feature commit; inspect changed closures.

Then merge locally, run `./scripts/validate full` on the exact merge commit,
push and delete the feature branch. Local Git metadata holds exact-source PASS
receipts; see [local validation](local-validation.md).

Hosted CI, GitHub Actions, self-hosted Actions runners and equivalent remote
validation services are not part of this repository architecture and must not
be introduced. PRs may exist for human review/history; validation, merge
eligibility and release qualification must never depend on them.

## Adopt capabilities when needed

Experimental ideas stay in GitHub Issues until adopted. Generated custom-module
docs and the real-config bootloader VM are explicit developer tools; generated
docs are not committed and the desktop VM is not a routine local validation build.

Add an nspawn test tier when service orchestration needs it without boot/storage
modeling. Consider Facter only after a useful hardware comparison. Repart/dm-verity
belong to separate exploratory images; immutable `/etc`, Userborn and perlless
belong to VM experiments. Add kexec diagnostic systems or cross-architecture
emulation only for an actual use case. Additional recovery or Impermanence
machinery requires a concrete failure it solves. Existing capability alone does
not justify a permanent repository feature.
