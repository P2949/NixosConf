{ lib, ... }:

{
  # Impermanence's NixOS module imports the Home Manager support and turns
  # these declarations into system bind mounts before user activation/login.
  # Every entry is classified in docs/ephemeral-state-audit.md.
  home.persistence."/persist" = {
    hideMounts = true;

    directories = [
      # Authoritative user data; Downloads is deliberately retained.
      "Desktop"
      "Documents"
      "Downloads"
      "Development"
      "Music"
      "Pictures"
      "Public"
      "Templates"
      "Videos"
      "Unity user templates"
      "Unreal Projects"

      # Expensive, imperatively installed Unity editor versions.
      "Unity"

      # Cargo downloads are expensive regenerable caches. Only registry and git
      # are retained: credentials.toml, bin/ and advisory-dbs stay ephemeral.
      {
        directory = ".cargo/registry";
        mode = "0700";
      }
      {
        directory = ".cargo/git";
        mode = "0700";
      }

      # Studio owns the writable SDK; projects belong under Development/Android.
      "Android/Sdk"
      # Retain Gradle downloads and configuration until a real-workload audit
      # establishes safe disposable children.
      {
        directory = ".gradle";
        mode = "0700";
      }

      # Credentials, application identity and profiles.
      {
        directory = ".ssh";
        mode = "0700";
      }
      {
        directory = ".gnupg";
        mode = "0700";
      }
      {
        directory = ".pki";
        mode = "0700";
      }
      {
        directory = ".android";
        mode = "0700";
      }
      {
        directory = ".codex";
        mode = "0700";
      }
      # Claude Code login, settings and resumable sessions. cleanupPeriodDays
      # was 14 at acceptance; this mutable user setting is not Nix-owned.
      {
        directory = ".claude";
        mode = "0700";
      }
      ".plastic4"
      ".dotnet/corefx/cryptography"
      ".vscode"
      ".vscode-shared/sharedStorage"

      # Split stateful application children from declarative .config files.
      # Keep atomic application updates within one mounted directory. Known
      # cache children are instead bound to reset-root storage by the host.
      {
        directory = ".config/obs-studio";
        mode = "0700";
      }
      ".config/Code"
      # Versioned Android Studio settings; IDE caches remain under .cache.
      {
        directory = ".config/Google";
        mode = "0700";
      }
      ".config/git"
      # MO2-LINT settings and instance registry.
      ".config/mo2-lint"
      {
        directory = ".config/gh";
        mode = "0700";
      }
      {
        directory = ".config/zen";
        mode = "0700";
      }
      ".config/blender"
      ".config/btop"
      ".config/StardewValley"
      ".config/dconf"
      ".config/Thunar"
      ".config/pulse"
      ".config/unityhub"
      # User-requested editor layouts, search filters and overlay preferences.
      ".config/unity3d/Preferences"
      ".config/unity3d/Unity/config"
      ".config/unity3d/Unity/licenses"
      ".config/Unreal Engine"
      ".config/Epic"

      # .local is also split: no complete share/state container is persisted.
      ".local/share/kdenlive"
      # KAutoSaveFile recovery for unsaved Kdenlive projects.
      ".local/share/stalefiles/kdenlive"
      ".local/share/Steam"
      # MO2-LINT's installed NXM handler; .cache/mo2-lint stays ephemeral.
      ".local/share/mo2-lint"
      # Zed installed extensions, workspace database (project trust decisions) and
      # debug adapters, observed under a real Zed run. Settings stay read-only
      # Home Manager state; .config/zed is not persisted.
      {
        directory = ".local/share/zed";
        mode = "0700";
      }
      # Versioned Android Studio plugins and user data.
      {
        directory = ".local/share/Google";
        mode = "0700";
      }
      # Minecraft authentication, instances/worlds and expensive game data.
      # Audited cache/log children reset through ephemeral-directories.nix.
      {
        directory = ".local/share/PrismLauncher";
        mode = "0700";
      }
      {
        directory = ".local/share/keyrings";
        mode = "0700";
      }
      ".local/share/Trash"
      ".local/share/applications"
      ".local/share/icons/hicolor"
      ".local/share/gh"
      ".local/share/gvfs-metadata"
      ".local/share/unity3d"
      ".local/share/unityhub"
      ".local/state/gh"
      ".local/state/wireplumber"
      ".local/state/.copilot"
      ".local/state/zsh"
      {
        directory = ".local/state/fuzzel";
        mode = "0700";
      }
    ];

    files = [
      {
        file = ".config/kdenliverc";
        method = "symlink";
      }
      # Manual configuration and intentionally retained command history.
      ".zshrc"
      ".bash_history"
      ".histfile"
      ".zsh_history"
      ".pulse-cookie"
      # Claude Code global application and authentication state.
      ".claude.json"
      # MO2-LINT's imperatively installed Wine/Linux path helper.
      ".local/bin/wine2linux"
    ];
  };

  # KConfig cannot reliably create a missing target through a dangling link.
  # Preserve any existing settings while initializing a fresh installation.
  home.activation.kdenliveConfiguration = lib.hm.dag.entryAfter [ "writeBoundary" ] ''
    if [ ! -e "$HOME/.config/kdenliverc" ]; then
      run touch "$HOME/.config/kdenliverc"
    fi
  '';
}
