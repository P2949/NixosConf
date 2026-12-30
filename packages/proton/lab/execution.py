"""Isolated execution: environment hygiene, host probe, runtime preparation, run and report."""

import csv
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import statistics
import subprocess
import time
import uuid

from .manifest import select_case
from .telemetry import classify, classify_fixture, telemetry_frames

ROOT = Path.home() / "Development/ProtonExperiments"


def capture(command, timeout=20, env=None):
    try:
        p = subprocess.run(
            command, capture_output=True, text=True, timeout=timeout, env=env
        )
        return {
            "command": command,
            "exit_code": p.returncode,
            "stdout": p.stdout,
            "stderr": p.stderr,
        }
    except (OSError, subprocess.TimeoutExpired) as e:
        return {"command": command, "exit_code": None, "error": str(e)}


# Anything that changes what is run or how it renders: experiment flags, then loader,
# driver, Vulkan layer and overlay overrides. Display and session variables are not here.
OVERRIDE_PREFIXES = (
    "PROTON_",
    "WINE_",
    "WAYLANDDRV_",
    "DXVK_",
    "VKD3D_",
    "FSR",
    "MLFG_",
    "DXIL_SPIRV_",
    "WINEDLLOVERRIDES",
    "UMU_",
    "STEAM_COMPAT_",
    "RUNTIMEPATH",
    "PROTONPATH",
    "WINEPREFIX",
    "LD_",
    "VK_",
    "ENABLE_",
    "DISABLE_",
    "RADV_",
    "AMD_",
    "ACO_",
    "MESA_",
    "GALLIUM_",
    "LIBGL_",
    "__GL",
    "__EGL",
    "DRI_",
    "OBS_",
    "MANGOHUD",
    "GAMEMODE",
    "VKBASALT",
    # Mesa driconf options, which drivers read under their lowercase names.
    "VBLANK_MODE",
    "ADAPTIVE_SYNC",
    "ALLOW_",
    "FORCE_",
    "GLSL_",
    "OVERRIDE_",
)


def is_override(name):
    # Case-insensitive: driconf spells vblank_mode, mesa_glthread and radv_* in lowercase.
    return name.upper().startswith(OVERRIDE_PREFIXES)


def clean_environment(env):
    # Remove inherited overrides, allowing attribution to one case.
    return {k: v for k, v in env.items() if not is_override(k)}


def overrides(env):
    return {k: v for k, v in sorted(env.items()) if is_override(k)}


