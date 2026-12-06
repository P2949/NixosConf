# Shared bindings for the desktop evaluation assertions; domain files hold the assertions.
{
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
{
  inherit
    homePolicy
    systemPolicy
    homeDirectories
    systemDirectories
    gpuPolicy
    seed
    systemFiles
    homeConfig
    runnerUnit
    resumeUnit
    validationMarker
    topologyValid
    validationKernelVersions
    evaluation
    ;
}
