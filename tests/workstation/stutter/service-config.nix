# Stutter bounded service: immutable identity, default-off behaviour, host enablement, startup
# order and the persisted state marker. Evaluation only; nothing is built or activated.
{
  pkgs,
  username,
  desktopSystem,
}:
let
  inherit (pkgs) lib;
  workerUnit = "stutter-privileged-worker@.service";
  controllerUnit = "stutter-autotune-bounded@.service";
  settings = desktopSystem.config;
  with' = module: (desktopSystem.extendModules { modules = [ module ]; }).config;
  disabled = with' { services.stutterBounded.enable = lib.mkForce false; };
  badHash = with' { services.stutterBounded.binarySha256 = lib.mkForce "not-a-sha256"; };
  validationKernels =
    config:
    builtins.filter (lib.hasPrefix "stutter-kernel-") (builtins.attrNames config.specialisation);
  noValidationKernels = with' { stutterValidationKernels.enable = lib.mkForce false; };
  failing = config: builtins.filter (a: !a.assertion) config.assertions;
  units = settings.systemd.units;
  persisted = settings.environment.persistence."/persist".directories;
  stateDirectory =
    prefix:
    builtins.filter (entry: entry.directory == "/var/lib/stutter/${prefix}-${username}") persisted;
  tomlText = settings.environment.etc."stutter/autotune-bounded-${username}.toml".text;
  lines = unit: lib.splitString "\n" units.${unit}.text;
  # Every occurrence of a directive, so that an added or widened one fails as well as a lost one.
  directive = unit: name: builtins.filter (lib.hasPrefix "${name}=") (lines unit);
  # The directive names of the [Service] section, sorted, once for each time one appears.
  directiveNames =
    unit:
    lib.sort builtins.lessThan (
      lib.concatMap (
        line:
        let
          named = builtins.match "([A-Za-z-]+)=.*" line;
        in
        if named == null || builtins.elem (builtins.head named) unitSection then [ ] else named
      ) (lines unit)
    );
  unitSection = [
    "Description"
    "Before"
    "After"
    "Requires"
    "BindsTo"
    "WantedBy"
  ];
  hardening =
    unit: expected:
    lib.all (name: directive unit name == expected.${name}) (builtins.attrNames expected);
in
# Host enablement: the desktop opts in with a pinned 64-hex binary hash.
assert settings.services.stutterBounded.enable;
assert builtins.match "[0-9a-f]{64}" settings.services.stutterBounded.binarySha256 != null;
assert settings.services.stutterBounded.user == username;
# Immutable identity: units execute a store path and never a checkout or home directory.
assert
  builtins.match ".*ExecStart=/nix/store/[a-z0-9]+-stutter privileged-worker .*"
    units.${workerUnit}.text != null;
assert
  builtins.match ".*ExecStart=/nix/store/[a-z0-9]+-stutter autotune .*" units.${controllerUnit}.text
  != null;
