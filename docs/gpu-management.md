# GPU policy

The desktop boots into **Eff0**: 238 W power cap, **0 mV** voltage offset, no clock offsets, Automatic
performance level, `BOOTUP_DEFAULT` firmware mode, the custom fan curve and zero RPM. LACT automatic switching and
the GameMode GPU hook are disabled. The reasons are in the
[remediation baseline](#gpu-remediation-baseline-2026-12-12).

**Daily** and **Gaming** are retained historical profiles, not the current production policy. They were accepted
through [PR #59](https://github.com/P2949/NixosConf/pull/59): 238 W, −120 mV, factory core and VRAM clocks, Manual
performance level with the `POWER_SAVING` (Daily) or `3D_FULL_SCREEN` (Gaming) firmware workload heuristic. Both
retain dynamic clocks and all factory DPM states; neither adds clock limits or enabled-state restrictions. The curve
is 30°C/20%, 40°C/30%, 45°C/50%, 50°C/70%, 55°C/100%. The native curve uses the firmware's hotspot sensor; the
serialized software temperature key is retained from the validated configuration.

`Stock` and the underlying `Default` preserve the exact original 340 W / 0 mV configuration. Stock is an exact
recovery/reference policy. Historical sustained heavy-load thermal acceptance failed for Stock.

## Configuration ownership

[The desktop source](../hosts/desktop/lact-policy.yaml) is the canonical LACT
version-7 configuration. Stock and the root Default mapping preserve the original
factory reference. Daily and Gaming preserve the qualified 238 W / −120 mV / fan
policy and differ only in `power_profile_mode_index` (2 and 1). LACT automatic
switching remains disabled; no profile rules or hooks are installed.

On this Navi 48 stack, returning from Manual to Automatic leaves the selected
firmware workload mode active. The [LACT package patch](../packages/lact/lact-auto-reset.patch)
restores `Manual + BOOTUP_DEFAULT` before applying Automatic when no firmware
mode is configured. This covers GUI/CLI selection, Default, daemon start/reload
and GameMode restoration without another switching owner. Stock's YAML stays
unchanged. A missing firmware-mode interface remains supported; other read/reset
errors fail the operation. Keep this patch until an upstream fix preserves the
same restoration behavior, and verify it when updating LACT.

`gpu-lact-config-seed.service` atomically installs this source as a regular,
root-writable `/etc/lact/config.yaml` before `lactd` starts. `/etc/lact` is not
persisted. Runtime edits last for the current boot; the next boot returns to Eff0
and the declarative definitions. Change the source in Git for lasting changes.

The seed remains active after completion, so restarting `lactd` does not reseed or
reset the selected profile. Source changes trigger both the seed and daemon to
restart in order during activation. Leave `services.lact.settings` empty: that
option would install an immutable symlink, conflicting with writable runtime
profile selection.

## GameMode

Native GameMode custom start/end hooks call `gamemode-gpu-profile`. Steam launchers
are unchanged. **On this desktop the hook is disabled** (`programs.gamemode.gpuProfile.enable = false`), so GameMode
changes nothing; the rest of this section describes the behaviour when it is enabled.

At GameMode start, the helper saves the current profile and selects Gaming only if
needed. At end, it restores the previous profile only while Gaming is still active.
A later manual profile selection is preserved. Starting from Gaming causes no
profile write. Normal use gives Daily → Gaming → Daily; starting from Stock gives
Stock → Gaming → Stock, including restoration of `BOOTUP_DEFAULT + Automatic`.

State and the `flock` lock live in the user's mode-0700
`$XDG_RUNTIME_DIR/gamemode-gpu-profile` directory. Failed operations return a
nonzero status and log to stderr; failed selections retain the state receipt.
Duplicate callbacks are idempotent. Boot and GameMode-daemon identity prevent
restoration from stale ownership. No additional daemon or root helper is used.

Inspect `lact cli profile get`, `lact cli profile auto-switch get`,
`systemctl status lactd gpu-lact-config-seed`, and the GameMode user-service
journal when diagnosing switching. Preserve a retained helper receipt when
investigating a failure; do not overwrite a manual profile choice to hide it.

## Validation and maintenance

The exact Stock/Daily/Gaming policy semantics and Daily/Gaming equality except
for the workload heuristic are regression-tested by `gpu-policy` on every
`nix flake check`. Full mapping equality rejects additional clock/state overrides.

The flake includes fake-LACT helper cases, real desktop configuration
assertions, and the existing workstation VM extended for hook installation,
runtime locking, writable seeding and daemon-restart ordering. The VM does not
prove physical AMD clocks, power, temperature or fan behavior.

Prior electrical, fan, boot, daemon-restart and accepted suspend evidence remains
closed. The Daily/Gaming workload-heuristic policy is accepted; do not rebuild
the removed historical benchmark or reopen electrical/fan qualification.

For ordinary NixOS/configuration updates, run `nix flake check` and
`nixos-rebuild build`, switch/reboot as normally appropriate, and confirm Eff0
is active. No GPU workload is required for unrelated configuration changes or
package refreshes without material GPU-stack changes.

Material changes to kernel/amdgpu, Mesa/RADV, LACT or its schema, GameMode, the
profile helper, policy YAML, electrical settings or fan curve require a compact
regression after the same automated checks and normal activation:

1. Verify exact Eff0: 238 W cap, 0 mV, factory clocks, Automatic level, `BOOTUP_DEFAULT`, the custom fan curve,
   zero RPM enabled and LACT auto-switch disabled.
2. Run a GameMode client and confirm the profile stays Eff0 during and after it.
3. Run one representative approximately 10-minute GPU workload. Require no
   thermal flags, hotspot and memory at most 95°C, and no GPU reset/fault.
4. Verify zero-RPM recovery and that the kernel journal has no amdgpu timeout, reset or fault, then stop.

Reopen only tests relevant to an actual regression: fan tests for changed fan
behavior, electrical/stability tests for instability, helper/profile tests for
GameMode restoration, or lifecycle/readback for boot recovery. Do not routinely
repeat the historical transition/static/motion/light-use matrix.

`main` owns production implementation. The experimental evidence may be archived
in one verified offline Git bundle and removed from GitHub and the active
checkout. Do not merge it into main or append routine health logs. Future
experiments use fresh branches. Generation 62 is optional retained
historical recovery, not an outstanding acceptance gate. No special retirement
test is needed; retain it until newer known-good generations make it unnecessary.

Keep the existing automated coverage. Additional automatic LACT rules,
supervisors, periodic health loggers and thermal rollback daemons are not needed.

## GPU remediation baseline (2026-12-12)

After the November GPU hang incidents the desktop boots into **Stock** (factory 340 W, 0 mV, Automatic
performance level, `BOOTUP_DEFAULT` firmware mode), not Daily. The tuned Daily and Gaming definitions are
preserved unchanged for later owner use. The GameMode GPU hook is disabled
(`programs.gamemode.gpuProfile.enable = false`) so a game cannot silently select the tuned Gaming profile.
The History matters: every ring timeout since 2026-10-21 (Unreal twice, vkmark on 2026-11-06, Cyberpunk on
2026-11-15) occurred under Manual performance level with the POWER_SAVING firmware mode; the qualification
of 2026-10-19/20 and the Automatic control were fault-free. Stock reverts both that and the undervolt.
Revert this section only after the owner has reviewed the remediation dossier.

### Efficient configuration selected after remediation (2026-12-12)

The desktop now boots into **Eff0**: 238 W power cap, **0 mV** voltage offset, no clock offsets,
Automatic performance level, `BOOTUP_DEFAULT` firmware mode and the custom fan curve. `Eff60` (−60 mV) is
kept as a measured, unselected candidate; Stock remains the factory diagnostic control, selectable with
`lact cli profile set Stock`. Daily and Gaming stay as unchanged historical profiles; the GameMode GPU hook
remains disabled. Measured against Stock on the Cyberpunk built-in benchmark (3440x1440, proton-em-11):
about −8 % average fps, −30 % power, −32 % energy per run and about 25 °C lower junction temperature.
One unexplained hard system stop occurred during an Eff0 run (see the remediation dossier); it is not
attributed to the GPU or excluded from it. A long-running `gamemoded` user daemon can keep a stale hook
after a switch: restart it (`systemctl --user restart gamemoded`) or reboot.
