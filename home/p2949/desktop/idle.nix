{ ... }:

{
  # No keyboard or mouse input for five minutes: the monitor goes off. Any input wakes it again
  # (Hyprland's mouse_move_enables_dpms and key_press_enables_dpms), and hypridle's resume hook
  # turns it back on for any other wake. A fullscreen game or video holds an idle inhibitor and
  # keeps the screen on, which hypridle honours by default.
  services.hypridle = {
    enable = true;
    settings.listener = [
      {
        timeout = 300;
        on-timeout = "/run/current-system/sw/bin/hyprctl dispatch 'hl.dsp.dpms({ action = \"off\" })'";
        on-resume = "/run/current-system/sw/bin/hyprctl dispatch 'hl.dsp.dpms({ action = \"on\" })'";
      }
    ];
  };
}
