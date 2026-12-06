# On-demand CommonMark reference for the repository's own NixOS options (`.#module-docs`).
# Add a root here when a module declares a new top-level custom option.
{ inputs, pkgs }:
let
  inherit (inputs.self.nixosConfigurations.desktop) options;
  inherit (pkgs) lib;
in
(pkgs.nixosOptionsDoc {
  options = {
    boot.ephemeralBtrfsRoot = options.boot.ephemeralBtrfsRoot;
    workstation = {
      activationSafety = options.workstation.activationSafety;
      ephemeralApplicationState = options.workstation.ephemeralApplicationState;
    };
    hardware = {
      commanderCore = options.hardware.commanderCore;
      intelPackagePower = options.hardware.intelPackagePower;
      lactPolicy = options.hardware.lactPolicy;
    };
    programs.gamemode.gpuProfile = options.programs.gamemode.gpuProfile;
    services.stutterBounded = options.services.stutterBounded;
  };
  transformOptions =
    option:
    option
    // {
      declarations = map (
        declaration:
        let
          path =
            lib.removePrefix "${inputs.self}/" (toString declaration)
            + lib.optionalString (builtins.pathExists "${declaration}/default.nix") "/default.nix";
        in
        {
          name = path;
          url = "https://github.com/P2949/NixosConf/blob/${inputs.self.rev or "main"}/${path}";
        }
      ) option.declarations;
    };
}).optionsCommonMark
