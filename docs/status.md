# Current status

The **productive desktop** advances on `main`, independently of the immutable
[qualification baseline](baselines/pre-optimization/baseline-final.md) and frozen
[benchmark control](stock-policy.md). Exact-source validation receipts live in local Git metadata under the
[local validation policy](local-validation.md). Historical acceptance records
remain in the [history index](history/README.md).

## Current release and next campaign

Three states are distinct; do not read one as another.

- **Source on `main`:** NixOS and Home Manager 26.11 are merged, with the `nixpkgs-mesa` backport retired (26.11
  ships Mesa 26.3.2) and `liquidctl-pr886` kept (26.11 ships liquidctl 1.16.0 without Commander Core fw2 support).
- **Running deployment:** the research line on NixOS 26.11 (generation 171, commit `8499ba5`: generation 170 plus
  the Btrfs scrub guard fix, booted 2026-12-25). Rollback targets: generation 170 (26.11, commit `8ae045f`) and
  generation 169 (26.05, commit `81aecdf`).
- **Physical acceptance of 26.11:** passed for generation 170 on 2026-12-24 and 2026-12-25. Generation 171 has had
  one checked boot; the cycles and GPU regression were not repeated on it. Both
  reboot/root-reset cycles passed `ephemeral-root-reset`, `commander-core`, `cpu-package-power-limit` (125 W),
  `lactd` on `1002:7550` with profile `Eff0`, auto-switch disabled, both `stutter` bounded services and Vulkan on
  host, game shell and 32-bit. The GPU regression passed: Eff0 state, unchanged under GameMode, about 13 minutes of
  load with junction 80 °C and memory 74 °C at most, no thermal throttling and no `amdgpu` fault. Both
  compatibility state versions stay at 26.05.

The accepted productive baseline is NixOS 26.11 as deployed from the research line. `main` has never been
activated, so its own Stutter rebuild is not accepted. This acceptance says nothing about Stutter campaign
readiness, which has not been assessed.

Open after acceptance: during the load test the reported GPU power (`power1_average`) exceeded the 238 W cap
(median 260 W and maximum 395 W while the GPU was at least 80% busy; one 412 W sample fell outside that filter). The
cause is not established and there is no 26.05 measurement to compare.

The Btrfs scrub guard was not attached on generation 170: 26.11 names the unit `btrfs-scrub@-`. Generation 171
attaches it. No scheduled scrub has run through the guard yet (the first is due 2027-01-01 02:00 GMT), so that scrub
and garbage collection do not overlap has not been observed. `main` does not have this fix.

New optimization measurements remain paused until a review of stable versus unstable productive dependencies, a new
frozen 26.11 control and fresh profiling establish readiness. Preserve the completed 26.05 results and control
identities as historical evidence.

## Proton compatibility and Mesa

The [Proton integration](proton.md) adds four independently selected tools and
Mesa 26.2.6 (a graphics-only backport on 26.05, retired in favour of the stable 26.11 Mesa). The combined
generation booted once; native Vulkan 64/32, GL/EGL, the four Proton tools,
Gamescope, MangoHud, Blender Vulkan rendering and isolated Unreal Vulkan
startup passed physical smoke tests. Steam discovers all four alongside Valve
Proton. Source archives and detailed evidence are retained privately.
Wine-Wayland/XWayland, DX11/DX12 pacing and synchronization comparisons are
fixture measurements, not game-performance or input-latency claims. Automatic
HDR was unavailable in the tested compositor/output state; GE's forced HDR
swapchain presented, but end-to-end HDR output remains unproved. Controller,
multi-monitor and game-dependent FSR4/MLFG results are not inferred from flags.
Stutter pins and optimization controls were unchanged by the Proton integration.

## Storage and recovery

`@root` contains ephemeral root, home and ordinary var. Explicit retained state
is backed by `@persist`; separate mounts retain `@nix`, `@snapshots` and
`@optimization`, plus ESP and swap. Legacy home/var subvolumes are retired.
See the [persistence contract](persistence-contract.md).

Recovery uses Nix/GitHub/reinstall, separately tested secrets recovery and a
small local-only exception archive. The recovery ISO remains verified.
See [backup and recovery](backup-restore.md). The additional final-runtime soak
was disregarded by human intervention and is not a measured PASS.

