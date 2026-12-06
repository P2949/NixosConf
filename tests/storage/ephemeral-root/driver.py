# Boot-sequence scenario for the ephemeral-root VM tests (probes.py supplies the helpers).
# ruff: noqa: F821

machine.start(allow_reboot=True)
machine.wait_for_unit("multi-user.target")

machine.succeed(f"mkfs.btrfs -f -L impermanence-test {DISK_DEVICE}")
machine.succeed("mkdir -p /mnt/impermanence-root")
machine.succeed(f"mount -t btrfs -o subvolid=5 {DISK_DEVICE} /mnt/impermanence-root")

if recovery:
    machine.succeed("btrfs subvolume create /mnt/impermanence-root/@root-next")
    staging_identity = machine.succeed(
        "btrfs subvolume show /mnt/impermanence-root/@root-next "
        "| grep -E '^\\s*(UUID|Subvolume ID):'"
    )
else:
    machine.succeed("btrfs subvolume create /mnt/impermanence-root/@root")
    machine.succeed("btrfs subvolume create /mnt/impermanence-root/@root/tmp")
    machine.succeed("btrfs subvolume create /mnt/impermanence-root/@root/srv")
    machine.succeed("chmod 1777 /mnt/impermanence-root/@root/tmp")
    machine.succeed("echo disposable > /mnt/impermanence-root/@root/root-sentinel")

if debug_pause:
    machine.wait_for_unit("sshd.service")
    machine.log("Debug checkpoint: interrupted @root-next exists; @root is absent")
    input(
        "Inspect this VM through the printed VSock SSH command; press Enter to continue: "
    )
machine.succeed("btrfs subvolume create /mnt/impermanence-root/@persist")
if granular:
    machine.succeed("btrfs subvolume create /mnt/impermanence-root/@optimization")
else:
    machine.succeed("btrfs subvolume create /mnt/impermanence-root/@var")
    machine.succeed("btrfs subvolume create /mnt/impermanence-root/@home")
    machine.succeed("mkdir -p /mnt/impermanence-root/@home/tester")
    machine.succeed("chown 1000:100 /mnt/impermanence-root/@home/tester")
    machine.succeed("chmod 0755 /mnt/impermanence-root/@home/tester")

machine.succeed("mkdir -p /mnt/impermanence-root/@persist/secrets")
machine.succeed("mkdir -p /mnt/impermanence-root/@persist/etc/nixos")
machine.succeed(
    "mkdir -p /mnt/impermanence-root/@persist/etc/NetworkManager/system-connections"
)

machine.succeed(
    "openssl passwd -6 -salt nixos-test test > /mnt/impermanence-root/@persist/secrets/tester-password-hash"
)
machine.succeed(
    "chmod 0600 /mnt/impermanence-root/@persist/secrets/tester-password-hash"
)

machine.succeed("chown 1000:100 /mnt/impermanence-root/@persist/etc/nixos")
machine.succeed("chmod 0755 /mnt/impermanence-root/@persist/etc/nixos")
machine.succeed(
    "chmod 0700 /mnt/impermanence-root/@persist/etc/NetworkManager/system-connections"
)

machine.succeed("echo persistent > /mnt/impermanence-root/@persist/persist-sentinel")
machine.succeed(
    "echo repository-state > /mnt/impermanence-root/@persist/etc/nixos/persist-sentinel"
)
if granular:
    machine.succeed(
        "install -d -m 0700 -o 1000 -g 100 /mnt/impermanence-root/@persist/home/tester /mnt/impermanence-root/@persist/home/tester/.config /mnt/impermanence-root/@persist/home/tester/.config/git"
    )
    machine.succeed(
        "printf '[impermanence]\\nfixture = seed\\n' > /mnt/impermanence-root/@persist/home/tester/.config/git/config"
    )
    machine.succeed(
        "chown 1000:100 /mnt/impermanence-root/@persist/home/tester/.config/git/config"
    )
if not granular:
    machine.succeed("echo persistent-var > /mnt/impermanence-root/@var/var-sentinel")
    machine.succeed("echo persistent-home > /mnt/impermanence-root/@home/home-sentinel")

machine.succeed("umount /mnt/impermanence-root")

machine.succeed(f"{EPHEMERAL_SYSTEM}/bin/switch-to-configuration boot")

arm_ephemeral_boot()

machine.crash()
machine.start(allow_reboot=True)

validate_boot(1)

if recovery:
    root_identity = machine.succeed(
        "btrfs subvolume show / | grep -E '^\\s*(UUID|Subvolume ID):'"
    )
    assert root_identity == staging_identity, (root_identity, staging_identity)
    machine.succeed("mkdir -p /mnt/impermanence-root")
    machine.succeed(
        f"mount -t btrfs -o subvolid=5 {DISK_DEVICE} /mnt/impermanence-root"
    )
    machine.succeed("test ! -e /mnt/impermanence-root/@root-next")
    machine.succeed("btrfs subvolume create /mnt/impermanence-root/@root-next")
    stale_identity = machine.succeed(
        "btrfs subvolume show /mnt/impermanence-root/@root-next "
        "| grep -E '^\\s*(UUID|Subvolume ID):'"
    )
    machine.succeed("umount /mnt/impermanence-root")

machine.succeed("echo disposable-second > /root-sentinel")
machine.succeed("echo second >> /persist/persist-sentinel")
arm_ephemeral_boot()
machine.reboot()

validate_boot(2)

