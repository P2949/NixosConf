# Observation and assertion helpers for the ephemeral-root VM tests.
# Executed by the NixOS test driver after prefix.py data is injected; `machine` and the
# injected names come from that namespace.
# ruff: noqa: F821

import re
from pathlib import PurePosixPath
from shlex import quote as q

machine_ids = []
ephemeral_paths = [
    "/etc/granular-proof",
    "/root/granular-proof",
    "/tmp/granular-proof",
    "/srv/granular-proof",
    "/usr/local/granular-proof",
    "/home/tester/.cache/granular-proof",
    "/home/tester/undeclared/granular-proof",
    "/var/cache/granular-proof",
    "/var/tmp/granular-proof",
    "/var/lib/undeclared-service/granular-proof",
]
persistent_paths = [
    "/home/tester/Documents/granular-proof",
    "/home/tester/.ssh/granular-proof",
    "/var/lib/nixos/granular-proof",
    "/var/lib/impermanence-fixture",
    "/var/lib/nixos-optimization/granular-proof",
    "/persist/granular-proof",
    "/etc/NetworkManager/system-connections/granular-proof",
]
if granular:
    ephemeral_paths += ["/home/tester/.cache/mo2-lint/granular-proof"]
    ephemeral_paths += application_cache_paths
    ephemeral_paths += application_file_paths
    ephemeral_paths += ["/var/lib/NetworkManager/granular-test.lease"]
    persistent_paths += ["/var/lib/NetworkManager/granular-proof"]
    persistent_paths += [
        "/home/tester/.local/share/Steam/steamapps/shadercache/granular-proof",
        "/home/tester/.config/Epic/UnrealEngine/Common/DerivedDataCache/granular-proof",
        "/home/tester/.claude/granular-proof",
        "/home/tester/.claude.json",
        "/home/tester/Videos/granular-proof",
        "/home/tester/.config/obs-studio/basic/profiles/granular-proof",
        "/home/tester/.config/obs-studio/basic/scenes/granular-proof",
        "/home/tester/.config/zen/profile/storage/granular-proof",
        "/home/tester/.local/share/kdenlive/granular-proof",
        "/home/tester/.local/share/stalefiles/kdenlive/granular-proof",
        "/home/tester/.config/mo2-lint/granular-proof",
        "/home/tester/.local/share/mo2-lint/granular-proof",
        "/home/tester/.local/bin/wine2linux",
    ]


def write_sentinel(path, persistent=False):
    content = (
        "printf 'persistent\\n' > " + q(path) if persistent else "touch " + q(path)
    )
    command = "mkdir -p " + q(str(PurePosixPath(path).parent)) + "; " + content
    if path.startswith("/home/tester/"):
        command = "su - tester -c " + q(command)
    machine.succeed(command)


def arm_ephemeral_boot():
    machine.log(machine.succeed("cat /boot/loader/loader.conf"))
    machine.log(machine.succeed("bootctl list --no-pager"))

    machine.log(
        machine.succeed(
            "for entry in /boot/loader/entries/*.conf; do "
            "echo === $entry; "
            "grep -E '^(title|linux|initrd|options) ' \"$entry\"; "
            "done"
        )
    )

    machine.succeed(
        "entry=$(grep -lF -- "
        f"'{EPHEMERAL_SYSTEM}/init' "
        "/boot/loader/entries/*.conf | head -n1); "
        'test -n "$entry"; '
        'id=$(basename "$entry"); '
        "grep -q '^default ' /boot/loader/loader.conf; "
        'sed -i "s|^default .*|default $id|" '
        "/boot/loader/loader.conf; "
        'grep -Fx "default $id" '
        "/boot/loader/loader.conf"
    )

    machine.succeed("sync")
    machine.log(machine.succeed("cat /boot/loader/loader.conf"))
    machine.log(machine.succeed("bootctl list --no-pager"))


