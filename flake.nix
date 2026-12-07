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
      url = "github:0xc000022070/zen-browser-flake";
      inputs.home-manager.follows = "home-manager";
    };

    disko.url = "github:nix-community/disko";
    disko.inputs.nixpkgs.follows = "nixpkgs";

    impermanence = {
      url = "github:nix-community/impermanence";
      inputs.nixpkgs.follows = "nixpkgs";
      inputs.home-manager.follows = "home-manager";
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
      url = "git+file:///home/p2949/Development/stutter?rev=44740a331d87e14d56e5e0c0e111818823773649";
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

      inherit (import ./flake/package-sets.nix { inherit inputs system; }) pkgs pkgsUnstable pkgsMesa;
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
      validation = import ./flake/validation.nix {
        inherit
          inputs
          pkgs
          pkgsUnstable
          username
          optimization
          ;
        packageNames = builtins.attrNames inputs.self.packages.${system};
      };
      development = import ./flake/development.nix { inherit inputs pkgs pkgsUnstable; };
    in
    {
      formatter.${system} = development.formatter;

      apps.${system}.validation = validation.app;

      devShells.${system} = development.devShells;

      checks.${system} = validation.checks;

      packages.${system} = validation.disjointUnion "packages" [
        validation.packages
        optimization.integrationChecks
        optimization.packages
        {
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
          module-docs = import ./flake/module-docs.nix { inherit inputs pkgs; };
        }
      ];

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
