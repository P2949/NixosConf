{ ... }:
{
  imports = [ ../../modules/hardware/lact-policy ];
  hardware.amdgpu.overdrive.enable = true;
  hardware.lactPolicy = {
    enable = true;
    source = ./lact-policy.yaml;
  };
  # GPU remediation: GameMode must not silently select the tuned Gaming profile (-120 mV, Manual)
  # while the factory Stock baseline is being qualified or research runs. Re-enable deliberately.
  programs.gamemode.gpuProfile.enable = false;
}