def nearest_rank(ordered, percent):
    """The smallest sample that `percent` percent of all samples do not exceed."""
    return ordered[(len(ordered) * percent + 99) // 100 - 1]


def probe(manifest, env=None):
    env = dict(os.environ) if env is None else env
    checks = {"loader_environment": overrides(env)}
    for arch, directory in [
        ("64", "/run/opengl-driver"),
        ("32", "/run/opengl-driver-32"),
    ]:
        icds = []
        for path in Path(directory, "share/vulkan/icd.d").glob("radeon_icd*.json"):
            data = json.loads(path.read_text())
            library = data["ICD"]["library_path"]
            icds.append(
                {
                    "path": str(path),
                    "library": library,
                    "readable": os.access(library, os.R_OK),
                }
            )
        checks[f"icd{arch}"] = {
            "status": "DETECTED"
            if icds and all(x["readable"] for x in icds)
            else "FAIL",
            "icds": icds,
        }
    commands = {
        "vulkan64": [manifest["vulkan64"], "--summary"],
        "vulkan32": [manifest["vulkan32"], "--summary"],
        "monitors": ["hyprctl", "-j", "monitors"],
        "compositor": ["hyprctl", "version"],
        "protocols": ["wayland-info"],
        "audio": ["systemctl", "--user", "is-active", "pipewire", "pipewire-pulse"],
        "gamescope": ["gamescope", "--version"],
        "gpu_profile": ["lact", "cli", "profile", "get"],
        "gamemode": ["gamemoded", "-s"],
    }
    for key, cmd in commands.items():
        result = capture(cmd, env=env)
        result["status"] = "DETECTED" if result["exit_code"] == 0 else "NOT_TESTED"
        checks[key] = result
    for fork, tool in manifest["tools"].items():
        p = Path(tool["path"])
        readable = all(
            (p / name).is_file()
            for name in ["proton", "compatibilitytool.vdf", "toolmanifest.vdf"]
        )
        checks[fork] = {
            "status": "DETECTED"
            if readable and os.access(p / "proton", os.X_OK)
            else "FAIL",
            "manifest": (p / "compatibilitytool.vdf").read_text() if readable else None,
        }
    ntsync = capture(["modinfo", "ntsync"])
    checks["ntsync"] = {
        "status": "DETECTED"
        if Path("/dev/ntsync").exists()
        else ("NOT_TESTED" if ntsync["exit_code"] == 0 else "UNSUPPORTED"),
        "module": ntsync,
        "reason": "A module present without /dev/ntsync is not an operational device",
    }
    checks["controllers"] = {
        "status": "DETECTED" if list(Path("/dev/input").glob("js*")) else "NOT_TESTED",
        "reason": "Detection is not a hardware behavior test",
    }
    steam = Path.home() / ".local/share/Steam/steamapps"
    checks["games"] = {
        "status": "DETECTED" if steam.is_dir() else "NOT_TESTED",
        "manifests": sorted(p.name for p in steam.glob("appmanifest_*.acf")),
        "reason": "Installation does not establish unattended launch or feature compatibility",
    }
    checks["hdr"] = {
        "status": "NOT_TESTED",
        "reason": "Protocol/output detection alone does not demonstrate game HDR",
    }
    return checks


def prepare_runtime(tool):
    """Reuse a private copy of an installed Valve runtime, after UMU verification."""
    manifest = (Path(tool["path"]) / "toolmanifest.vdf").read_text()
    if not re.search(r'"require_tool_appid"\s*"4183110"', manifest):
        return {}, {
            "status": "NOT_TESTED",
            "reason": "UMU must acquire required runtime",
        }
    source = Path.home() / ".local/share/Steam/steamapps/common/SteamLinuxRuntime_4"
    root = ROOT / "runtime"
    dest = root / "umu/steamrt4"
    if (
        not (dest / "toolmanifest.vdf").exists()
        and (source / "toolmanifest.vdf").exists()
    ):
        dest.parent.mkdir(parents=True, exist_ok=True)
        temporary = dest.with_name("steamrt4-copy-" + uuid.uuid4().hex[:8])
        try:
            shutil.copytree(
                source, temporary, symlinks=True, ignore=shutil.ignore_patterns("var")
            )
            (temporary / "umu").symlink_to("_v2-entry-point")
            try:
                temporary.rename(dest)
            except OSError:
                # Another run published the first copy; adopt it only if it is there.
                if not (dest / "toolmanifest.vdf").exists():
                    raise
        finally:
            shutil.rmtree(temporary, ignore_errors=True)
    if (dest / "toolmanifest.vdf").exists():
        return {"UMU_FOLDERS_PATH": str(root), "UMU_RUNTIME_UPDATE": "0"}, {
            "status": "DETECTED",
            "source": str(source),
            "path": str(dest),
            "versions": (dest / "VERSIONS.txt").read_text(),
            "reason": "Private copy; UMU validates mtree before use, updates disabled",
        }
    return {}, {
        "status": "NOT_TESTED",
        "reason": "No installed runtime; UMU download required",
    }


def run(manifest, args):
    options = select_case(manifest, args.fork, args.case)
    tool = manifest["tools"][args.fork]
    if args.case == "primary-monitor":
        monitors = capture(["hyprctl", "-j", "monitors"])
        names = [m["name"] for m in json.loads(monitors.get("stdout", "[]"))]
        if not args.monitor or args.monitor not in names:
            raise ValueError("--monitor must name a connected compositor output")
        options["WAYLANDDRV_PRIMARY_MONITOR"] = args.monitor
    target = Path(args.target).expanduser().resolve(strict=True)
    if not target.is_file():
        raise ValueError("Target must be a file")
    # Make each invocation new; never reuse real Steam compatibility data.
    run_id = (
        dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        + "-"
        + uuid.uuid4().hex[:8]
    )
    directory = args.results.expanduser().resolve() / run_id
    directory.mkdir(parents=True, mode=0o700)
    prefix = directory / f"prefix-{args.fork}-{tool['version']}"
    env = clean_environment(os.environ)
    env.update(options)
    runtime_env, runtime_identity = prepare_runtime(tool)
    env.update(runtime_env)
    env.update(
        PROTONPATH=tool["path"],
        WINEPREFIX=str(prefix),
        GAMEID="umu-default",
        PROTON_LOG="1",
        PROTON_LOG_DIR=str(directory),
        PROTON_LAB_OUTPUT="Z:" + str(directory / "fixture.txt").replace("/", "\\"),
        PROTON_CRASH_REPORT_DIR=str(directory / "crashes"),
    )
    telemetry = directory / "telemetry"
    telemetry.mkdir()
    # no_display skips the updates that start MangoHud 0.8.3's autologger.
    # Transparent drawing preserves updates without displaying an overlay.
    env.update(
        MANGOHUD="1",
        MANGOHUD_CONFIG=f"autostart_log=1,log_duration=0,output_folder={telemetry},alpha=0,background_alpha=0,permit_upload=0",
    )
    record = {
        "schema": 1,
        "id": run_id,
        "timestamp": dt.datetime.now(dt.timezone.utc).isoformat(),
        "fork": args.fork,
        "case": args.case,
        "tool": tool,
        "target": str(target),
        "options": options,
        "target_args": args.target_args,
        "fixture_protocol": args.fixture,
        "prefix": str(prefix),
        "provenance": probe(manifest, env),
        "removed_environment": sorted(
            set(os.environ) - set(clean_environment(os.environ))
        ),
        "mesa": manifest["mesa"],
        "steam_runtime": runtime_identity,
        "resolution_refresh": capture(["hyprctl", "-j", "monitors"]),
        "launch_status": "INCONCLUSIVE",
        "feature_status": "NOT_TESTED",
        "feature_reason": "Launch success alone does not prove feature functionality",
        "frame_times_ms": [],
        "input_latency": "NOT_TESTED: no input-to-photon instrumentation",
    }
    (directory / "run.json").write_text(json.dumps(record, indent=2))
    started = time.monotonic()
    timed_out = False
    exit_code = None
    with (
        (directory / "stdout.log").open("w") as stdout,
        (directory / "stderr.log").open("w") as stderr,
    ):
        try:
            # The FHS launcher supervises the actual Steam Runtime child.
            p = subprocess.Popen(
                [manifest["umu"], str(target), *args.target_args],
                env=env,
                cwd=directory,
                stdout=stdout,
                stderr=stderr,
                start_new_session=True,
            )
            try:
                exit_code = p.wait(timeout=args.timeout)
            except subprocess.TimeoutExpired:
                import signal

                timed_out = True
                os.killpg(p.pid, signal.SIGTERM)
                try:
                    p.wait(timeout=15)
                except subprocess.TimeoutExpired:
                    os.killpg(p.pid, signal.SIGKILL)
                    p.wait()
        except OSError as e:
            stderr.write(str(e))
    record.update(
        exit_code=exit_code,
        timed_out=timed_out,
        duration_seconds=time.monotonic() - started,
        launch_status=classify(exit_code, timed_out),
    )
    # Only explicitly named, numeric fixture observations are interpreted.
    output = (directory / "stdout.log").read_text(errors="replace")
    if (directory / "fixture.txt").exists():
        output += (directory / "fixture.txt").read_text(errors="replace")
    record["launcher_exit_code"] = exit_code
    record["exit_code_source"] = "launcher"
    record["target_exit_code"] = None
    if args.fixture:
        status, target_exit = classify_fixture(exit_code, timed_out, output)
        record.update(
            launch_status=status,
            target_exit_code=target_exit,
            exit_code=target_exit,
            exit_code_source="fixture",
        )
        record["fixture_status"] = status
    upscalers = prefix / "upscaler_files"
    record["upscaler_metadata"] = (
        upscalers.read_text(errors="replace") if upscalers.is_file() else None
    )
    record["upscaler_dlls"] = {}
    for dll in prefix.rglob("amdxcffx64.dll"):
        if dll.is_file():
            with dll.open("rb") as f:
                record["upscaler_dlls"][str(dll.relative_to(prefix))] = (
                    hashlib.file_digest(f, "sha256").hexdigest()
                )
    record["fixture_observations"] = re.findall(r"PROTON_LAB ([^\r\n]+)", output)
    record["frame_times_ms"] = [
        float(x) for x in re.findall(r"PROTON_LAB frame_ms=([0-9.]+)", output)
    ]
    measured, record["telemetry_capture"] = telemetry_frames(
        telemetry, record["duration_seconds"]
    )
    record["frame_time_source"] = (
        "fixture_present" if record["frame_times_ms"] else "NOT_TESTED"
    )
    if not record["frame_times_ms"] and measured:
        record["frame_times_ms"] = measured
        record["frame_time_source"] = "mangohud_frame_interval"
    frames = record["frame_times_ms"]
    ordered = sorted(x for x in frames if x > 0)
    if ordered:
        record["frame_pacing"] = {
            "samples": len(ordered),
            "mean_ms": statistics.mean(ordered),
            "p50_ms": statistics.median(ordered),
            "p95_ms": nearest_rank(ordered, 95),
            "p99_ms": nearest_rank(ordered, 99),
            "fps": 1000 / statistics.mean(ordered),
        }
    (directory / "run.json").write_text(json.dumps(record, indent=2))
    print(directory)
    return 0 if record["launch_status"] == "PASS" else 1


def report(directory):
    records = [json.loads(p.read_text()) for p in sorted(directory.glob("*/run.json"))]
    fields = [
        "id",
        "fork",
        "case",
        "launch_status",
        "feature_status",
        "exit_code",
        "exit_code_source",
        "launcher_exit_code",
        "target_exit_code",
        "duration_seconds",
        "frame_time_source",
        "samples",
        "mean_ms",
        "p95_ms",
        "p99_ms",
    ]
    with (directory / "summary.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(dict(r, **r.get("frame_pacing", {})) for r in records)
    lines = [
        "# Proton experiments",
        "",
        "Launch PASS does not establish feature function or performance benefit.",
        "",
        "| Fork | Case | Launch | Feature | Exit | Timing source | Frames | p95 ms |",
        "| --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for r in records:
        lines.append(
            f"| {r['fork']} | {r['case']} | {r['launch_status']} | {r['feature_status']} | {r.get('exit_code')} | {r.get('frame_time_source', 'not_recorded')} | {r.get('frame_pacing', {}).get('samples', '')} | {r.get('frame_pacing', {}).get('p95_ms', '')} |"
        )
    (directory / "summary.md").write_text("\n".join(lines) + "\n")
    (directory / "summary.json").write_text(json.dumps(records, indent=2))
    print(directory / "summary.md")
