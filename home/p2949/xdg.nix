{ config, ... }:

{
  home.sessionVariables.BROWSER = "zen-twilight";

  xdg = {
    enable = true;

    # Reconstruct the observed MIME association instead of bind-mounting a
    # mutable file that GIO needs to replace atomically.
    mimeApps = {
      enable = true;
      associations.added."text/markdown" = [ "code.desktop" ];
      defaultApplications = {
        "x-scheme-handler/http" = [ "zen-twilight.desktop" ];
        "x-scheme-handler/https" = [ "zen-twilight.desktop" ];
        "text/html" = [ "zen-twilight.desktop" ];
        "application/xhtml+xml" = [ "zen-twilight.desktop" ];
        "x-scheme-handler/nxm" = [ "mo2lint_nxm-handler.desktop" ];
      };
    };

    userDirs = {
      enable = true;
      createDirectories = true;

      desktop = "${config.home.homeDirectory}/Desktop";
      documents = "${config.home.homeDirectory}/Documents";
      download = "${config.home.homeDirectory}/Downloads";
      music = "${config.home.homeDirectory}/Music";
      pictures = "${config.home.homeDirectory}/Pictures";

      # Keep the existing development tree instead of introducing ~/Projects.
      projects = "${config.home.homeDirectory}/Development";

      publicShare = "${config.home.homeDirectory}/Public";
      templates = "${config.home.homeDirectory}/Templates";
      videos = "${config.home.homeDirectory}/Videos";
    };
  };
}
