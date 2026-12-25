{
  desktopSystem,
  inputs,
  pkgs,
  username,
}:
let
  inherit (pkgs) lib;
  diskDevice = "/dev/disk/by-id/virtio-reconstruction";
  installed = desktopSystem.extendModules {
    modules = [
      ({ modulesPath, ... }: {
        imports = [
          (modulesPath + "/testing/test-instrumentation.nix")
          (modulesPath + "/profiles/qemu-guest.nix")
        ];
        disko.devices.disk.main.device = lib.mkForce diskDevice;
        networking.hostName = lib.mkForce "reconstructed";
        hardware.commanderCore.enable = lib.mkForce false;
        systemd.services.cpu-package-power-limit.enable = lib.mkForce false;
        powerManagement.resumeCommands = lib.mkForce "";
        boot.loader.efi.canTouchEfiVariables = lib.mkForce false;
        boot.loader.timeout = lib.mkForce 1;
        boot.kernelParams = [ "console=ttyS0" ];
        # Retain declared GC policy but never run maintenance in this fixture.
        systemd.timers.nix-gc.wantedBy = lib.mkForce [ ];
        # A disabled drop-in masks nothing; render the instance's own unit instead.
        systemd.timers."btrfs-scrub@-" = {
          enable = lib.mkForce false;
          overrideStrategy = lib.mkForce "asDropinIfExists";
        };
        systemd.timers.fstrim.wantedBy = lib.mkForce [ ];
      })
    ];
  };
  qemuCommon = import "${pkgs.path}/nixos/lib/qemu-common.nix" { inherit (pkgs) lib stdenv; };