if recovery:
    new_identity = machine.succeed(
        "btrfs subvolume show / | grep -E '^\\s*(UUID|Subvolume ID):'"
    )
    assert new_identity not in (root_identity, stale_identity), new_identity
    machine.succeed(
        f"mount -t btrfs -o subvolid=5 {DISK_DEVICE} /mnt/impermanence-root"
    )
    machine.succeed("test ! -e /mnt/impermanence-root/@root-next")
    machine.succeed("umount /mnt/impermanence-root")
    machine.succeed(
        "grep -Fq 'deleting stale empty staging subvolume @root-next' "
        "/persist/ephemeral-root-reset.log"
    )

machine.succeed("echo disposable-third > /root-sentinel")
machine.succeed("echo third >> /persist/persist-sentinel")
arm_ephemeral_boot()
machine.reboot()

validate_boot(3)

machine.succeed(
    "test \"$(grep -c 'RESET complete' /persist/ephemeral-root-reset.log)\" "
    f"= {3 - int(recovery)}"
)
machine.succeed(
    "test \"$(grep 'BEGIN boot_id=' "
    "/persist/ephemeral-root-reset.log "
    "| sed -E 's/.*boot_id=([^ ]+).*/\\1/' "
    '| sort -u | wc -l)" = 3'
)

if persist_machine_id:
    assert len(machine_ids) == 3
    assert len(set(machine_ids)) == 1, machine_ids

if persistent_fallback:
    # A real persistent-root boot after three resets must retain both
    # ordinary root state and the same identity/journal backing.
    root_before_fallback = machine.succeed(
        "btrfs subvolume show / | grep -E '^\\s*(UUID|Subvolume ID):'"
    )
    reset_log_before_fallback = machine.succeed("cat /persist/ephemeral-root-reset.log")
    machine.succeed("echo keep-on-recovery > /root-sentinel")
    # The fixture shares only the host store, not persistent /nix metadata.
    # Recreate the profile a real nixos-rebuild boot would install before
    # asking systemd-boot to enumerate generations on the reset root.
    machine.succeed(
        "mkdir -p /nix/var/nix/profiles; "
        f"ln -sfn '{FALLBACK_SYSTEM}' /nix/var/nix/profiles/system-1-link; "
        "ln -sfn system-1-link /nix/var/nix/profiles/system"
    )
    machine.succeed(f"{FALLBACK_SYSTEM}/bin/switch-to-configuration boot")
    machine.succeed(
        f"entry=$(grep -lF '{FALLBACK_SYSTEM}/init' /boot/loader/entries/*.conf | head -n1); "
        'test -n "$entry"; '
        'id=$(basename "$entry"); '
        'sed -i "s|^default .*|default $id|" /boot/loader/loader.conf'
    )
    machine.succeed("sync")
    machine.reboot()
    machine.wait_for_unit("multi-user.target")
    machine.succeed(
        f"test \"$(readlink -f /run/current-system)\" = '{FALLBACK_SYSTEM}'"
    )
    root_after_fallback = machine.succeed(
        "btrfs subvolume show / | grep -E '^\\s*(UUID|Subvolume ID):'"
    )
    assert root_after_fallback == root_before_fallback
    assert (
        machine.succeed("cat /persist/ephemeral-root-reset.log")
        == reset_log_before_fallback
    )
    machine.succeed("grep -Fx keep-on-recovery /root-sentinel")
    assert machine.succeed("cat /etc/machine-id").strip() == machine_ids[0]
    machine.succeed("cmp /etc/machine-id /persist/etc/machine-id")
    if not granular:
        for previous_boot in range(1, 4):
            machine.succeed(
                "journalctl -t impermanence-journal --no-pager -o cat "
                f"| grep -Fx 'persistent-boot-{previous_boot}'"
            )
    for service in ["NetworkManager", "dbus", "systemd-logind", "home-manager-tester"]:
        machine.wait_for_unit(service + ".service")
    machine.succeed(
        'test "$(getent shadow tester | cut -d: -f2)" = '
        '"$(cat /persist/secrets/tester-password-hash)"'
    )
    machine.succeed('test -z "$(systemctl --failed --no-legend --plain)"')
    machine.log(
        "Persistent-root fallback retained root, identity, journal and credentials"
    )

if granular:
    # A second recovery boot must retain ordinary home/var state as well.
    for path in ephemeral_paths:
        machine.succeed(f"test -e {q(path)}")
    for path in persistent_paths:
        machine.succeed(f"grep -Fx persistent {q(path)}")
    machine.succeed("grep -Fx value=edited /home/tester/.config/kdenliverc")
    machine.reboot()
    machine.wait_for_unit("multi-user.target")
    machine.wait_for_unit("home-manager-tester.service")
    machine.succeed(
        f"test \"$(readlink -f /run/current-system)\" = '{FALLBACK_SYSTEM}'"
    )
    assert (
        machine.succeed("cat /persist/ephemeral-root-reset.log")
        == reset_log_before_fallback
    )
    for path in ephemeral_paths:
        machine.succeed(f"test -e {q(path)}")
    for path in persistent_paths:
        machine.succeed(f"grep -Fx persistent {q(path)}")
    machine.succeed("grep -Fx value=edited /home/tester/.config/kdenliverc")

    # Installing the recovery-only profile above lets bootloader cleanup
    # remove the normal initrd. Reinstall the normal generation, as a real
    # nixos-rebuild boot does, before selecting it for the return boot.
    machine.succeed(f"ln -sfn '{EPHEMERAL_SYSTEM}' /nix/var/nix/profiles/system-1-link")
    machine.succeed(f"{EPHEMERAL_SYSTEM}/bin/switch-to-configuration boot")
    arm_ephemeral_boot()
    machine.reboot()
    validate_boot(4)
    assert machine.succeed("cat /etc/machine-id").strip() == machine_ids[0]
    machine.succeed('test -z "$(systemctl --failed --no-legend --plain)"')
