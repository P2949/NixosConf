# Application acceptance notes

Operational facts recorded when each desktop application was accepted, including what was and was
not exercised. Retained-state declarations live in the home persistence allow-lists; the rationale
and per-path audit are in the [application state audit](ephemeral-state-audit.md). Current source
versus installed state is in [status](status.md).

## Browser

Zen Twilight is configured as the desktop browser, with its profile retained
under `.config/zen/profile`. Update its pinned input separately with
`nix flake update zen-browser`, then validate and activate the resulting change.
The private Firefox backup is retained for recovery; browser data is mutable
and is not restored by switching system generations.
Firefox Sync account authentication was not transferred; existing site cookies
and container identities were migrated, but external sessions may require
authentication.

Workspaces are mutable browser state. The profile uses native window sync
restricted to pinned tabs (`zen.window-sync.enabled = true` and
`zen.window-sync.sync-only-pinned-tabs = true`), so every window shares one
workspace list while normal tabs stay per window. Enterprise policy cannot set
`zen.*` preferences, so Nix does not manage these two; set them again for a new
profile. With window sync disabled, windows keep separate workspace lists and
closing one can discard the only copy. Whether that or an unrelated browser
fault caused the earlier loss of workspaces was not established.

Declared extensions use `normal_installed`: they can be disabled in the browser,
and a removed one may be reinstalled by policy. The default search engine is the
same application default Firefox used. The profile also has strict DNS-over-HTTPS
(Cloudflare, no system-resolver fallback), which the backed-up Firefox
preferences did not set; it is left as a mutable browser setting.

H.264 VA-API hardware decoding and the browser side of portal screen sharing were
verified with disposable profiles, the latter against an isolated portal backend.
The Hyprland picker was not exercised from Zen. No camera or microphone was
available, and DRM playback is untested.

## Game modding

Mod Organizer 2 is installed imperatively with MO2-LINT under the Steam library.
Its settings, instance registry, NXM handler and `wine2linux` helper persist, and
Home Manager declares the `nxm` association. Keep new instances inside persisted
storage: the installer's default `~/Games` root is not retained. See the
[application state audit](ephemeral-state-audit.md).

## Development applications

Prism Launcher is accepted through
[PR #16](https://github.com/P2949/NixosConf/pull/16). Its private launcher root,
accounts, instances/worlds/mods and meaningful state persist. Audited cache/log
children reset under granular Impermanence. See the
[application state audit](ephemeral-state-audit.md).

Android Studio is accepted through
[PR #28](https://github.com/P2949/NixosConf/pull/28). The writable SDK, AVDs,
settings, ADB/debug signing keys, projects and selected Gradle state persist;
audited IDE/Android caches remain disposable. Third-party IDE plugins and
physical USB-device workflows remain unexercised. See the
[Android workflow](development/android.md#android-studio) and
[state audit](ephemeral-state-audit.md).

OBS Studio and Kdenlive are installed natively (OBS with no plugins; Kdenlive,
`ffmpeg-full` and `libva-utils` as packages). OBS uses the `Desktop Recording`
profile: native Wayland/PipeWire screen and window capture through the
Hyprland portal, 3440×1440 at 60 FPS, MKV with FFmpeg VA-API H.264 on the AMD
render device (CQP QP 20) and three AAC tracks (`Mixed`, `Desktop`,
`Microphone`). Recordings, projects and exports live under `~/Videos`.
Kdenlive edits those recordings and renders MP4 through a CPU libx264 preset
(`Desktop HQ x264 CRF19 (CPU)`, the quality default) and a VA-API preset
(`Desktop Fast VAAPI H264 QP21`). The custom presets exist because the built-in
ones cap AAC at 256 kbps (CPU) or fix it at 192 kbps (VA-API). Both exports
were exercised through the GUI, including after a reboot. The portal consent
prompt is not bypassed; restore tokens did not survive a reboot, so the first
capture after boot asks for the monitor/window once. Unsaved-project recovery
is KAutoSaveFile's `share/stalefiles/kdenlive`. See the
[application state audit](ephemeral-state-audit.md).

OBS recording adds GPU, compositor and media-engine load. A recorded run must
never be treated as equivalent to an unrecorded Stutter benchmark run.

Not exercised: the physical microphone (no capture source was exposed; the
onboard microphone ports were unplugged, so the `Microphone` track was
validated only with a temporary virtual source), HEVC/AV1 recording, per-
application audio capture and Vulkan game capture. AAC at the 320 kbps target
averages about 230 kbps on sparse tonal material because FFmpeg's native
encoder does not pad it.

Claude Code (VS Code extension) is accepted under granular Impermanence.
`.claude` and `.claude.json` persist privately; login, settings, resumable
transcripts and checkpoints survive normal reboots. `cleanupPeriodDays = 14`
was the mutable user setting at acceptance; NixOS does not own or enforce it. Its debug, session-env,
sessions, shell-snapshots and usage-data children reset each boot, proven by
two physical reboots. See the [state audit](ephemeral-state-audit.md).
