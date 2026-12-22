# Desktop persistence contract

On a normal boot, NixOS replaces `@root` and reconstructs declarative system
and user configuration. Ordinary home, var and srv state are root-local and
**ephemeral by default**. State survives only through an explicit persistence
declaration or a deliberately persistent filesystem.

`persistent-root` disables root replacement for recovery. Root-local home/var
and application-cache overlays then remain across recovery boots; the next
normal boot discards that undeclared state. Explicitly persisted state works
in both modes. Recovery retains the current root; it is not restoration of
previously discarded data.

| State | Policy | Reason |
| --- | --- | --- |
| `/` (`@root`) | Reset on normal boot; retained in recovery | Reconstructed by activation |
| `/home` | Root-local, ephemeral by default | Only explicit user state persists |
| `/var` | Root-local, ephemeral by default | Only explicit service state/nested mounts persist |
| `/nix` (`@nix`) | Persistent | Store, profiles and generations |
| `/persist` (`@persist`) | Persistent | Explicit backing, secrets and justified recovery evidence |
| `/var/lib/nixos-optimization` (`@optimization`) | Separate persistent mount | Existing artifacts; experiments inactive |
| `/.snapshots` (`@snapshots`) | Persistent snapshot store | Deliberate retention; not an independent backup |
| `/boot` | Persistent ESP | Verified normal/recovery boot artifacts |
| `/etc/nixos` | Persisted containing directory | Repository and running ledger |
| `/etc/NetworkManager/system-connections` | Persisted containing directory | Connection profiles and secrets |
| `/etc/machine-id` | Persisted in both modes | Stable machine/service identity |
| `/var/lib/nixos` | Persisted directory | UID/GID/subuid allocation |
| `/var/lib/systemd/random-seed` | Persisted file | Protected entropy state |
| `/var/lib/NetworkManager` | Persisted directory with boot-only runtime cleanup | Stable key/internal configuration; leases, timestamps and seen-bssids discarded normally |
| `/var/lib/bluetooth` | Persisted directory, declared mode 0700 | Pairing identity/trust |
| `/var/lib/btrfs` | Persisted directory | Scrub history/progress |
| Logs/coredumps, `/var/cache`, `/var/tmp`, undeclared service state | Ephemeral | Coredumps and ordinary logs reset with the root |
| `/var/log/journal` | Persistent | Bounded (1G / 10G free) so kernel GPU-health evidence survives a reboot |
| `/persist/secrets/p2949-password-hash` | Private persistent source | Declarative account authentication; no secrets in Git |
| SSH host keys | Declare persistence before enabling sshd | Stable server identity; sshd currently undeclared |
| `/etc` outside declarations, `/root`, ordinary `/srv` outside declared persistent mounts, `/tmp`, ordinary `/usr` mutable state | Ephemeral/reconstructed | Required new state needs an explicit audit/declaration |
| `/run`, `/dev`, `/proc`, `/sys` | Runtime/virtual | Recreated each boot |

Home state persists only through
[`home/p2949/persistence/default.nix`](../home/p2949/persistence/default.nix); system state through
[`hosts/desktop/persistence.nix`](../hosts/desktop/persistence.nix).
The [state audit](ephemeral-state-audit.md) lists path categories, reasons and
mixed-container exceptions. Never persist `.config`, `.local` or `.cache` as
whole containers, or assume that an application directory contains only caches.
Credentials, profile databases and atomic-save companions remain together in
writable containing directories.

Known disposable directory children of retained profiles bind to reset-root
storage through [`ephemeral-directories.nix`](../home/p2949/persistence/ephemeral-directories.nix).
This preserves atomic settings/database replacement in the parent. Known
disposable files use native boot-only tmpfiles rules through
[`ephemeral-files.nix`](../home/p2949/persistence/ephemeral-files.nix); those rules
are absent in recovery and do not run during live reactivation.

