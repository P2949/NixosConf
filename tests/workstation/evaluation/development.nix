# Development tooling state.
{
  pkgsUnstable,
  ctx,
  ...
}:
let
  inherit (ctx)
    homeConfig
    ;
in
assert builtins.elem pkgsUnstable.codex homeConfig.home.packages;
assert !(homeConfig.home.file ? ".codex/config.toml");
true
