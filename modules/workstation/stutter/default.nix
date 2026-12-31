{
  config,
  lib,
  pkgs,
  username,
  inputs,
  ...
}:

# Production integration of Stutter's bounded always-on service: a monitored-user controller and
# a separate root worker, exactly the product's own units. Opt-in, because the validation runner
# installs transient units with the same names under /run and a unit in /etc would take
# precedence over them; enable this once campaigns that install their own units are finished.
#
# Trust boundary: the root worker may only execute an immutable, root-owned binary. The binary is
# pinned by the SHA-256 of the file and referenced as a Nix store path, so a writable checkout can
# never become root code. Its libraries must be immutable too: the build refuses a library search
# path outside the store and records the loader libraries as references, so they are kept by every
# generation that runs it. State persists through hosts/desktop/persistence.nix.
let
  cfg = config.services.stutterBounded;
  upstream = "${inputs.stutter}/packaging/systemd";
  # The release binary is linked in the Stutter development shell, against the nixpkgs revision
  # that source locks, not this system's.
  buildPkgs =
    import
      (builtins.fetchTree (builtins.fromJSON (builtins.readFile "${inputs.stutter}/flake.lock"))
        .nodes.nixpkgs.locked).outPath
      { inherit (pkgs.stdenv.hostPlatform) system; };
  binary =
    pkgs.runCommand "stutter"
      {
        nativeBuildInputs = [ pkgs.patchelf ];
        loaderLibraries = [
          buildPkgs.glibc
          (lib.getLib buildPkgs.stdenv.cc.cc)
        ];
      }
      ''
        # Only declared inputs exist in the build sandbox, so this also proves each is recorded.
        interpreter="$(patchelf --print-interpreter ${pinned})"
        search="$(patchelf --print-rpath ${pinned})"
        # Word splitting drops empty entries, which the loader reads as the current directory.
        case "$search" in
          :*|*:|*::*) echo "stutter binary searches the current directory" >&2; exit 1 ;;
        esac
        IFS=:
        for entry in $search "$(dirname "$interpreter")"; do
          case "$entry" in
            /nix/store/*/..*) echo "stutter binary searches $entry" >&2; exit 1 ;;
            /nix/store/*) test -d "$entry" || { echo "undeclared library directory $entry" >&2; exit 1; } ;;
            *) echo "stutter binary searches $entry, outside the store: not safe to run as root" >&2; exit 1 ;;
          esac
        done
        install -m 0555 ${pinned} "$out"
      '';
  pinned = pkgs.requireFile {
    name = "stutter";
    sha256 = cfg.binarySha256;
    message = ''
      Add the release binary of the pinned Stutter source to the store first:
        nix-store --add-fixed sha256 /path/to/stutter/target/release/stutter   (built with: cargo build --release -p stutter --features wayland-probe)
      and set services.stutterBounded.binarySha256 to the hash of that file (nix hash file --type sha256 --base16).
    '';
  };
  configDir = "/etc/stutter";
  # Immutable and exact: names the pinned binary by store path, so it is only built and registered
  # for a configuration that explicitly enables live launch.
  dispatcher = pkgs.callPackage ../../../packages/proton/dispatcher.nix { } {
    stutterBinary = "${binary}";
    studyDir = cfg.research.studyDir;
  };
  rendered = import ./render.nix {
    inherit lib cfg;
    upstream = "${upstream}";
    binary = "${binary}";
    systemctl = "${config.systemd.package}/bin/systemctl";
    journalctl = "${config.systemd.package}/bin/journalctl";
    inherit configDir;
  };
  inherit (rendered)
    campaignDir
    absoluteSafe
    overlaps
    ;
in
{
  options.services.stutterBounded = {
    enable = lib.mkEnableOption "the packaged Stutter bounded always-on service (controller plus root worker)";
    binarySha256 = lib.mkOption {
      type = lib.types.str;
      default = "";
      description = "SHA-256 (base16) of the release `stutter` binary added to the Nix store.";
    };
    user = lib.mkOption {
      type = lib.types.str;
      default = username;
      description = "The monitored desktop account the controller runs as.";
    };
    research = {
      enable = lib.mkEnableOption "the separately authorized Stutter research control";
      steamappsDir = lib.mkOption {
        type = lib.types.str;
        default = "/home/${cfg.user}/.local/share/Steam/steamapps";
        description = "Canonical Steam library directory used for read-only inventory.";
      };
      protonManifest = lib.mkOption {
        type = lib.types.str;
        default = toString inputs.self.packages.${pkgs.stdenv.hostPlatform.system}.proton-lab.manifest;
        description = "Absolute immutable proton-lab manifest path from this configuration.";
      };
      studyDir = lib.mkOption {
        type = lib.types.str;
        default = "/home/${cfg.user}/Development/StutterProtonStudies";
        description = "Existing private, persistent directory for research evidence.";
      };
      liveLaunch = lib.mkEnableOption "the composed research launch host (off by default; a campaign still needs its own consented intent, lease and safe window)";
      childFunnel = lib.mkEnableOption "the child-study funnel (screen, pilot, confirmation, action and feature studies) in the resident controller (off by default; requires liveLaunch, and every study still needs its own consented intent, lease and safe window)";
      acceptNoPowerLimitNotice = lib.mkEnableOption "reading a window with no new power-limit notification as not power-limited. A proxy the owner elects: a limit already in force raises no notification";
      studyRootFilesystem = lib.mkOption {
        type = lib.types.nullOr (lib.types.strMatching "[0-9a-f]{1,16}");
        default = null;
        description = "The owner's statement, in hex, of which filesystem holds the genuine study root. Only needed to retire a campaign that recorded none.";
      };
    };
  };

  config = lib.mkIf cfg.enable {
    assertions = [
      {
        assertion = builtins.match "[0-9a-f]{64}" cfg.binarySha256 != null;
        message = "services.stutterBounded.binarySha256 must be the 64 hex digit SHA-256 of the pinned binary";
      }
      {
        assertion =
          !cfg.research.enable
          || (
            absoluteSafe cfg.research.steamappsDir
            && lib.hasPrefix "/nix/store/" cfg.research.protonManifest
            && absoluteSafe cfg.research.protonManifest
            && lib.hasPrefix "/home/${cfg.user}/Development/" cfg.research.studyDir
            && absoluteSafe cfg.research.studyDir
            && !(overlaps cfg.research.studyDir cfg.research.steamappsDir)
          );
        message = "Stutter research requires absolute, confined study and Steam paths and an immutable Proton manifest";
      }
      {
        assertion =
          !cfg.research.enable
          ||
            builtins.length (
              lib.splitString "ProtectHome=read-only" (
                builtins.readFile "${upstream}/stutter-autotune-bounded@.service"
              )
            ) == 2;
        message = "Stutter research requires the expected controller home sandbox in the pinned unit template";
      }
      {
        assertion = !cfg.research.liveLaunch || cfg.research.enable;
        message = "services.stutterBounded.research.liveLaunch requires services.stutterBounded.research.enable";
      }
      {
        assertion = !cfg.research.childFunnel || cfg.research.liveLaunch;
        message = "services.stutterBounded.research.childFunnel requires services.stutterBounded.research.liveLaunch";
      }
    ];

    # The product's own unit templates, rendered with the immutable binary, never reimplemented here.
    systemd.units."stutter-privileged-worker@.service".text =
      rendered.unit "stutter-privileged-worker@.service";
    systemd.units."stutter-autotune-bounded@.service".text =
      rendered.unit "stutter-autotune-bounded@.service";

    # Administrator configuration, the same file `stutter service install` would create.
    environment.etc."stutter/autotune-bounded-${cfg.user}.toml".text = rendered.config;

    systemd.tmpfiles.rules = lib.optional cfg.research.enable "d ${campaignDir} 0700 ${cfg.user} users -";

    # The immutable dispatcher stays in the system closure and is referenced from /etc, without
    # touching Steam's package set (which would also restart polkit and reload dbus). It is placed in
    # Steam's tool directory only by a verified, reversible operational step, and it only runs when a
    # game selects it and a campaign has armed a dispatch context.
    environment.etc."stutter/research-dispatcher" =
      lib.mkIf (cfg.research.enable && cfg.research.liveLaunch)
        {
          source = dispatcher.steamcompattool;
        };

    # Research diagnosis confines its competing work with AllowedCPUs on a user unit, which has an effect only when
    # the user manager is given the cpuset controller. It applies from the next start of the user manager.
    systemd.services."user@" = lib.mkIf cfg.research.enable {
      serviceConfig.Delegate = "cpu cpuset io memory pids";
    };

    # Start with the system; the worker starts the controller after itself.
    systemd.targets.multi-user.wants = [ "stutter-privileged-worker@${cfg.user}.service" ];
  };
}
