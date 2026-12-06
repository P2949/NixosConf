# Validation assembly: the local validator app plus the fast-check and integration-target sets.
{
  inputs,
  pkgs,
  pkgsUnstable,
  username,
  optimization,
  packageNames,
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

  catalogue = builtins.fromJSON (builtins.readFile ../scripts/validation/catalogue.json);

  integrationTargets = disjointUnion "integration targets" [
    validation.packages
    optimization.integrationChecks
  ];

  # VAL001: the catalogue and the flake outputs must describe exactly the same targets.
  # Only attribute names are forced; no target is evaluated or built.
  catalogueIntegrity =
    { checkNames, packageNames }:
    let
      inherit (pkgs) lib;
      isCheck = target: target.kind == "check";
      outputName =
        target: lib.removePrefix (if isCheck target then "checks." else "packages.") target.output;
      declared =
        wantCheck: map outputName (builtins.filter (t: isCheck t == wantCheck) catalogue.targets);
      problems =
        map (n: "VAL001 catalogued check missing from flake: " + n) (
          lib.subtractLists checkNames (declared true)
        )
        ++ map (n: "VAL001 uncatalogued flake check: " + n) (lib.subtractLists (declared true) checkNames)
        ++ map (n: "VAL001 catalogued package missing from flake: " + n) (
          lib.subtractLists packageNames (declared false)
        )
        ++ map (n: "VAL001 uncatalogued flake package: " + n) (
          lib.subtractLists (declared false) packageNames
        )
        ++ map (t: "VAL001 misclassified target (fast tier is checks only): " + t.id) (
          builtins.filter (t: (t.tier == "fast") != isCheck t) catalogue.targets
        );
    in
    assert problems == [ ] || throw (builtins.concatStringsSep "\n" problems);
    true;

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

  checks =
    let
      baseChecks = disjointUnion "checks" [
        validation.fastChecks
        optimization.fastChecks
        {
          # Evaluate explicit integration targets without building their dependencies.
          integration-evaluation =
            let
              paths = builtins.mapAttrs (
                _: target: builtins.unsafeDiscardStringContext target.drvPath
              ) integrationTargets;
            in
            pkgs.runCommand "check-integration-evaluation" { evaluatedTargets = builtins.toJSON paths; } ''
              printf '%s\n' "$evaluatedTargets" > "$out"
            '';
        }
      ];
    in
    disjointUnion "checks" [
      baseChecks
      {
        validation-catalogue-integrity =
          assert catalogueIntegrity {
            checkNames = builtins.attrNames baseChecks ++ [ "validation-catalogue-integrity" ];
            inherit packageNames;
          };
          pkgs.runCommand "check-validation-catalogue-integrity" { } ''
            touch "$out"
          '';
      }
    ];

  inherit (validation) packages;
}