def validate_boot(expected_boot_count):
    expected_reset_count = expected_boot_count - int(recovery)
    machine.wait_for_unit("multi-user.target")

    machine.log(machine.succeed("readlink -f /run/current-system"))
    machine.log(machine.succeed("findmnt -rn -o SOURCE,FSTYPE,OPTIONS /"))
    machine.log(
        machine.succeed(
            "test ! -e /persist/ephemeral-root-reset.log "
            "|| cat /persist/ephemeral-root-reset.log"
        )
    )

    # Prove that the test really reached the configuration under test
    # before making any higher-level service assertions.
    machine.succeed(
        f"test \"$(readlink -f /run/current-system)\" = '{EPHEMERAL_SYSTEM}'"
    )

    # Prove that the real root is the Btrfs ephemeral root rather
    # than the bootstrap VM's ext4 filesystem.
    machine.succeed('test "$(findmnt -rn -o FSTYPE /)" = btrfs')
    machine.succeed("findmnt -rn -o OPTIONS / | grep -q 'subvol=/@root'")

    # The reset service must have run during this boot.
    machine.succeed(
        "test \"$(grep -c 'BEGIN boot_id=' "
        '/persist/ephemeral-root-reset.log)" '
        f"= {expected_boot_count}"
    )
    machine.succeed(
        "test \"$(grep -c 'RESET complete' "
        '/persist/ephemeral-root-reset.log)" '
        f"= {expected_reset_count}"
    )

    machine.wait_for_unit("dbus.service")
    machine.wait_for_unit("systemd-logind.service")
    machine.wait_for_unit("NetworkManager.service")

    machine.wait_until_succeeds(
        "systemctl is-active --quiet home-manager-tester.service "
        "|| systemctl is-failed --quiet home-manager-tester.service"
    )
    machine.log(
        machine.succeed(
            "systemctl status --no-pager -l home-manager-tester.service || true"
        )
    )
    machine.log(
        machine.succeed(
            "journalctl -b -u home-manager-tester.service --no-pager -o cat || true"
        )
    )
    machine.log(
        machine.succeed("journalctl -b -t hm-activate-tester --no-pager -o cat || true")
    )
    machine.log(
        machine.succeed(
            "id tester; "
            "stat -c '%U:%G %a %n' /home /home/tester; "
            "find /home/tester -maxdepth 4 "
            "-printf '%M %u:%g %p -> %l\\n' "
            "2>/dev/null | sort; "
            "find /nix/var/nix/profiles/per-user/tester -maxdepth 2 "
            "-printf '%M %u:%g %p -> %l\\n' "
            "2>/dev/null | sort || true"
        )
    )
    machine.succeed("systemctl is-active --quiet home-manager-tester.service")

    machine.succeed("test ! -e /root-sentinel")
    machine.succeed("test -f /persist/persist-sentinel")
    machine.succeed("test -f /etc/nixos/persist-sentinel")
    if not granular:
        machine.succeed("test -f /var/var-sentinel")
        machine.succeed("test -f /home/home-sentinel")
    else:
        for path in ["/home", "/var", "/home/tester/.cache"]:
            machine.fail(f"mountpoint {q(path)}")
        machine.succeed(
            "findmnt -rn -o OPTIONS /var/lib/nixos-optimization | grep -q 'subvol=/@optimization'"
        )
        machine.succeed(
            "grep -Fx declarative /home/tester/.config/reconstruction-proof"
        )
        for path in ["/home/tester/Documents", "/home/tester/.ssh", "/var/lib/nixos"]:
            machine.succeed(f"mountpoint {q(path)}")
        for path in ephemeral_paths:
            machine.succeed(f"test ! -e {q(path)}")
        if expected_boot_count > 1:
            for path in persistent_paths:
                machine.succeed(f"grep -Fx persistent {q(path)}")
            machine.succeed(
                "cmp /var/lib/impermanence-fixture /persist/var/lib/impermanence-fixture"
            )
            machine.succeed("test -L /home/tester/.config/kdenliverc")
            machine.succeed("grep -Fx value=edited /home/tester/.config/kdenliverc")
        # Write through the active user mounts as the actual user, proving
        # that mount ownership permits ordinary application writes.
        machine.succeed(
            'su - tester -c \'printf "persistent\\n" > ~/Documents/granular-proof; printf "persistent\\n" > ~/.ssh/granular-proof\''
        )
        for path in persistent_paths[2:]:
            write_sentinel(path, persistent=True)
        for path in ephemeral_paths:
            write_sentinel(path)
        machine.succeed("test $(stat -c %a /home/tester/.ssh) = 700")
        machine.succeed("test $(stat -c %U:%G /home/tester/Documents) = tester:users")
        for path in application_cache_paths:
            # The overlay must come from reset-root storage, not the
            # persistent application's underlying directory.
            machine.succeed(f"findmnt -rn -o SOURCE -T {q(path)} | grep -F '/@root/'")
            write_sentinel(path)
        # Applications must be able to save configuration atomically.
        if expected_boot_count > 1:
            machine.succeed(
                "grep -Fx second /home/tester/.config/Code/preferences-fixture"
            )
        git_value = machine.succeed(
            "su - tester -c 'git config --global --get impermanence.fixture'"
        ).strip()
        assert git_value == ("seed" if expected_boot_count == 1 else "edited"), (
            git_value
        )
        machine.succeed(
            "su - tester -c 'echo first > ~/.config/Code/preferences-fixture; echo second > ~/.config/Code/preferences-fixture.new; mv ~/.config/Code/preferences-fixture.new ~/.config/Code/preferences-fixture'"
        )
        machine.succeed(
            "su - tester -c 'git config --global impermanence.fixture edited'"
        )
        machine.succeed("grep -q edited /persist/home/tester/.config/git/config")
        # Exercise KConfig's own atomic save through the persistent file
        # symlink, not a shell rename of the link itself.
        machine.succeed(
            "su - tester -c 'kwriteconfig6 --file ~/.config/kdenliverc --group PersistenceTest --key value edited'"
        )
        machine.succeed("test -L /home/tester/.config/kdenliverc")
        machine.succeed("grep -Fx value=edited /persist/home/tester/.config/kdenliverc")
        for path in ["/var/lib/portables", "/var/lib/machines", "/var/tmp"]:
            machine.fail(f"btrfs subvolume show {q(path)}")

    machine.succeed("mkdir /tmp/ephemeral-root-probe")
    machine.succeed("rmdir /tmp/ephemeral-root-probe")
    machine.succeed('test "$(stat -c %a /tmp)" = 1777')

    machine.succeed(
        'test "$(getent shadow tester | cut -d: -f2)" = '
        '"$(cat /persist/secrets/tester-password-hash)"'
    )

    if persist_machine_id:
        machine_id = machine.succeed("cat /etc/machine-id").strip()
        assert re.fullmatch(r"[0-9a-f]{32}", machine_id), machine_id
        machine_ids.append(machine_id)
        machine.succeed("cmp /etc/machine-id /persist/etc/machine-id")
        machine.succeed("test -s /persist/etc/machine-id")
        machine.log(f"Boot {expected_boot_count} machine-id: {machine_id}")
    else:
        machine.succeed("test ! -e /persist/etc/machine-id")
    if persist_machine_id and not granular:
        machine.succeed(f"test -d /var/log/journal/{machine_id}")
        machine.succeed(
            f"logger -t impermanence-journal 'persistent-boot-{expected_boot_count}'"
        )
        machine.succeed("journalctl --sync")
        for previous_boot in range(1, expected_boot_count + 1):
            machine.succeed(
                "journalctl -t impermanence-journal --no-pager -o cat "
                f"| grep -Fx 'persistent-boot-{previous_boot}'"
            )

    machine.succeed("mkdir -p /mnt/impermanence-root")
    machine.succeed(
        f"mount -t btrfs -o subvolid=5 {DISK_DEVICE} /mnt/impermanence-root"
    )
    machine.succeed("test ! -e /mnt/impermanence-root/@root-next")
    machine.succeed("umount /mnt/impermanence-root")
    machine.succeed(
        "test \"$(grep -c 'RECOVERY complete' "
        '/persist/ephemeral-root-reset.log || true)" '
        f"= {int(recovery)}"
    )
