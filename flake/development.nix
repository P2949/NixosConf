# Developer-facing outputs: formatter and the default, android and validation shells.
{
  inputs,
  pkgs,
  pkgsUnstable,
}:
{
  formatter = pkgs.nixfmt-tree;

  devShells = {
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
        pkgs.git
        pkgs.ripgrep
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
}
