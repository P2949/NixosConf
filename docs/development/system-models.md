# System model experiments

Explicit VM experiments and hardware comparisons; part of the [development tooling index](../development-validation.md).

## Immutable `/etc`, Userborn and perlless VM

```bash
nix build .#immutable-etc-userborn --no-write-lock-file --print-build-logs
```

This explicit developer test imports Nixpkgs' perlless profile in a disposable
VM, enables read-only `/etc`, and lets Userborn maintain account files under
`/var/lib/nixos`. A service runs as a declarative UID and writes only to its
systemd-managed state directory. The test switches to a second configuration
with changed `/etc` content and an additional account, then switches back.
At each stage it checks the service's output and ownership, stable identity,
read-only `/etc`, and absence of Perl in the guest store. The profile also
rejects Perl dependencies when building the system closure.

Immutable `/etc` needs declarations for files that traditional services create
there. The guest declares a synthetic machine ID before PID 1 and D-Bus start;
it never copies the physical workstation's identity. Networkd and resolved keep
network/resolver runtime state under `/run`. Userborn's account files remain
outside `/etc`, with declarative symlinks into the immutable tree. These choices
belong to this experiment and do not alter desktop policy or persistence.

The guest uses its own store image with a disposable writable overlay for Nix
path registration, rather than mounting the host store, so its Perl absence
check describes the guest closure. Build/runtime evidence from this
VM establishes functional behavior only; it does not establish a desktop
performance or maintenance benefit, and does not authorize physical adoption.

## AArch64 package execution through binfmt

```bash
nix build .#aarch64-binfmt --no-write-lock-file --print-build-logs
```

This developer VM cross-builds GNU Hello for AArch64 using the pinned Nixpkgs
cross package set. It checks the native and foreign ELF machine headers, then
executes both package paths directly on an x86_64 guest. The guest alone enables
`boot.binfmt.emulatedSystems = [ "aarch64-linux" ]`; the kernel dispatches the
foreign binary through QEMU user emulation.

The negative phase unregisters the guest's AArch64 rule and requires an explicit
`Exec format error`, while native execution continues. Restarting
`systemd-binfmt` must restore foreign execution. This distinguishes transparent
kernel dispatch from invoking QEMU manually or accidentally testing a native
binary. Registration changes affect only the disposable VM.

Use this for cross-architecture packaging and execution validation. Emulated
runtime is not comparable to native performance and is never benchmark evidence.
No emulated platform is added to the physical workstation or benchmark control.

## Future kexec diagnostic sessions

```bash
nix build .#diagnostic-kexec --no-write-lock-file
nix build .#kexec-diagnostic-test --no-write-lock-file --print-build-logs
```

The separate `diagnostic` configuration builds Nixpkgs' native `kexecTree` with
`bzImage`, `initrd.gz` and `kexec-boot`. It contains a volatile root and embedded
store, SSH/networking, perf, matching-kernel turbostat, hwloc, numactl, stress-ng,
Btrfs/NVMe/SMART tools and hardware inventory commands. It has no desktop or
workstation storage policy, and ships no login credential. An operator can add
an SSH public key through the standard root `authorizedKeys` option and rebuild;
private keys do not belong in the image.

The explicit QEMU test invokes `kexec-boot` only inside its disposable guest.
The target is the standalone diagnostic image, without a test guest agent. Its
serial health check requires the diagnostic hostname, a fresh volatile root,
network route, SSH and diagnostic tools. The test requires a changed kernel boot
ID before accepting `DIAGNOSTIC_READY`.

Keep this as a future maintenance capability. The generated `kexec-boot` script
immediately replaces the running kernel; building it does not invoke it. No
physical transition is part of the VM workflow. A physical diagnostic session
requires its own maintenance window and orderly shutdown of productive work.
Kexec skips firmware initialization, so results from it never qualify as
physical performance A/B evidence or replace the frozen benchmark control.

## Facter hardware comparison

Use Facter for a deliberate audit, rather than replacing curated hardware policy.
Obtain the scanner from the repository's pinned Nixpkgs input:

```bash
facter_package=$(nix build --impure --no-link --print-out-paths --expr \
  '(builtins.getFlake "/etc/nixos").inputs.nixpkgs.legacyPackages.x86_64-linux.nixos-facter')
umask 077
sudo "$facter_package/bin/nixos-facter" > /path/to/private/facter.json
```

Choose a fresh report path outside Git in retained private storage. Reports
contain machine identifiers. Keep raw reports and closure receipts private;
record source/tool identities and the scanner's actual version output alongside
them. A scan does not activate hardware configuration.

For a comparison, extend the desktop configuration in a private Nix expression
with `hardware.facter.report = builtins.fromJSON (builtins.readFile reportPath)`.
Compare the selected options and realized toplevel closures against the same
committed source with Facter disabled. Keep the curated configuration in both
sides to identify what enabling inferred policy would add. Do not activate the
comparison output. Incorporate a finding only when it solves an identified
hardware need; automatic defaults are not evidence that current policy is wrong.

The workstation audit found the detected storage drivers already available in
the initrd, with existing firmware and microcode policy covering those findings.
The inferred configuration additionally selected early AMD graphics, explicit
KVM loading, per-interface DHCP and different GRUB/X defaults. Its built initrd
and NAR-accounted store closure grew, without establishing a missing hardware
capability or a runtime benefit. The running system already had AMD graphics
and KVM loaded. Retain curated hardware policy; the inferred configuration was
built for comparison and was not activated or runtime-qualified.

