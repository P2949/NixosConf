{
  description = "Main desktop workstation";

  inputs = {
    nixpkgs.url = "github:NixOS/nixpkgs/nixos-26.05";

    # Graphics-only package set; the operating system and other packages stay pinned.
    nixpkgs-mesa.url = "github:NixOS/nixpkgs/3d35ed46b5d9edd6d082d4548d8c738aae9b632a";

    nixpkgs-unstable.url = "github:NixOS/nixpkgs/nixos-unstable";

    home-manager = {
      url = "github:nix-community/home-manager/release-26.05";
      inputs.nixpkgs.follows = "nixpkgs";
    };

    zen-browser = {
      url = "github:0xc000022070/zen-browser-flake/abbd61739b1d73fe0c2c4413143efb9ccafea59e";
      inputs.home-manager.follows = "home-manager";
    };

    disko.url = "github:nix-community/disko";
    disko.inputs.nixpkgs.follows = "nixpkgs";

    nix-minecraft = {
      url = "github:Infinidoge/nix-minecraft";
      inputs.nixpkgs.follows = "nixpkgs";
    };

    impermanence = {
      url = "github:nix-community/impermanence";
      inputs.nixpkgs.follows = "nixpkgs";
      inputs.home-manager.follows = "home-manager";
    };

    # Source-only pin: the locked nixpkgs llama.cpp predates Qwen3.8 and
    # Responses API support. Built through upstream's package expression.
    llama-cpp-src = {
      url = "github:ggml-org/llama.cpp/a37cc46104eb50900d5ab4a9ba02a0abdac039db";
      flake = false;
    };

    # Pinned Commander Core fw2 support from upstream PR #886.
    # Remove only after the required support is released and available in Nixpkgs.
    liquidctl-pr886 = {
      url = "github:indyfive11/liquidctl/48e8dd07bdc1c5dca330a844aca7fb22218e6e59";
      flake = false;
    };

    # Source-only pin of the Stutter checkout whose unit templates the production service renders;
    # the binary itself is pinned separately by hash (services.stutterBounded.binarySha256).
    stutter = {
      url = "github:P2949/stutter/9cfca635b86150262733a33df48f9df29ffd09e3";
      flake = false;
    };
  };

  outputs =
    inputs@{
      nixpkgs,
      home-manager,
      disko,
      impermanence,
      ...
    }:
    let
      system = "x86_64-linux";
      username = "p2949";

      pkgs = nixpkgs.legacyPackages.${system};

      pkgsUnstable = import inputs.nixpkgs-unstable {
        inherit system;
        config.allowUnfree = true;
      };
      pkgsMesa = import ./packages/mesa {
        inherit pkgs;
        nixpkgsMesa = inputs.nixpkgs-mesa;
      };
      protonPackages = import ./packages/proton { inherit pkgs; };
      protonLab = import ./packages/proton/lab.nix {
        inherit pkgs protonPackages;
        inherit (pkgsMesa) mesa;
        mesa32 = pkgsMesa.pkgsi686Linux.mesa;
      };
      protonFixtures = import ./packages/proton/fixtures.nix { inherit pkgs; };
      optimization = import ./optimization {
        inherit pkgs inputs;
        repository = inputs.self;
        systemConfig = inputs.self.nixosConfigurations.desktop;
        recoverySystem = inputs.self.nixosConfigurations.recovery;
      };
      validationDriver = pkgs.writeShellApplication {
        name = "nixosconf-validation";
        runtimeEnv.NIXOSCONF_VALIDATOR_REV = inputs.self.rev or "dirty";
        text = ''
          exec ${pkgs.python3}/bin/python3 ${./scripts}/validation-runner.py "$@"
        '';
      };
      validation = import ./tests {
        inherit
          inputs
          pkgs
          pkgsUnstable
          username
          ;
        desktopSystem = inputs.self.nixosConfigurations.desktop;
        repoSource = ./.;
      };
    in
    {

      formatter.${system} = pkgs.nixfmt-tree;

      apps.${system}.validation = {
        type = "app";
        program = "${validationDriver}/bin/nixosconf-validation";
      };

      devShells.${system} = {
        default = pkgs.mkShell {
          packages = [
            pkgs.nixfmt
            pkgs.nixfmt-tree
            pkgs.deadnix
            pkgs.statix
            pkgs.gcc
            pkgs.clang
            pkgs.lld
            pkgs.gdb
            pkgs.cmake
            pkgs.ninja
            pkgs.gnumake
            pkgs.pkg-config
            pkgs.python3
            pkgs.ruff
          ];
        };

        android = pkgs.mkShell {
          packages = [
            pkgs.jdk25
            pkgs.android-tools
            pkgsUnstable.android-cli
          ];

          JAVA_HOME = "${pkgs.jdk25}/lib/openjdk";
        };

        validation = pkgs.mkShell {
          packages = [
            pkgs.python3
            pkgs.stress-ng
            pkgs.hyperfine
            pkgs.perf
            inputs.self.nixosConfigurations.desktop.config.boot.kernelPackages.turbostat
            pkgs.hwloc
            pkgs.numactl
            pkgs.sysstat
            pkgs.lm_sensors
            pkgs.nvme-cli
            pkgs.btrfs-progs
            pkgs.pciutils
            pkgs.usbutils
            pkgs.vulkan-tools
            pkgs.mesa-demos
          ];
        };
      };

      checks.${system} =
        validation.fastChecks
        // optimization.fastChecks
        // {
          # Evaluate explicit integration targets without building their dependencies.
          integration-evaluation =
            let
              targets = validation.packages // optimization.integrationChecks;
              paths = builtins.mapAttrs (_: target: builtins.unsafeDiscardStringContext target.drvPath) targets;
            in
            pkgs.runCommand "check-integration-evaluation"
              {
                evaluatedTargets = builtins.toJSON paths;
              }
              ''
                printf '%s\n' "$evaluatedTargets" > "$out"
              '';
        };
      packages.${system} =
        validation.packages
        // optimization.integrationChecks
        // optimization.packages
        // {
          proton-cachyos = protonPackages.cachyos;
          proton-cachyos-v3 = protonPackages.cachyosV3;
          proton-ge = protonPackages.ge;
          proton-em = protonPackages.em;
          proton-lab = protonLab;
          proton-fixture64 = protonFixtures.win64;
          proton-fixture32 = protonFixtures.win32;
          recovery-iso = inputs.self.nixosConfigurations.recovery.config.system.build.isoImage;
          benchmark-appliance = inputs.self.nixosConfigurations.benchmark-appliance.config.system.build.image;
          diagnostic-kexec = inputs.self.nixosConfigurations.diagnostic.config.system.build.kexecTree;
          module-docs =
            (pkgs.nixosOptionsDoc {
              options =
                let
                  opts = inputs.self.nixosConfigurations.desktop.options;
                in
                {
                  boot.ephemeralBtrfsRoot = opts.boot.ephemeralBtrfsRoot;
                  workstation = {
                    activationSafety = opts.workstation.activationSafety;
                    ephemeralApplicationState = opts.workstation.ephemeralApplicationState;
                  };
                  hardware = {
                    commanderCore = opts.hardware.commanderCore;
                    intelPackagePower = opts.hardware.intelPackagePower;
                  };
                };
              transformOptions =
                option:
                option
                // {
                  declarations = map (
                    declaration:
                    let
                      path =
                        nixpkgs.lib.removePrefix "${inputs.self}/" (toString declaration)
                        + nixpkgs.lib.optionalString (builtins.pathExists "${declaration}/default.nix") "/default.nix";
                    in
                    {
                      name = path;
                      url = "https://github.com/P2949/NixosConf/blob/${inputs.self.rev or "main"}/${path}";
                    }
                  ) option.declarations;
                };
            }).optionsCommonMark;
        };

      nixosConfigurations.desktop = nixpkgs.lib.nixosSystem {
        inherit system;

        specialArgs = {
          inherit
            inputs
            username
            pkgsUnstable
            pkgsMesa
            ;
        };

        modules = [
          disko.nixosModules.disko
          home-manager.nixosModules.home-manager
          impermanence.nixosModules.impermanence

          ./hosts/desktop

          {
            home-manager = {
              useGlobalPkgs = true;
              useUserPackages = true;

              extraSpecialArgs = {
                inherit inputs username pkgsUnstable;
              };

              users.${username} = import ./home/p2949;
            };
          }
        ];
      };

      nixosConfigurations.recovery = nixpkgs.lib.nixosSystem {
        inherit system;
        modules = [ ./images/recovery.nix ];
      };
      nixosConfigurations.benchmark-appliance = nixpkgs.lib.nixosSystem {
        inherit system;
        specialArgs.benchmarkRunner = optimization.packages.optimization-nix-evaluation-runner;
        modules = [ ./images/benchmark-appliance.nix ];
      };
      nixosConfigurations.diagnostic = nixpkgs.lib.nixosSystem {
        inherit system;
        modules = [ ./images/diagnostic.nix ];
      };
    };
}
