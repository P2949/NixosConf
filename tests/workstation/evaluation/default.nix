# Aggregate desktop evaluation check: every domain file asserts its slice of the evaluated
# configuration and returns true; `context.nix` holds the shared bindings.
{
  pkgs,
  pkgsUnstable,
  config,
  username,
}:
let
  ctx = import ./context.nix { inherit config username; };
  args = {
    inherit
      pkgs
      pkgsUnstable
      config
      username
      ctx
      ;
  };
in
assert import ./storage.nix args;
assert import ./desktop.nix args;
assert import ./gaming.nix args;
assert import ./stutter.nix args;
assert import ./development.nix args;
pkgs.runCommand "check-desktop-evaluation" { inherit (ctx) evaluation; } ''
  printf '%s\n' "$evaluation" > "$out"
''