in
pkgs.testers.runNixOSTest {
  name = "blank-disk-reconstruction";
  meta.timeout = 7200;
  nodes.installer = { lib, ... }: {
    imports = [
      inputs.disko.nixosModules.disko
      {
        disko.devices =
          (import ../../../hosts/desktop/disko.nix {
            inherit (desktopSystem) config;
            inherit lib;
          }).disko.devices;
      }
    ];
    disko.enableConfig = false;
    disko.devices.disk.main.device = lib.mkForce diskDevice;
    environment.systemPackages = [
      pkgs.nixos-install-tools
      pkgs.openssl
      pkgs.btrfs-progs
    ];
    virtualisation = {
      graphics = false;
      qemu.consoles = [ "ttyS0,115200n8" ];
      qemu.options = [ "-vga none" ];
      memorySize = 4096;
      cores = 2;
      # Avoid a label collision after target Btrfs is also labelled nixos.
      rootDevice = "/dev/disk/by-id/virtio-root";
      additionalPaths = [ installed.config.system.build.toplevel ];
      emptyDiskImages = [
        {
          size = 98304;
          driveConfig.deviceExtraOpts.serial = "reconstruction";
        }
      ];
    };
    system.stateVersion = "26.05";
  };
  testScript = { nodes, ... }: ''
    import json
    import shlex
    import shutil
    import tempfile
    from pathlib import Path

    installer.start()
    installer.wait_for_unit("multi-user.target")
    installer.succeed("test -b ${diskDevice}")
    # Prove no filesystem/signature exists before invoking the actual Disko layout.
    installer.succeed("test -z \"$(wipefs -n --noheadings -o TYPE ${diskDevice})\"")
    installer.succeed("${nodes.installer.system.build.diskoScript}")
    installer.succeed("install -d -m 0700 /mnt/persist/secrets")
    installer.succeed("openssl passwd -6 -salt reconstruction vm-test-only > /mnt/persist/secrets/${username}-password-hash")
    installer.succeed("chmod 0600 /mnt/persist/secrets/${username}-password-hash")
    installer.succeed("install -d /mnt/persist/etc")
    installer.succeed("printf '%s\\n' 11111111111111111111111111111111 > /mnt/persist/etc/machine-id")
    installer.succeed("chmod 0444 /mnt/persist/etc/machine-id")
    installer.succeed("nixos-install --root /mnt --system ${installed.config.system.build.toplevel} --no-channel-copy --no-root-passwd", timeout=3600)
    installer.succeed("test -e /mnt/boot/EFI/BOOT/BOOTX64.EFI")
    installer.succeed("sync -f /mnt/nix/store")
    installer.shutdown()

    variables = Path(tempfile.mkdtemp()) / "efi-vars.fd"
    shutil.copyfile("${pkgs.OVMF.variables}", variables)
    command = shlex.split("${qemuCommon.qemuBinary pkgs.qemu_test}") + [
        "-m", "4096", "-smp", "2", "-vga", "none",
        "-drive", f"file={installer.state_dir}/empty0.qcow2,if=none,id=installed,format=qcow2",
        "-device", "virtio-blk-pci,drive=installed,serial=reconstruction",
        "-drive", "if=pflash,format=raw,unit=0,readonly=on,file=${pkgs.OVMF.firmware}",
        "-drive", f"if=pflash,format=raw,unit=1,file={variables}",
    ]
    # Deliberately no host store, 9p mount, kernel or initrd supplied by QEMU.
    machine = create_machine(start_command=shlex.join(command), name="reconstructed")
    driver.machines_qemu.append(machine)
    machine.start(allow_reboot=True)

    def assert_scrub_masked_and_maintenance_timers_inactive():
        state = machine.succeed("systemctl show -p LoadState --value btrfs-scrub@-.timer").strip()
        assert state == "masked", f"btrfs-scrub@-.timer LoadState={state}"
        for timer in ["btrfs-scrub@-.timer", "nix-gc.timer", "fstrim.timer"]:
            active = machine.succeed(f"systemctl show -p ActiveState --value {timer}").strip()
            assert active == "inactive", f"{timer} ActiveState={active}"

    machine.wait_for_unit("multi-user.target", timeout=600)
    assert_scrub_masked_and_maintenance_timers_inactive()
    machine.wait_for_unit("home-manager-${username}.service", timeout=600)
    machine.succeed("test $(readlink -f /run/current-system) = ${installed.config.system.build.toplevel}")
    machine.succeed("test $(cat /etc/machine-id) = 11111111111111111111111111111111")
    machine.succeed("test -z \"$(findmnt -rn -t 9p,overlay)\"")
    for path in ["/nix", "/persist", "/var/lib/nixos-optimization", "/.snapshots", "/boot"]:
        machine.succeed(f"mountpoint {path}")
    for path in ["/home", "/var"]:
        machine.fail(f"mountpoint {path}")
    for path in ["/home/${username}/Documents", "/home/${username}/.codex", "/var/lib/nixos"]:
        machine.succeed(f"mountpoint {path}")
    machine.succeed("test \"$(getent shadow ${username} | cut -d: -f2)\" = \"$(cat /persist/secrets/${username}-password-hash)\"")
    machine.succeed("logger -t reconstruction ephemeral-journal-probe")
    machine.succeed("journalctl --sync")
    machine.succeed("touch /reconstruction-local /persist/reconstruction-persistent /home/${username}/undeclared-proof /var/tmp/undeclared-proof /home/${username}/Documents/persistent-proof /var/lib/nixos/persistent-proof /var/lib/nixos-optimization/persistent-proof")
    machine.reboot()
    machine.wait_for_unit("multi-user.target", timeout=600)
    assert_scrub_masked_and_maintenance_timers_inactive()
    machine.succeed("test ! -e /reconstruction-local && test -e /persist/reconstruction-persistent")
    # GPU remediation G1: the journal is persistent and bounded, so the previous boot stays readable.
    machine.succeed("mountpoint /var/log/journal")
    machine.succeed("journalctl -b -1 --no-pager --grep=ephemeral-journal-probe")
    for path in ["/home/${username}/undeclared-proof", "/var/tmp/undeclared-proof"]:
        machine.succeed(f"test ! -e {path}")
    for path in ["/home/${username}/Documents/persistent-proof", "/var/lib/nixos/persistent-proof", "/var/lib/nixos-optimization/persistent-proof"]:
        machine.succeed(f"test -e {path}")
    root_id = machine.succeed("btrfs subvolume show / | sed -n 's/.*Subvolume ID:[[:space:]]*//p'").strip()
    resets = machine.succeed("grep -c 'RESET complete' /persist/ephemeral-root-reset.log").strip()
    assert int(resets) >= 2
    machine.succeed("touch /reconstruction-recovery-local")
    entries = json.loads(machine.succeed("bootctl list --json=short"))
    # 26.11 names entries by content hash; the specialisation is only in the title.
    recovery = [entry["id"] for entry in entries if "(persistent-root)" in (entry.get("showTitle") or entry.get("title") or "")]
    assert recovery
    machine.succeed(f"bootctl set-oneshot {shlex.quote(recovery[0])}")
    machine.reboot()
    machine.wait_for_unit("multi-user.target", timeout=600)
    assert_scrub_masked_and_maintenance_timers_inactive()
    machine.succeed("test -e /reconstruction-recovery-local && test -e /persist/reconstruction-persistent")
    assert machine.succeed("btrfs subvolume show / | sed -n 's/.*Subvolume ID:[[:space:]]*//p'").strip() == root_id
    assert machine.succeed("grep -c 'RESET complete' /persist/ephemeral-root-reset.log").strip() == resets
    machine.succeed("test $(cat /etc/machine-id) = 11111111111111111111111111111111")
    machine.succeed("test -z \"$(systemctl --failed --no-legend --plain)\"")
    machine.reboot()
    machine.wait_for_unit("multi-user.target", timeout=600)
    assert_scrub_masked_and_maintenance_timers_inactive()
    machine.succeed("test ! -e /reconstruction-recovery-local && test -e /persist/reconstruction-persistent")
    assert int(machine.succeed("grep -c 'RESET complete' /persist/ephemeral-root-reset.log").strip()) == int(resets) + 1
    machine.shutdown()
    installer.start()
    installer.wait_for_unit("multi-user.target")
    installer.succeed("mkdir -p /mnt/reconstruction-inspect")
    installer.succeed("mount -t btrfs -o ro,rescue=nologreplay,subvolid=5 ${diskDevice}-part3 /mnt/reconstruction-inspect")
    for name in ["@root", "@nix", "@persist", "@optimization", "@snapshots"]:
        installer.succeed(f"btrfs subvolume show /mnt/reconstruction-inspect/{name}")
    for name in ["@home", "@var"]:
        installer.succeed(f"test ! -e /mnt/reconstruction-inspect/{name}")
    installer.succeed("test $(cat /mnt/reconstruction-inspect/@persist/etc/machine-id) = 11111111111111111111111111111111")
    installer.succeed("umount /mnt/reconstruction-inspect")
  '';
}
