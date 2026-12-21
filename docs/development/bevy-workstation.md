# Bevy development workstation

The NixOS side provides only the editor and generic tools. The game repository
(`~/Development/Bevy/bevy-game`) is a separate flake with its own pins; it is **not** a flake
input here and the Bevy toolchain is not installed system-wide.

## Provided by this configuration

- Zed (`pkgsUnstable.zed-editor`) with a read-only declarative `settings.json`: AI disabled,
  telemetry off, no auto-update, `load_direnv = "shell_hook"`, extensions `nix`, `toml`, `wgsl-wesl`.
  Zed is not the default `EDITOR`.
- RenderDoc and Audacity (graphics-pinned stable set), plus the existing direnv/nix-direnv and VS Code.
- Persistence of `~/.cargo/registry` and `~/.cargo/git` (mode 0700) so crate downloads survive the
  ephemeral root. Credentials, `bin` and advisory databases are deliberately not kept.
  See `ephemeral-state-audit.md`.
- Persistence of `~/.local/share/zed` (mode 0700): extensions, workspace DB with trust decisions and
  debug adapters, observed in a real Zed run. Only `~/.config/zed/settings.json` is a read-only Home Manager store symlink; the rest of `~/.config/zed` (for example themes) is ephemeral and writable, and `~/.config/zed` as a whole is not persisted.

## Not provided here

Rust toolchain, Bevy system libraries, Vulkan tools/layers, GDB/CodeLLDB, cargo tools and the CI
cache all come from the game repository's `flake.nix` through direnv.

## Activation and rollback

Nothing is activated by building. When the owner chooses to activate:

1. Copy existing `~/.cargo/registry` and `~/.cargo/git` (if any) into `/persist/home/p2949/.cargo/`
   before the first boot on the new generation, or accept a one-time re-download.
2. Activate through the normal workflow. Roll back with the previous generation; the persisted
   directories are inert if the entries are removed.

Validation of this change: `tests/workstation/evaluation/development.nix` (assertions on Zed
settings, extensions, packages and the exact cargo persistence set).
