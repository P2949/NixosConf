{ pkgs, pkgsUnstable, ... }:

# Zed is the Bevy editor only: no AI, no vim mode, no managed toolchains.
# Home Manager owns the generated (read-only) global settings.json; project
# settings live in the game repository's .zed/ directory and are writable
# there. VS Code, Vim, Codex and the shell workflow are not touched here
# (defaultEditor stays false so EDITOR/VISUAL are unchanged).
{
  programs.zed-editor = {
    enable = true;
    package = pkgsUnstable.zed-editor;
    defaultEditor = false;
    # Read-only generated settings.json (a symlink into the store), not an activation-merged
    # mutable copy: GUI settings changes are intentionally impossible; edit this file instead.
    mutableUserSettings = false;
    # Extension ids verified against zed-industries/extensions
    # (extensions/{nix,toml,wgsl-wesl}); Rust is built in. No Cargo.toml/RON
    # extension yet (deferred backlog).
    extensions = [
      "nix"
      "toml"
      "wgsl-wesl"
    ];
    userSettings = {
      vim_mode = false;
      disable_ai = true;
      # Use the project's direnv environment (nix-direnv) for LSP and tasks.
      load_direnv = "shell_hook";
      telemetry = {
        diagnostics = false;
        metrics = false;
      };
      auto_update = false;
      # rust-analyzer must come from the project's Nix shell on PATH. Zed 1.22 only gets that PATH
      # in a trusted workspace whose .envrc has been `direnv allow`ed; without the allow it
      # silently downloads a managed copy despite the setting below.
      lsp.rust-analyzer.binary.ignore_system_version = false;
    };
  };

  home.packages = [
    # GUI/CLI graphics debugging. The stable set supplies the host Vulkan
    # loader (1.4.341), so RenderDoc comes from the same package set.
    pkgs.renderdoc
    pkgs.audacity
  ];
}
