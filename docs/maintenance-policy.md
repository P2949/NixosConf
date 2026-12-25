# Workstation maintenance policy

The workstation declares one weekly Nix collector, Saturday at 04:00
local time, with `--delete-older-than 30d`. This removes old profile generations
before collecting unreachable outputs. It is not combined with count-based
pruning. The boot menu exposes at most 20 generations independently of the
30-day profile horizon. Missed GC runs do not catch up at boot.

Monthly scrub runs on day 1 at 02:00 with one-minute timer accuracy. GC is
ordered after scrub when both jobs are queued, and each skips if the peer is
active. GC also requires a finished clean scrub report. Missing status, unknown
health and reported corruption skip GC. A skipped scrub must be rerun during
an idle window; it is not evidence that scrubbing completed. Manual maintenance
must follow the same no-overlap rule. Systemd's ExecCondition exit 1 skips a
unit without marking it failed, as specified by the [v260 service contract](https://raw.githubusercontent.com/systemd/systemd/v260/man/systemd.service.xml).

Before performance work, stop the maintenance timers and ensure no job remains:

```bash
sudo systemctl stop nix-gc.timer btrfs-scrub@-.timer fstrim.timer
systemctl list-jobs
systemctl list-timers --all
```

Restart them after the controlled measurement window. Do not interrupt an
active scrub or collection merely to start a benchmark.

## Recovery artifacts and GC-root review

Git tags do not keep Nix store paths alive. Dedicated roots under
`/nix/var/nix/gcroots/stock-baseline` retain the accepted normal,
persistent-root and recovery ISO artifacts. Superseded preparation roots
have been retired; exact targets and restoration receipts remain private in
`/persist/post-baseline-cleanup-20261010`.

Preview unreachable outputs before manual collection and verify that supported
recovery artifacts remain rooted. Forensic Btrfs roots and the minimal recovery
exception archive are separate from GC-root cleanup and remain retained.

## Runtime diagnostics

The journal is persistent and bounded (`Storage=persistent`, `SystemMaxUse=1G`, `SystemKeepFree=10G`,
`SystemMaxFileSize=128M`, `SyncIntervalSec=15s`, set in [the persistence module](../hosts/desktop/persistence.nix)),
so kernel GPU-health evidence survives a reboot and earlier boots stay listed. A hard lockup can still lose the
final messages. The existing `MaxRetentionSec=90day` remains an upper time bound, subject to the size limits.

The change from the earlier volatile journal makes this line's system output differ from the immutable baseline.
It is an intentional working-stock change, not a replacement qualification baseline.

External coredumps are root-local and therefore disposable across normal root
resets. Within a boot, core processing retains a 32 GiB limit, external files
have an 8 GiB limit, with a 4 GiB total-use target and 4 GiB keep-free. Upstream two-week tmpfiles retention is retained. The total-use
target is not an instantaneous quota: a single new large dump can exceed it.
Larger processes can still provide journal metadata/backtraces subject to the
processing limit, while oversized external files are omitted. Reproduce under
a controlled debugger when a full larger core is necessary. Core contents are
private process memory and must not be committed to Git.

The baseline maintenance configuration is preserved by the immutable tag. One-time store
optimisation and content verification remain separate idle-period tasks.

Pressure-triggered `min-free` / `max-free` GC is deferred until large-build
space requirements justify a measured policy.
Arbitrary thresholds would introduce collection outside the guarded window.
Revisit with measured space requirements before large optimization builds.
