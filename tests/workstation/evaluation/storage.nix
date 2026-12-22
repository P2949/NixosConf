# Storage and retained state: topology, recovery authority, persistence allow-lists, persistent journal.
{
  pkgs,
  config,
  username,
  ctx,
  ...
}:
let
  inherit (ctx)
    homePolicy
    homeDirectories
    systemDirectories
    systemFiles
    topologyValid
    ;
in
assert topologyValid;
assert builtins.elem "Development" homeDirectories;
assert builtins.elem ".local/share/Steam" homeDirectories;
# Steam's appcache holds the offline-start package/app info; only its regenerable children reset.
assert
  let
    steamReset = builtins.concatLists (
      map (entry: entry.children) (
        builtins.filter (entry: entry.parent == ".local/share/Steam") (
          import ../../../home/p2949/persistence/ephemeral-directories.nix
        )
      )
    );
  in
  !(builtins.elem "appcache" steamReset) && builtins.elem "appcache/httpcache" steamReset;
# Intentional workstation recovery authority must survive generic hardening.
assert builtins.elem username config.nix.settings.trusted-users;
assert builtins.any (
  rule:
  builtins.elem username rule.users
  && builtins.any (
    command: command.command == "ALL" && builtins.elem "NOPASSWD" command.options
  ) rule.commands
) config.security.sudo.extraRules;
assert !(builtins.elem "/etc/lact" systemDirectories);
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
assert builtins.elem "/var/lib/systemd/random-seed" systemFiles;
assert !(builtins.elem ".local/share" homeDirectories);
assert config.services.journald.settings.Journal.Storage == "persistent";
assert builtins.elem "/var/log/journal" systemDirectories;
true
