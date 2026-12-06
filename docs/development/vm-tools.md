# Developer VM tools

Interactive and diagnostic VMs and appliances; part of the [development tooling index](../development-validation.md).

## Interactive desktop VM

Build the real desktop configuration with its bootloader variant:

```bash
nixos-rebuild build-vm-with-bootloader --flake .#desktop
# Equivalent explicit build:
nix build .#nixosConfigurations.desktop.config.system.build.vmWithBootLoader
vm_launcher=$(readlink -f result/bin/run-desktop-vm)
mkdir -p /tmp/nixos-desktop-vm
cd /tmp/nixos-desktop-vm
"$vm_launcher"
```

The launcher defaults to a private `desktop.qcow2` overlay and EFI-variable file
in the working directory. Reuse them for guest state across restarts; choose a
fresh directory for a clean guest. `/tmp` guest state is disposable across host
reboots. Keep guest images and raw receipts outside Git.

This extends the real desktop modules, Home Manager, services and ordinary
packages. It uses 4 virtual CPUs, 8 GiB RAM, a 32 GiB virtual disk and UEFI
systemd-boot. Physical Commander Core/RAPL services, activation prerequisites,
Disko disk declarations and Btrfs maintenance are disabled. No physical disk or
workstation credential file is consumed. The normal desktop remains unchanged.

The guest uses a persistent ext4 root. `/persist` is an ordinary guest-root
directory, retaining the same system/Home Manager bind-mount declarations.
Btrfs root reset and boot-only disposable-file cleanup are disabled; disposable
application backing directories survive guest restarts. This exercises desktop
composition and persistence mounts, while the targeted Btrfs tests remain the
storage/reset validation tier. The physical @optimization requirement applies
only to Btrfs hosts.

Greetd starts the normal Hyprland session. The VM user `p2949` has the VM-only
password `vm` for a console login; normal sudo policy remains available. For
headless diagnosis, use `QEMU_OPTS='-display none -serial stdio -monitor none'`
with the launcher. Serial and graphical consoles are enabled only in the VM.

Build, UEFI boot, Home Manager activation, guest persistence/reboot, active
Hyprland and a rendered Alacritty window have been verified. System and user
units reported no failures. Human interactive input/audio and application
workloads remain unexercised in the VM; physical acceptance is separate.
The desktop VM is an explicit developer tool and is not built by routine local validation.

## Interactive interrupted-recovery debugging

`interrupted-recovery-debug` is a deliberately invoked developer artifact for
inspecting the interrupted Btrfs root-replacement case over AF_VSOCK SSH. The
ordinary `interrupted-recovery` test remains unattended; its derivation does not
include the backdoor or the pause. The debug artifact is not a flake check and
is not installed in the productive desktop.

Build and run its interactive driver from a disposable working directory:

```sh
task_debug_driver="$(nix build .#interrupted-recovery-debug \
  --no-write-lock-file --no-link --print-out-paths)"
task_debug_work="$(mktemp -d)"
cd "$task_debug_work"
QEMU_OPTS='-display none' "$task_debug_driver/bin/nixos-test-driver"
```

At the Python prompt, enter `test_script()`. The test boots its VM, creates the
staged `@root-next` subvolume and pauses before creating the other data
subvolumes. At this checkpoint `@root` is absent, which exposes the interrupted
replacement state before recovery changes it. Copy the printed
`ssh -o User=root vsock-mux/.../machine_host.socket` command into another local
terminal. The desktop's systemd SSH proxy handles this per-run local socket;
no production SSH credential is involved. The backdoor provides unauthenticated
root access inside this disposable test VM only.

Useful commands inside the guest include:

```sh
journalctl -b --no-pager
systemctl --failed
systemctl status sshd.service
findmnt /mnt/impermanence-root
lsblk
btrfs subvolume list /mnt/impermanence-root
btrfs subvolume show /mnt/impermanence-root/@root-next
test ! -e /mnt/impermanence-root/@root
cat /proc/cmdline
bootctl status --no-pager
```

The top-level Btrfs filesystem is already mounted at `/mnt/impermanence-root`.
This allows direct inspection of the staged subvolume identity and missing
active root alongside the live journal, systemd and bootloader state. Return to
the driver terminal and press Enter to resume the existing recovery test.
After it completes, `exit()` or Ctrl-D leaves the Python prompt and cleans up the
VM. Socket paths are specific to the current run; use the command the driver
prints rather than a saved socket name.

## Distributed build routing proof

Run the disposable two-node experiment with:

```sh
nix build .#distributed-builds --no-write-lock-file --no-link --print-build-logs
```

The coordinator disables local builds and substitutes. It generates its SSH key
inside the guest and trusts the builder's freshly generated host key. Neither
private keys nor workstation builder credentials enter the Nix store. The
builder executes a sandboxed derivation whose output records the builder's
hostname; the test requires the output to be initially absent from both stores
and then valid with identical contents on both nodes. A second build requires
an advertised test feature. A build requiring the unadvertised `kvm` feature
must fail promptly without producing an output.

The hostname marker is a deliberately declared sandbox input used only to prove
execution location. This fixture does not establish reproducible benchmark
inputs or configure a productive remote builder. It also invokes the existing
optimization runtime admission function with the guest's observed identity and
requires rejection because the guest is virtualized. Distributed compilation
can produce candidates; authoritative measurements still require the designated
physical target and the complete optimization provenance gates.

## Standalone verity appliance

Build the separate image and run its explicit QEMU integrity test:

```bash
nix build .#benchmark-appliance --no-write-lock-file
nix build .#benchmark-appliance-test --no-write-lock-file --print-build-logs
```

The image output contains `benchmark-appliance_1.raw` and partition metadata in
`repart-output.json`. Its GPT disk contains an ESP with a UKI, an EROFS `/usr`
containing the Nix store, and a dm-verity hash partition. The root filesystem is
volatile tmpfs. Update by replacing the whole image; this appliance does not
provide an in-place NixOS switch or a writable package store.

SSH, DHCP networking, perf, turbostat, hwloc, numactl and the existing evaluation
benchmark runner are included. No login credential is shipped. To permit SSH,
add the operator's public key through the standard
`users.users.root.openssh.authorizedKeys.keys` option in the appliance
configuration and rebuild. Private keys stay outside the image. Serial output
reports the mount, verity, network and tool checks before emitting
`BENCHMARK_APPLIANCE_READY`.

The test boots the standalone image through UEFI with a disposable overlay;
it does not inject a guest agent or test credentials. It then changes one byte
in a private copy of the protected data partition and requires an explicit
verity corruption report and kernel panic. The original Nix-store image remains
unchanged. This tests integrity against the UKI's embedded root hash; the UKI is
unsigned, so this does not establish authenticated Secure Boot.

The image is independent of desktop deployment and the frozen benchmark
control. Its VM is for functional validation. The included benchmark runner
retains its physical control admission checks; booting this image does not
qualify it as an authoritative performance environment.

