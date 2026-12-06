# Gaming and GPU: graphics stack, Proton tools, MO2, LACT policy and GameMode profile.
{
  pkgs,
  pkgsUnstable,
  config,
  username,
  ctx,
  ...
}:
let
  inherit (ctx)
    homePolicy
    homeDirectories
    gpuPolicy
    seed
    homeConfig
    ;
in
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
assert config.hardware.amdgpu.overdrive.enable;
assert config.services.lact.enable;
assert
  config.services.lact.package == import ../../../packages/lact { inherit (pkgsUnstable) lact; };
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
assert config.programs.gamemode.gpuProfile.enable;
assert pkgs.lib.hasSuffix "/bin/gamemode-gpu-profile start"
  config.programs.gamemode.settings.custom.start;
assert pkgs.lib.hasSuffix "/bin/gamemode-gpu-profile end"
  config.programs.gamemode.settings.custom.end;
true
