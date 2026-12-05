{
  pkgs,
  pkgsUnstable,
  config,
  username,
}:

let
  homePolicy = config.home-manager.users.${username}.home.persistence."/persist";
  systemPolicy = config.environment.persistence."/persist";
  homeDirectories = map (entry: entry.directory) homePolicy.directories;
  systemDirectories = map (entry: entry.directory) systemPolicy.directories;
  gpuPolicy = builtins.readFile config.hardware.lactPolicy.source;
  seed = config.systemd.services.gpu-lact-config-seed;
  systemFiles = map (entry: entry.file) systemPolicy.files;
  homeConfig = config.home-manager.users.${username};
  runnerUnit = config.systemd.services.stutter-validation-runner;
  resumeUnit = config.systemd.services.stutter-validation-resume;
  validationMarker =
    builtins.fromJSON
      config.environment.etc."stutter-validation/persistent-runner-v1.json".text;
  topologyValid =
    !(config.fileSystems ? "/home")
    && !(config.fileSystems ? "/var")
    && config.fileSystems."/persist".neededForBoot
    && config.boot.ephemeralBtrfsRoot.enable
    && !config.specialisation.persistent-root.configuration.boot.ephemeralBtrfsRoot.enable;
  validationKernels = config.specialisation;
  validationKernelVersions = [
    config.boot.kernelPackages.kernel.modDirVersion
    validationKernels.stutter-kernel-6-12.configuration.boot.kernelPackages.kernel.modDirVersion
    validationKernels.stutter-kernel-7-2.configuration.boot.kernelPackages.kernel.modDirVersion
  ];
  # Force toplevel evaluation (including NixOS assertions) for both boot
  # policies. Discard the string context so CI does not build either closure.
  evaluation = builtins.unsafeDiscardStringContext (
    builtins.toJSON {
      desktop = config.system.build.toplevel.drvPath;
      persistentRoot = config.specialisation.persistent-root.configuration.system.build.toplevel.drvPath;
      stutterKernel612 =
        validationKernels.stutter-kernel-6-12.configuration.system.build.toplevel.drvPath;
      stutterKernel72 = validationKernels.stutter-kernel-7-2.configuration.system.build.toplevel.drvPath;
      stateVersion = config.system.stateVersion;
    }
  );
in
assert topologyValid;
assert homeConfig.programs.obs-studio.enable;
assert homeConfig.programs.zen-browser.enable;
assert !homeConfig.programs.zen-browser.setAsDefaultBrowser;
assert homeConfig.programs.zen-browser.profiles == { };
assert !config.programs.firefox.enable;
assert
  homeConfig.programs.zen-browser.policies.Preferences."browser.contentblocking.category".Value
  == "strict";
assert homeConfig.programs.zen-browser.policies.Preferences."dom.security.https_only_mode".Value;
assert homeConfig.home.sessionVariables.BROWSER == "zen-twilight";
assert homeConfig.xdg.mimeApps.associations.added."text/markdown" == [ "code.desktop" ];
assert pkgs.lib.all
  (mime: homeConfig.xdg.mimeApps.defaultApplications.${mime} == [ "zen-twilight.desktop" ])
  [
    "x-scheme-handler/http"
    "x-scheme-handler/https"
    "text/html"
    "application/xhtml+xml"
  ];
assert
  homeConfig.programs.zen-browser.env.XRE_PROFILE_PATH == "/home/${username}/.config/zen/profile";
assert homeConfig.programs.obs-studio.plugins == [ ];
assert builtins.all (package: builtins.elem package homeConfig.home.packages) [
  pkgs.kdePackages.kdenlive
  pkgs.ffmpeg-full
  pkgs.libva-utils
];
assert builtins.all (path: builtins.elem path homeDirectories) [
  ".config/obs-studio"
  ".local/share/kdenlive"
  ".local/share/stalefiles/kdenlive"
];
assert builtins.any (
  entry: entry.file == ".config/kdenliverc" && entry.method == "symlink"
) homePolicy.files;
assert builtins.elem "Development" homeDirectories;
assert builtins.elem ".local/share/Steam" homeDirectories;
assert builtins.all (path: builtins.elem path homeDirectories) [
  ".config/mo2-lint"
  ".local/share/mo2-lint"
];
assert builtins.any (entry: entry.file == ".local/bin/wine2linux") homePolicy.files;
assert !(builtins.elem ".cache/mo2-lint" homeDirectories);
assert
  config.home-manager.users.${username}.xdg.mimeApps.defaultApplications."x-scheme-handler/nxm" == [
    "mo2lint_nxm-handler.desktop"
  ];
