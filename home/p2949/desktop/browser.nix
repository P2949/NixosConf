{ inputs, ... }:

{
  imports = [ inputs.zen-browser.homeModules.twilight ];

  programs.zen-browser = {
    enable = true;
    setAsDefaultBrowser = false;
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
