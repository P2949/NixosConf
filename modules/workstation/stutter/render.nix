# Pure rendering and path-safety helpers for the Stutter bounded service. Options, assertions and
# NixOS wiring stay in ./default.nix; nothing here reads `config` or declares an option.
{
  lib,
  cfg,
  upstream,
  binary,
  systemctl,
  journalctl,
  configDir,
}:
let
  campaignDir = "/var/lib/stutter/autotune-${cfg.user}/research-campaign";
  socketDir = "/run/stutter-autotune-${cfg.user}";
in
{
  inherit campaignDir;

  # The product's own unit template with its placeholders replaced by immutable store paths. The
  # research controller additionally gets one write path and the helper environment; the exactly-one
  # `ProtectHome=read-only` marker is asserted by the module before this is used.
  unit =
    name:
    let
      template = builtins.readFile "${upstream}/${name}";
      withResearch =
        if cfg.research.enable && name == "stutter-autotune-bounded@.service" then
          builtins.replaceStrings
            [ "ProtectHome=read-only" ]
            [
              "ProtectHome=read-only\nReadWritePaths=${builtins.toJSON cfg.research.studyDir}\nEnvironment=RUST_LOG=warn\nEnvironment=STUTTER_JOURNALCTL=${journalctl}"
            ]
            template
        else
          template;
    in
    builtins.replaceStrings
      [ "@BINARY@" "@SYSTEMCTL@" "@CONFIG_DIR@" "[Service]\n" ]
      [
        binary
        systemctl
        configDir
        # Activating a configuration must not restart a running experiment or its rollback. The
        # operator restarts these units after settlement, before attesting the running binary.
        "[Service]\nX-RestartIfChanged=false\n"
      ]
      withResearch;

  # Administrator configuration, the same file `stutter service install` would create.
  config = ''
    [autotune]
    worker_only_mutation = true
    manage_privileged_worker = false
    privileged_worker_socket = "/run/stutter-worker-${cfg.user}/worker.sock"
  ''
  + lib.optionalString cfg.research.enable ''
    research_socket_dir = ${builtins.toJSON socketDir}
    research_campaign_dir = ${builtins.toJSON campaignDir}
    research_study_dir = ${builtins.toJSON cfg.research.studyDir}
    research_steamapps_dir = ${builtins.toJSON cfg.research.steamappsDir}
    research_proton_manifest = ${builtins.toJSON cfg.research.protonManifest}
  ''
  + lib.optionalString (cfg.research.enable && cfg.research.liveLaunch) ''
    research_live_launch = true
  ''
  # The funnel is a separate, default-off switch beside live launch; without it every campaign runs
  # the flat schedule exactly as before.
  + lib.optionalString (cfg.research.enable && cfg.research.liveLaunch && cfg.research.childFunnel) ''
    research_child_funnel = true
  ''
  + lib.optionalString (cfg.research.enable && cfg.research.acceptNoPowerLimitNotice) ''
    research_accept_no_power_limit_notice = true
  ''
  + lib.optionalString (cfg.research.enable && cfg.research.studyRootFilesystem != null) ''
    research_study_root_filesystem = ${builtins.toJSON cfg.research.studyRootFilesystem}
  '';

  absoluteSafe =
    path:
    builtins.match "/[A-Za-z0-9_+./-]+" path != null
    && !(lib.hasInfix "//" path)
    && !(lib.hasInfix "/../" "${path}/")
    && !(lib.hasInfix "/./" "${path}/");

  overlaps =
    left: right:
    left == right
    || lib.hasPrefix "${lib.removeSuffix "/" left}/" right
    || lib.hasPrefix "${lib.removeSuffix "/" right}/" left;
}
