# Desktop applications: browser, OBS, media tools, launcher state.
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
    homeConfig
    ;
in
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
assert
  config.home-manager.users.${username}.programs.fuzzel.settings.main.cache
  == "${config.home-manager.users.${username}.xdg.stateHome}/fuzzel/history";
true
