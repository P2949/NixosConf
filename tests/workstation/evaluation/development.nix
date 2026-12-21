# Development tooling state.
{
  pkgs,
  pkgsUnstable,
  ctx,
  ...
}:
let
  inherit (ctx)
    homeConfig
    homePolicy
    homeDirectories
    ;
  zed = homeConfig.programs.zed-editor;
  hasPackage =
    name:
    builtins.any (
      package: (package.pname or (pkgs.lib.getName package)) == name
    ) homeConfig.home.packages;
  cargoEntries = builtins.filter (
    entry: pkgs.lib.hasPrefix ".cargo" entry.directory
  ) homePolicy.directories;
in
assert builtins.elem pkgsUnstable.codex homeConfig.home.packages;
assert !(homeConfig.home.file ? ".codex/config.toml");

# Bevy editor: Zed from the existing unstable set, AI off, standard keys, direnv shell hook.
assert zed.enable;
assert zed.package == pkgsUnstable.zed-editor;
assert zed.userSettings.disable_ai;
assert !zed.userSettings.vim_mode;
assert zed.userSettings.load_direnv == "shell_hook";
assert zed.userSettings.telemetry.diagnostics == false;
assert zed.userSettings.telemetry.metrics == false;
assert zed.userSettings.auto_update == false;
assert
  zed.extensions == [
    "nix"
    "toml"
    "wgsl-wesl"
  ];
# Zed must not displace the existing editor workflow.
assert !zed.defaultEditor;
assert !zed.mutableUserSettings;
assert homeConfig.xdg.configFile ? "zed/settings.json";
assert
  !(homeConfig.home.sessionVariables ? EDITOR)
  || !pkgs.lib.hasInfix "zed" homeConfig.home.sessionVariables.EDITOR;
assert hasPackage "vscode";
assert homeConfig.programs.direnv.enable && homeConfig.programs.direnv.nix-direnv.enable;
assert hasPackage "renderdoc";
assert hasPackage "audacity";

# Cargo persistence is exactly registry + git (private); never the whole ~/.cargo, and
# Home Manager's read-only Zed settings.json is never shadowed by a writable mount.
assert
  builtins.sort builtins.lessThan (map (entry: entry.directory) cargoEntries) == [
    ".cargo/git"
    ".cargo/registry"
  ];
assert builtins.all (entry: entry.mode == "0700") cargoEntries;
assert !(builtins.elem ".cargo" homeDirectories);
assert !(builtins.elem ".config/zed" homeDirectories);
assert builtins.any (
  entry: entry.directory == ".local/share/zed" && entry.mode == "0700"
) homePolicy.directories;
assert !(builtins.any (entry: pkgs.lib.hasPrefix ".config/zed" entry.file) homePolicy.files);
true
