{ config, inputs, ... }:

{
  imports = [ inputs.zen-browser.homeModules.twilight ];

  programs.zen-browser = {
    enable = true;
    setAsDefaultBrowser = false;
    # Unreal Engine also uses ~/.zen, which makes Zen choose its legacy root.
    # Select the persistent XDG profile without changing Unreal's state.
    env.XRE_PROFILE_PATH = "${config.xdg.configHome}/zen/profile";
    policies = {
      DisableAppUpdate = true;
      DisableFirefoxStudies = true;
      DisableTelemetry = true;
      ExtensionSettings =
        builtins.mapAttrs
          (_: slug: {
            install_url = "https://addons.mozilla.org/firefox/downloads/latest/${slug}/latest.xpi";
            installation_mode = "force_installed";
          })
          {
            "uBlock0@raymondhill.net" = "ublock-origin";
            "addon@darkreader.org" = "darkreader";
            "firefox-extension@steamdb.info" = "steam-database";
            "@testpilot-containers" = "multi-account-containers";
            "sponsorBlocker@ajay.app" = "sponsorblock";
          };
    };
    extraPrefs = ''
      defaultPref("browser.contentblocking.category", "strict");
      defaultPref("privacy.globalprivacycontrol.enabled", true);
      defaultPref("dom.security.https_only_mode", true);
      defaultPref("browser.startup.page", 3);
      defaultPref("browser.tabs.unloadOnLowMemory", true);
    '';
  };
}