assert config.hardware.graphics.package.version == "26.2.6";
assert config.hardware.graphics.package32.version == "26.2.6";
assert config.hardware.graphics.enable32Bit;
assert builtins.length config.programs.steam.extraCompatPackages == 4;
assert builtins.all (
  tool: tool ? steamcompattool && tool.steamcompattool != tool.out
) config.programs.steam.extraCompatPackages;
assert
  builtins.length (
    pkgs.lib.unique (map (tool: tool.provenance.id) config.programs.steam.extraCompatPackages)
  ) == 4;
assert
  builtins.length (
    pkgs.lib.unique (map (tool: tool.provenance.displayName) config.programs.steam.extraCompatPackages)
  ) == 4;
assert builtins.any (
  tool: tool.provenance.id == "proton-em-11" && pkgs.lib.hasPrefix "11." tool.version
) config.programs.steam.extraCompatPackages;
assert builtins.all
  (
    variables:
    builtins.all (name: !(builtins.hasAttr name variables)) [
      "PROTON_ENABLE_WAYLAND"
      "PROTON_USE_WAYLAND"
      "PROTON_ENABLE_HDR"
      "PROTON_FORCE_HDR"
      "DXVK_HDR"
      "WINE_FULLSCREEN_FSR"
      "PROTON_DXVK_LOWLATENCY"
      "MLFG_UPGRADE"
    ]
  )
  [
    config.environment.variables
    config.environment.sessionVariables
    homeConfig.home.sessionVariables
  ];
# Intentional workstation recovery authority must survive generic hardening.
assert builtins.elem username config.nix.settings.trusted-users;
assert builtins.any (
  rule:
  builtins.elem username rule.users
  && builtins.any (
    command: command.command == "ALL" && builtins.elem "NOPASSWD" command.options
  ) rule.commands
) config.security.sudo.extraRules;
# Product recovery state is independent of the validation runner and persists for both
# privilege domains. The host does not define the product units or its operation policy.
assert builtins.all
  (
    directory:
    builtins.any (entry: entry.directory == directory && entry.mode == "0700") systemPolicy.directories
  )
  [
    "/var/lib/stutter/autotune-${username}"
    "/var/lib/stutter/worker-${username}"
  ];
assert
  (builtins.head (
    builtins.filter (
      entry: entry.directory == "/var/lib/stutter/autotune-${username}"
    ) systemPolicy.directories
  )).user == username;
assert !(config.systemd.services ? "stutter-autotune-bounded");
# Stutter's production bounded service: the product's own templates rendered with an immutable
# store binary, never a path into a writable checkout, started with the system.
assert config.services.stutterBounded.enable;
assert
  builtins.match ".*ExecStart=/nix/store/[a-z0-9]+-stutter privileged-worker .*"
    config.systemd.units."stutter-privileged-worker@.service".text != null;
assert
  builtins.match ".*ExecStart=/nix/store/[a-z0-9]+-stutter autotune .*--mode apply-medium-risk.*"
    config.systemd.units."stutter-autotune-bounded@.service".text != null;
assert
  builtins.match ".*/home/.*" config.systemd.units."stutter-privileged-worker@.service".text == null;
assert builtins.elem "stutter-privileged-worker@${username}.service"
  config.systemd.targets.multi-user.wants;
assert
  builtins.match ".*worker_only_mutation = true.*"
    config.environment.etc."stutter/autotune-bounded-${username}.toml".text != null;
# Stutter's persistent autonomous multi-kernel validation (contract persistent-runner-v1).
assert builtins.elem "/var/lib/stutter-validation" (
  map (entry: entry.directory) systemPolicy.directories
);
assert
  (builtins.head (
    builtins.filter (entry: entry.directory == "/var/lib/stutter-validation") systemPolicy.directories
  )).mode == "0700";
