# Validation assembly: the local validator app plus the fast-check and integration-target sets.
{
  inputs,
  pkgs,
  pkgsUnstable,
  username,
  optimization,
}:
let
  validation = import ../tests {
    inherit
      inputs
      pkgs
      pkgsUnstable
      username
      ;
    desktopSystem = inputs.self.nixosConfigurations.desktop;
    repoSource = ../.;
  };

  # `//` silently overwrites on a name clash, so merging goes through this assertion.
  disjointUnion =
    what: sets:
    let
      names = builtins.concatMap builtins.attrNames sets;
      duplicates = builtins.filter (
        name: builtins.length (builtins.filter (n: n == name) names) > 1
      ) names;
    in
    assert
      duplicates == [ ]
      || throw "${what}: conflicting output names: ${builtins.concatStringsSep ", " duplicates}";
    builtins.foldl' (a: b: a // b) { } sets;

  validationDriver = pkgs.writeShellApplication {
    name = "nixosconf-validation";
    runtimeEnv.NIXOSCONF_VALIDATOR_REV = inputs.self.rev or "dirty";
    text = ''
      export PYTHONDONTWRITEBYTECODE=1
      export PYTHONPATH=${../scripts}
      exec ${pkgs.python3}/bin/python3 -m validation "$@"
    '';
  };
in
{
  inherit disjointUnion;

  app = {
    type = "app";
    program = "${validationDriver}/bin/nixosconf-validation";
  };

  checks = disjointUnion "checks" [
    validation.fastChecks
    optimization.fastChecks
    {
      # Evaluate explicit integration targets without building their dependencies.
      integration-evaluation =
        let
          targets = disjointUnion "integration targets" [
            validation.packages
            optimization.integrationChecks
          ];
          paths = builtins.mapAttrs (_: target: builtins.unsafeDiscardStringContext target.drvPath) targets;
        in
        pkgs.runCommand "check-integration-evaluation" { evaluatedTargets = builtins.toJSON paths; } ''
          printf '%s\n' "$evaluatedTargets" > "$out"
        '';
    }
  ];

  inherit (validation) packages;
}