## Productive policy and optimization

The accepted CPU package baseline is 125 W PL1/PL2, with boot/resume application.
Commander Core retains the accepted cooling policy. Bluetooth is disabled.
Accepted physical display/audio/workload and recovery evidence remains bound
to the baseline closures.

All eight scoped 26.05 optimization experiments are **COMPLETED**; their distinct
performance verdicts and adoption status are in the
[results index](../optimization/results/README.md). Generic and CPU-targeted PGO
established improvements above the predefined 1% practical threshold. No
optimization candidate is installed in the productive desktop.

The 26.05 BOLT decision is an evidence-based **GO for a future isolated experiment**, as recorded
in the [optimization policy](optimization.md#bolt-decision). This decision adds
no BOLT implementation or broader optimization campaign. The declared
measurement scope is complete; further optimization requires new evidence and a
separate proposal. The productive system, ordinary services, timers and retained
application state were recovered after the physical campaigns. Ordinary desktop
changes remain independent of the frozen control and its admission gates.

## Applications

Browser, game-modding, Prism Launcher, Android Studio, OBS Studio, Kdenlive and Claude Code
acceptance facts, including what was not exercised, are in
[application acceptance notes](applications.md). Application state follows the
[application state audit](ephemeral-state-audit.md).

## Developer tools and VM experiments

General maintainability cleanup is complete under the
[repository policy](repository-policy.md). Generated custom-module docs and the
[interactive desktop bootloader VM](development/vm-tools.md#interactive-desktop-vm)
remain explicit developer tools. The
[interrupted-recovery debug driver](development/vm-tools.md#interactive-interrupted-recovery-debugging)
provides a deliberate Btrfs checkpoint and local VSock SSH inspection.
The [distributed-build VM proof](development/vm-tools.md#distributed-build-routing-proof)
checks remote execution, output transfer and builder feature rejection while
retaining physical-only benchmark admission.
The separate [verity appliance](development/vm-tools.md#standalone-verity-appliance)
boots a UKI with a read-only EROFS store and volatile root. Its QEMU test proves
normal readiness and explicit dm-verity failure after corrupting a private image
copy. It remains independent of desktop deployment and benchmark control.
The [immutable `/etc` VM](development/system-models.md#immutable-etc-userborn-and-perlless-vm)
proves read-only configuration replacement, Userborn account updates and
perlless service operation across a switch and switch back. It remains a
disposable experiment; no physical desktop adoption is implied.
The [AArch64 binfmt VM](development/system-models.md#aarch64-package-execution-through-binfmt)
checks a cross-built package's ELF identity and transparent execution, rejection
without its guest kernel registration, and recovery after restoring the rule.
This is functional packaging validation only.
The separate [kexec diagnostic image](development/system-models.md#future-kexec-diagnostic-sessions)
provides a future headless maintenance environment. Its QEMU test enters the
standalone image with a new kernel boot ID and working diagnostic services.
No physical transition or performance qualification is implied.
The [Facter hardware comparison](development/system-models.md#facter-hardware-comparison)
is complete. Its inferred policy did not justify replacing the curated hardware
configuration; raw reports and closure receipts remain private.
VM results do not replace physical acceptance.

## 26.11 Stutter binary

The previous pinned Stutter binary (`271fbe2a`) has the 26.05 glibc-2.42 store path as its ELF interpreter. That path
is not part of the 26.11 system, so the binary cannot be relied on to run there. This line
pins a local rebuild of Stutter `511aade7` (`cargo build --release -p stutter --features
wayland-probe`; interpreter glibc 2.44, hash `fda3f84d…`, recorded in
[the attestation](../hosts/desktop/stutter/stutter-attestation.json)). `main` pins its own rebuild of `9cfca635`
(hash `178b1507…`). Both are local, non-upstream-attested builds. The research rebuild passed the physical acceptance
cycles with its bounded services active (the Wayland probe was not exercised); the `main` rebuild has not been run
physically. The embedded BPF object digest (`ac932eaa…`) differs from the 26.05 build of the same source
(`6522fda0…`) only through build-path strings kept in its BTF (the source directory and the Rust toolchain store
path): disassembly is identical and, with debug information stripped, only `.BTF` and `.BTF.ext` differ. Reusing
earlier campaign results with this binary remains the Stutter owner's decision.
