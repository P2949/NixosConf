{ pkgs }:
let
  inherit (pkgs) lib;
  base = import "${pkgs.path}/nixos/lib/eval-config.nix" {
    inherit pkgs;
    system = pkgs.stdenv.hostPlatform.system;
    modules = [
      ../../../modules/storage/btrfs-maintenance
      ../../../modules/core/maintenance.nix
      {
        boot.loader.grub.devices = [ "nodev" ];
        fileSystems."/" = {
          device = "/dev/fixture";
          fsType = "btrfs";
        };
        services.btrfs.autoScrub = {
          enable = true;
          fileSystems = [ "/" ];
        };
        system.stateVersion = "26.05";
      }
    ];
  };
  accepted =
    module:
    (builtins.tryEval
      (base.extendModules { modules = [ module ]; }).config.system.build.toplevel.drvPath
    ).success;
  # The guard must be attached to the units autoScrub actually starts. A unit name that no longer
  # matches still evaluates and builds, but leaves the real scrub unguarded.
  inherit (base.config.systemd) units;
  scrubService = "btrfs-scrub@-.service";
  scrubTimer = "btrfs-scrub@-.timer";
in
assert builtins.elem scrubTimer base.config.systemd.targets.timers.wants;
assert units.${scrubService}.overrideStrategy == "asDropin";
assert units.${scrubTimer}.overrideStrategy == "asDropin";
assert lib.hasInfix "maintenance-guard.sh scrub " units.${scrubService}.text;
assert lib.hasInfix "AccuracySec=1min" units.${scrubTimer}.text;
assert lib.hasInfix "After=${scrubService}" units."nix-gc.service".text;
assert lib.hasInfix "peer=${scrubService} " (
  builtins.readFile ../../../modules/storage/btrfs-maintenance/guard.sh
);
assert accepted { };
assert !accepted { nix.gc.automatic = lib.mkForce false; };
assert !accepted { services.btrfs.autoScrub.enable = lib.mkForce false; };
assert !accepted { services.btrfs.autoScrub.fileSystems = lib.mkForce [ "/home" ]; };
pkgs.runCommand "check-btrfs-maintenance-config" { } ''
  echo "Btrfs maintenance configuration: unit wiring, one positive and three refusals passed"
  touch "$out"
''
