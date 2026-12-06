# Stutter: recovery state, bounded production service and the persistent validation runner contract.
{
  pkgs,
  config,
  username,
  ctx,
  ...
}:
let
  inherit (ctx)
    systemPolicy
    runnerUnit
    resumeUnit
    validationMarker
    validationKernelVersions
    ;
in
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
true