assert builtins.match ".*/home/.*" units.${workerUnit}.text == null;
# Neither product unit is restarted by an activation.
assert lib.hasInfix "X-RestartIfChanged=false" units.${workerUnit}.text;
assert lib.hasInfix "X-RestartIfChanged=false" units.${controllerUnit}.text;
assert builtins.match ".*@(BINARY|SYSTEMCTL|CONFIG_DIR)@.*" units.${controllerUnit}.text == null;
# A product unit restarts itself only after it has failed, and restores before it can be started again.
assert hardening workerUnit {
  Restart = [ "Restart=on-failure" ];
  RestartSec = [ "RestartSec=1" ];
};
assert hardening controllerUnit {
  Restart = [ "Restart=on-failure" ];
  RestartSec = [ "RestartSec=5" ];
};
assert lib.any (lib.hasInfix "--recover-only") (directive workerUnit "ExecStopPost");
assert lib.any (lib.hasSuffix "daemon emergency-restore") (directive controllerUnit "ExecStopPost");
# The sandbox comes from the pinned template, so a new pin must not weaken it unnoticed.
assert hardening workerUnit {
  User = [ "User=root" ];
  NoNewPrivileges = [ "NoNewPrivileges=true" ];
  CapabilityBoundingSet = [
    "CapabilityBoundingSet=CAP_SYS_NICE CAP_SYS_PTRACE CAP_CHOWN CAP_DAC_OVERRIDE"
  ];
  AmbientCapabilities = [ ];
  ProtectSystem = [ "ProtectSystem=strict" ];
  ProtectHome = [ "ProtectHome=read-only" ];
  ReadWritePaths = [ "ReadWritePaths=/sys/fs/cgroup" ];
  RestrictAddressFamilies = [ "RestrictAddressFamilies=AF_UNIX" ];
  RestrictNamespaces = [ "RestrictNamespaces=true" ];
  RuntimeDirectory = [ "RuntimeDirectory=stutter-worker-%i" ];
  RuntimeDirectoryMode = [ "RuntimeDirectoryMode=0711" ];
};
assert hardening controllerUnit {
  User = [ "User=%i" ];
  NoNewPrivileges = [ "NoNewPrivileges=true" ];
  CapabilityBoundingSet = [
    "CapabilityBoundingSet=CAP_BPF CAP_PERFMON CAP_SYS_RESOURCE CAP_DAC_READ_SEARCH"
  ];
  AmbientCapabilities = [
    "AmbientCapabilities=CAP_BPF CAP_PERFMON CAP_SYS_RESOURCE CAP_DAC_READ_SEARCH"
  ];
  ProtectSystem = [ "ProtectSystem=strict" ];
  ProtectHome = [ "ProtectHome=read-only" ];
  RuntimeDirectory = [ "RuntimeDirectory=stutter-autotune-%i" ];
  RuntimeDirectoryMode = [ "RuntimeDirectoryMode=0700" ];
};
assert hardening workerUnit {
  StateDirectory = [ "StateDirectory=stutter/worker-%i" ];
  StateDirectoryMode = [ "StateDirectoryMode=0700" ];
  RuntimeDirectoryPreserve = [ "RuntimeDirectoryPreserve=restart" ];
  UMask = [ "UMask=0077" ];
  PrivateTmp = [ "PrivateTmp=true" ];
  ProtectKernelModules = [ "ProtectKernelModules=true" ];
  ProtectClock = [ "ProtectClock=true" ];
  ProtectHostname = [ "ProtectHostname=true" ];
  LockPersonality = [ "LockPersonality=true" ];
  SystemCallArchitectures = [ "SystemCallArchitectures=native" ];
  ExecStop = [ ];
};
assert hardening controllerUnit {
  StateDirectory = [ "StateDirectory=stutter/autotune-%i" ];
  StateDirectoryMode = [ "StateDirectoryMode=0700" ];
  LogsDirectory = [ "LogsDirectory=stutter-autotune-%i" ];
  LogsDirectoryMode = [ "LogsDirectoryMode=0700" ];
  Delegate = [ "Delegate=yes" ];
  UMask = [ "UMask=0077" ];
  PrivateTmp = [ "PrivateTmp=true" ];
  ReadWritePaths = [ "ReadWritePaths=\"/home/${username}/Development/StutterProtonStudies\"" ];
  ExecStop = [ ];
};
# Nothing beyond these: a directive a new template adds is noticed.
assert
  directiveNames workerUnit == [
    "CapabilityBoundingSet"
    "Environment"
    "Environment"
    "Environment"
    "ExecStart"
    "ExecStartPost"
    "ExecStopPost"
    "LockPersonality"
    "NoNewPrivileges"
    "PrivateTmp"
    "ProtectClock"
    "ProtectHome"
    "ProtectHostname"
    "ProtectKernelModules"
    "ProtectSystem"
    "ReadWritePaths"
    "Restart"
    "RestartSec"
    "RestrictAddressFamilies"
    "RestrictNamespaces"
    "RuntimeDirectory"
    "RuntimeDirectoryMode"
    "RuntimeDirectoryPreserve"
    "StateDirectory"
    "StateDirectoryMode"
    "SystemCallArchitectures"
    "Type"
    "UMask"
    "User"
    "X-RestartIfChanged"
  ];
assert
  directiveNames controllerUnit == [
    "AmbientCapabilities"
    "CapabilityBoundingSet"
    "Delegate"
    "Environment"
    "Environment"
    "Environment"
    "Environment"
    "ExecStart"
    "ExecStopPost"
    "LogsDirectory"
    "LogsDirectoryMode"
    "NoNewPrivileges"
    "PrivateTmp"
    "ProtectHome"
    "ProtectSystem"
    "ReadWritePaths"
    "Restart"
    "RestartSec"
    "RuntimeDirectory"
    "RuntimeDirectoryMode"
    "StateDirectory"
    "StateDirectoryMode"
    "Type"
    "UMask"
    "User"
    "X-RestartIfChanged"
  ];
# The controller is allowed exactly the risk it was qualified for.
assert lib.any
  (lib.hasSuffix " --mode apply-medium-risk --allow-medium-risk --auto-focus --focus-source heuristic --preset lightweight")
  (directive controllerUnit "ExecStart");
# Order: only the root worker starts with the system; it starts the controller after itself.
assert builtins.elem "stutter-privileged-worker@${username}.service"
  settings.systemd.targets.multi-user.wants;
assert
  !builtins.elem "stutter-autotune-bounded@${username}.service" settings.systemd.targets.multi-user.wants;
assert builtins.match ".*manage_privileged_worker = false.*" tomlText != null;
assert builtins.match ".*worker_only_mutation = true.*" tomlText != null;
# Default-off: disabling renders no units, no configuration and no startup entry.
assert !(disabled.systemd.units ? ${workerUnit});
assert !(disabled.systemd.units ? ${controllerUnit});
assert !(disabled.environment.etc ? "stutter/autotune-bounded-${username}.toml");
assert
  !builtins.elem "stutter-privileged-worker@${username}.service" disabled.systemd.targets.multi-user.wants;
# A malformed pin is rejected by an assertion rather than silently accepted.
assert failing settings == [ ];
assert lib.any (a: lib.hasInfix "binarySha256" a.message) (failing badHash);
# The validation kernel boot entries are opt-in: absent unless a host asks for them.
assert !desktopSystem.options.stutterValidationKernels.enable.default;
assert validationKernels settings != [ ];
assert validationKernels noValidationKernels == [ ];
# Persisted state marker: both privilege domains keep private recovery state.
assert builtins.length (stateDirectory "autotune") == 1;
assert (builtins.head (stateDirectory "autotune")).mode == "0700";
assert (builtins.head (stateDirectory "autotune")).user == username;
assert builtins.length (stateDirectory "worker") == 1;
assert (builtins.head (stateDirectory "worker")).mode == "0700";
pkgs.runCommand "check-stutter-service-config" { } ''
  touch "$out"
''