assert
  runnerUnit.serviceConfig.ExecStart
  == "/var/lib/stutter-validation/bin/stutter-validation-runner serve --authorization /var/lib/stutter-validation/current/authorization.json --state-dir /var/lib/stutter-validation/current";
assert
  resumeUnit.serviceConfig.ExecStart
  == "/var/lib/stutter-validation/bin/stutter-validation-runner resume --all --wait-for-runner 120";
assert builtins.elem "stutter-validation-runner.service" resumeUnit.after;
assert builtins.elem "stutter-validation-runner.service" resumeUnit.requires;
assert resumeUnit.serviceConfig.KillMode == "process";
assert validationMarker.contract_version == 1;
assert validationMarker.state_root == "/var/lib/stutter-validation";
assert
  validationMarker.services == [
    "stutter-validation-runner.service"
    "stutter-validation-resume.service"
  ];
assert validationMarker.repository == "${config.users.users.${username}.home}/Development/stutter";
assert pkgs.lib.length (pkgs.lib.unique validationKernelVersions) == 3;
assert config.hardware.amdgpu.overdrive.enable;
assert config.services.lact.enable;
assert config.services.lact.package == import ../../packages/lact { inherit (pkgsUnstable) lact; };
assert config.hardware.lactPolicy.enable;
assert config.services.lact.settings == { };
assert seed.serviceConfig.Type == "oneshot" && seed.serviceConfig.RemainAfterExit;
assert builtins.elem "lactd.service" seed.before;
assert builtins.elem "lactd.service" seed.requiredBy;
assert builtins.elem "gpu-lact-config-seed.service" config.systemd.services.lactd.requires;
assert builtins.elem config.hardware.lactPolicy.source seed.restartTriggers;
assert builtins.elem config.hardware.lactPolicy.source
  config.systemd.services.lactd.restartTriggers;
assert pkgs.lib.hasInfix "current_profile: Daily\n" gpuPolicy;
assert pkgs.lib.hasInfix "auto_switch_profiles: false\n" gpuPolicy;
assert pkgs.lib.hasInfix "  Stock:\n" gpuPolicy;
assert pkgs.lib.hasInfix "  Daily:\n" gpuPolicy;
assert pkgs.lib.hasInfix "  Gaming:\n" gpuPolicy;
assert !(builtins.elem "/etc/lact" systemDirectories);
assert config.programs.gamemode.gpuProfile.enable;
assert pkgs.lib.hasSuffix "/bin/gamemode-gpu-profile start"
  config.programs.gamemode.settings.custom.start;
assert pkgs.lib.hasSuffix "/bin/gamemode-gpu-profile end"
  config.programs.gamemode.settings.custom.end;
assert pkgs.lib.all (path: !(builtins.elem path homeDirectories)) [
  ".config"
  ".local"
  ".cache"
];
assert pkgs.lib.all (path: builtins.elem path homeDirectories) [
  "Documents"
  "Development"
  ".codex"
  ".ssh"
  ".config/zen"
  ".local/state/fuzzel"
];
assert builtins.any (
  entry: entry.directory == ".config/zen" && entry.mode == "0700"
) homePolicy.directories;
# Unreal's ZenServer owns ~/.zen; neither it nor the retired Firefox profile is browser state.
assert pkgs.lib.all (path: !(builtins.elem path homeDirectories)) [
  ".zen"
  ".mozilla"
  ".config/mozilla"
];
assert
  config.home-manager.users.${username}.programs.fuzzel.settings.main.cache
  == "${config.home-manager.users.${username}.xdg.stateHome}/fuzzel/history";
assert builtins.elem "/var/lib/systemd/random-seed" systemFiles;
assert !(builtins.elem ".local/share" homeDirectories);
assert builtins.elem pkgsUnstable.codex homeConfig.home.packages;
assert !(homeConfig.home.file ? ".codex/config.toml");
assert config.services.journald.storage == "volatile";
pkgs.runCommand "check-desktop-evaluation"
  {
    inherit evaluation;
  }
  ''
    printf '%s\n' "$evaluation" > "$out"
  ''
