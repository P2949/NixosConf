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
      # -P: never put the working directory on sys.path, so a checkout-local module cannot shadow the
      # pinned implementation in the Nix store.
      exec ${pkgs.python3}/bin/python3 -P -m validation "$@"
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
          # The packaged validator and proton-lab wrappers must run the pinned implementation even when
          # the working directory holds modules of the same name (python -P drops it from sys.path).
          entry-point-isolation =
            let
              lab = pkgs.callPackage ../packages/proton/lab.nix {
                protonPackages = { };
                mesa = null;
                mesa32 = null;
                manifestOverride = pkgs.writeText "empty-manifest.json" "{}";
              };
            in
            pkgs.runCommand "check-entry-point-isolation" { } ''
              mkdir shadow && cd shadow
              for module in validation lab; do
                mkdir "$module"
                : > "$module/__init__.py"
                echo 'print("SHADOWED")' > "$module/__main__.py"
              done
              ${validationDriver}/bin/nixosconf-validation --help > validator.out
              ${lab}/bin/proton-lab --help > lab.out
              if grep -q SHADOWED validator.out lab.out; then
                echo "a working-directory module shadowed a packaged entry point" >&2
                exit 1
              fi
              grep -q "Canonical local validation" validator.out
              grep -q "Private, isolated Proton experiments" lab.out
              touch "$out"
            '';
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
          # The loader rejects unreachable or misclassified targets (domains, tiers, ordering,
          # expectation classes); importing the selector runs it on the shipped catalogue.
          pkgs.runCommand "check-validation-catalogue-integrity" { nativeBuildInputs = [ pkgs.python3 ]; } ''
            PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=${../scripts} python -P -c "import validation.selection"
            touch "$out"
          '';
      }
    ];

  inherit (validation) packages;
}