The module exposes `workstation.ephemeralApplicationState.directories` and
`.files`. The granular Impermanence VM derives directory and file probes from
these same metadata lists, including matching filenames for disposable-file
globs. Each declared child is checked across normal reset and persistent-root
recovery boots; adding policy entries automatically expands this coverage.

Claude Code's meaningful user and session state (`.claude`, `.claude.json`)
is explicitly retained; its audited runtime children reset through the generic
application-state mechanism. `cleanupPeriodDays = 14` was Claude's mutable user
setting at acceptance; NixOS does not own or enforce it.
Zen Twilight keeps browser state in `.config/zen/profile`; its disposable
children and boot-only lock cleanup are listed in the state audit. The private
Firefox recovery backup under `Documents/.browser-migration-private` includes
the original profile and registry; generation rollback alone cannot restore
mutable browser data. The former Firefox backing directory is retained for
reconciliation.

MO2-LINT keeps `.config/mo2-lint`, `.local/share/mo2-lint` and the single file
`.local/bin/wine2linux`; `.cache/mo2-lint` resets. These are imperatively
installed: Nix retains them and declares the `nxm` association, but cannot
recreate a missing installation.

Fuzzel launch counts use persisted `.local/state/fuzzel/history`. Unity layouts,
search filters and overlays use persisted `.config/unity3d/Preferences`.
The user deliberately retains Steam shaders, Unreal DDC/Zen and current Unity
project Libraries; other audited project logs/temp/cache state resets. New
applications, profiles and projects require a fresh audit for their actual paths.
Android Studio owns its writable SDK at `Android/Sdk`; the feature pins Android
user/AVD paths to `.android`, retaining ADB/debug signing identity and AVDs with
the existing disposable runtime exceptions. Versioned
settings/plugins under `.config/Google` and `.local/share/Google` and the initial
mixed `.gradle` directory persist privately; `.cache/Google` remains ephemeral.
Projects belong under `Development/Android`. See the
[Android workflow and acceptance procedure](development/android.md#android-studio).
Empty future credential/Plastic directories are
intentional reservations, not evidence of tested remote workflows.

Tmpfiles creates ordinary directories for `/var/lib/machines`,
`/var/lib/portables` and `/var/tmp`. Unknown nested Btrfs subvolumes correctly
stop the unchanged root-reset descendant guard. No blanket recursive deletion
or weakened guard is part of this contract.

## Acceptance and storage hygiene

The corrected generation 46 normal → recovery → recovery → normal chain and
post-pruning normal pass all 100 physical requirements; user application and
Unity preference checks are accepted. `/persist` has no undeclared home residue
or hidden cache data after scoped raw-view pruning. Empty cache mountpoint
scaffolds and explicitly justified evidence/backup subtrees remain.
Legacy `@home`/`@var` and their dedicated migration snapshots are retired.
Supported rollback is generation 46 normal/persistent-root; older generations
requiring legacy mounts are obsolete. Unrelated forensic/readiness backups
remain under their separate retention purposes.

The [granular plan](https://github.com/P2949/NixosConf/blob/nixos-26.05-pre-optimization-baseline/NixOS_Granular_Ephemeral_State_Implementation_Plan.md)
retains chronology and private-receipt names. Automated validation permanently
covers root/home/var reset and persistence, identity, optimization, repeated
recovery and return-normal. `nix flake check` runs the combined regression;
`nix build .#granular-impermanence --no-link` runs that same test. Blank-disk reconstruction rejects `@home`/`@var` creation. Current validation is local-only
(`./scripts/validate full` on the exact merge commit); CI records under `docs/baselines/` are historical
baseline evidence, not a current gate. Either kind of validation is distinct from accepted physical migration.

No private directory contents or secret values belong in this contract.
Recovery follows the user-selected minimal policy: GitHub/reinstall, separately
tested secrets recovery and local-only exceptions. See [backup and recovery](backup-restore.md).
Persistence across reboot is distinct from disaster recovery.
