{
  inputs,
  pkgs,
  persistMachineId ? false,
  recovery ? false,
  persistentFallback ? false,
  granular ? false,
  debugPause ? false,
}:

let
  ephemeralDirectories = import ../../../home/p2949/persistence/ephemeral-directories.nix;
  ephemeralFiles = import ../../../home/p2949/persistence/ephemeral-files.nix;
  applicationCachePaths = pkgs.lib.concatMap (
    entry: map (child: "/home/tester/${entry.parent}/${child}/granular-proof") entry.children
  ) ephemeralDirectories;
  # Instantiate each glob with a deterministic filename that its tmpfiles rule
  # must remove. Never hand-transcribe the application's disposable file list.
  applicationFilePaths = pkgs.lib.concatMap (
    entry:
    map (
      child: "/home/tester/${entry.parent}/${builtins.replaceStrings [ "*" ] [ "granular-proof-" ] child}"
    ) entry.children
  ) ephemeralFiles;
  diskDevice = "/dev/disk/by-id/virtio-impermanence-root";
in
assert !persistentFallback || persistMachineId;
assert !debugPause || recovery;
pkgs.testers.runNixOSTest {
  name =
    if granular then
      "granular-impermanence"
    else if persistentFallback then
      "impermanence-root-fallback"
    else if recovery then
      "impermanence-root-recovery"
    else if persistMachineId then
      "impermanence-root-b"
    else
      "impermanence-root-a";

  # Only the explicitly requested developer variant exposes this backdoor.
  sshBackdoor.enable = debugPause;

  nodes.machine =
    { pkgs, ... }:
    let
      btrfsConfiguration = {
        imports = pkgs.lib.optionals granular [ ../../../hosts/desktop/persistence.nix ];
        _module.args.username = "tester";
        virtualisation = {
          useDefaultFilesystems = false;

          fileSystems = {
            "/" = {
              device = diskDevice;
              fsType = "btrfs";
              options = [
                "subvol=@root"
                "compress=zstd:1"
                "noatime"
              ];
            };

            "/persist" = {
              device = diskDevice;
              fsType = "btrfs";
              options = [
                "subvol=@persist"
                "compress=zstd:1"
                "noatime"
              ];
              neededForBoot = true;
            };

          }
          // pkgs.lib.optionalAttrs (!granular) {
            "/var" = {
              device = diskDevice;
              fsType = "btrfs";
              options = [
                "subvol=@var"
                "compress=zstd:1"
                "noatime"
              ];
            };

            "/home" = {
              device = diskDevice;
              fsType = "btrfs";
              options = [
                "subvol=@home"
                "compress=zstd:1"
                "noatime"
              ];
            };
          }
          // pkgs.lib.optionalAttrs granular {
            "/var/lib/nixos-optimization" = {
              device = diskDevice;
              fsType = "btrfs";
              options = [ "subvol=@optimization" ];
            };
          };
        };

        boot.ephemeralBtrfsRoot.enable = true;

        environment.persistence."/persist" =
          if granular then
            {
              files = [ "/var/lib/impermanence-fixture" ];
            }
          else
            {
              hideMounts = true;

              files = pkgs.lib.optional persistMachineId "/etc/machine-id";

              directories = [
                {
                  directory = "/etc/nixos";
                  user = "tester";
                  group = "users";
                  mode = "0755";
                }

                {
                  directory = "/etc/NetworkManager/system-connections";
                  mode = "0700";
                }
              ];
            };

        networking.networkmanager.enable = true;

        services.journald.settings.Journal.Storage = pkgs.lib.mkIf (
          persistMachineId && !granular
        ) "persistent";

        users.users.tester = {
          isNormalUser = true;
          uid = 1000;
          createHome = true;
          shell = pkgs.bashInteractive;
          hashedPasswordFile = "/persist/secrets/tester-password-hash";
        };

        home-manager = {
          useGlobalPkgs = true;
          useUserPackages = true;
          verbose = true;

          users.tester = {
            imports = pkgs.lib.optionals granular [ ../../../home/p2949/persistence/default.nix ];
            home.username = "tester";
            home.homeDirectory = "/home/tester";
            home.stateVersion = "26.05";

            home.activationGenerateGcRoot = false;
            home.file.".config/reconstruction-proof".text = "declarative\n";
          };
        };
      };
    in
    {
      imports = [
        inputs.impermanence.nixosModules.impermanence
        inputs.home-manager.nixosModules.home-manager
        ../../../modules/storage/ephemeral-btrfs-root
      ];

      virtualisation = {
        emptyDiskImages = [
          {
            size = 4096;
            driveConfig.deviceExtraOpts.serial = "impermanence-root";
          }
        ];

        useBootLoader = true;
        mountHostNixStore = true;
        useEFIBoot = true;

        memorySize = 2048;
        cores = 2;
        # None of these storage variants uses display assertions. Apply the
        # documented hosted-CI bochs framebuffer workaround to the entire
        # shared harness, including the root-reset and recovery variants.
        graphics = false;
        qemu.consoles = [ "ttyS0,115200n8" ];
        qemu.options = [ "-vga none" ];
      };

      boot.loader.systemd-boot.enable = true;
      boot.loader.efi.canTouchEfiVariables = true;

      boot.initrd.systemd = {
        enable = true;
        emergencyAccess = true;
      };

      environment.systemPackages = [
        pkgs.btrfs-progs
        pkgs.openssl
      ]
      ++ pkgs.lib.optionals granular [
        pkgs.git
        pkgs.kdePackages.kconfig
      ];

      specialisation = {
        ephemeral.configuration = btrfsConfiguration;
      }
      // pkgs.lib.optionalAttrs persistentFallback {
        persistent-root.configuration = {
          imports = [ btrfsConfiguration ];
          boot.ephemeralBtrfsRoot.enable = pkgs.lib.mkForce false;
        };
      };

      system.stateVersion = "26.05";
    };

  testScript =
    { nodes, ... }:
    let
      py = value: if value then "True" else "False";
    in
    # The only Nix-generated Python is this data prefix; the scenario lives in plain Python files.
    ''
      recovery = ${py recovery}
      persist_machine_id = ${py persistMachineId}
      granular = ${py granular}
      persistent_fallback = ${py persistentFallback}
      debug_pause = ${py debugPause}
      DISK_DEVICE = ${builtins.toJSON diskDevice}
      EPHEMERAL_SYSTEM = ${builtins.toJSON "${nodes.machine.specialisation.ephemeral.configuration.system.build.toplevel}"}
      FALLBACK_SYSTEM = ${builtins.toJSON (pkgs.lib.optionalString persistentFallback "${nodes.machine.specialisation.persistent-root.configuration.system.build.toplevel}")}
      application_cache_paths = ${builtins.toJSON applicationCachePaths}
      application_file_paths = ${builtins.toJSON applicationFilePaths}

    ''
    + builtins.readFile ./probes.py
    + builtins.readFile ./driver.py;
}
