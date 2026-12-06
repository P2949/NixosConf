"""Process binding and one observed child execution."""

import json
import math
import os
from pathlib import Path
import resource
import signal
import time
import subprocess

from nix_evaluation_util import now


def process_binding(pid, executable, library, proc_root=Path("/proc")):
    process = proc_root / str(pid)
    observed = (process / "exe").resolve(strict=True)
    if observed != executable:
        return None  # taskset/the shell may not have exec'ed Nix yet.
    maps = (process / "maps").read_text()
    libraries = set()
    for line in maps.splitlines():
        fields = line.split()
        if len(fields) >= 6 and Path(fields[5]).name.startswith("libgc.so."):
            if len(fields) != 6:
                raise ValueError("GC mapping is deleted or ambiguous")
            libraries.add(fields[5])
    if not libraries:
        return None  # The dynamic loader has not mapped GC yet.
    if libraries != {str(library)}:
        raise ValueError("workload loaded an unexpected GC library")
    return {
        "pid": pid,
        "executable": str(observed),
        "gcMappings": sorted(libraries),
        "observedAt": now(),
    }


def execute_observation(argv, state, executable, library, raw_prefix):
    state.mkdir(mode=0o700)
    for name in ("home", "cache", "config", "state"):
        (state / name).mkdir(mode=0o700)
    env = {
        "PATH": os.environ["PATH"],
        "LC_ALL": "C",
        "TZ": "UTC",
        "HOME": str(state / "home"),
        "XDG_CACHE_HOME": str(state / "cache"),
        "XDG_CONFIG_HOME": str(state / "config"),
        "XDG_STATE_HOME": str(state / "state"),
        "NIX_USER_CONF_FILES": "/dev/null",
        "NIX_CONF_DIR": str(state / "config"),
        "NIX_CONFIG": "experimental-features = nix-command flakes\naccept-flake-config = false\n",
    }
    usage_before = resource.getrusage(resource.RUSAGE_CHILDREN)
    started = time.monotonic()
    receipt = {
        "startedAt": now(),
        "argv": argv,
        "stateDirectory": str(state),
        "environment": env,
        "monotonicStart": started,
        "childUsageBefore": {
            "user": usage_before.ru_utime,
            "system": usage_before.ru_stime,
        },
    }
    process = None
    try:
        with (
            raw_prefix.with_suffix(".stdout").open("w") as stdout,
            raw_prefix.with_suffix(".stderr").open("w") as stderr,
        ):
            process = subprocess.Popen(
                argv, stdout=stdout, stderr=stderr, env=env, start_new_session=True
            )
            deadline = time.monotonic() + 10
            binding = None
            while binding is None and time.monotonic() < deadline:
                if process.poll() is not None:
                    raise ValueError(
                        "workload exited before library identity was observed"
                    )
                try:
                    binding = process_binding(process.pid, executable, library)
                except FileNotFoundError:
                    pass
                if binding is None:
                    time.sleep(0.01)
            if binding is None:
                raise ValueError("workload library observation timed out")
            receipt["binding"] = binding
            process.wait(timeout=max(1, 1200 - (time.monotonic() - started)))
            if process.returncode:
                raise ValueError("Nix evaluation failed; raw output retained")
    except BaseException as error:
        receipt["error"] = str(error)
        raise
    finally:
        if process is not None:
            if process.poll() is None:
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
            process.wait()
            receipt["returncode"] = process.returncode
        usage_after = resource.getrusage(resource.RUSAGE_CHILDREN)
        receipt["finishedAt"] = now()
        receipt["monotonicEnd"] = time.monotonic()
        receipt["childUsageAfter"] = {
            "user": usage_after.ru_utime,
            "system": usage_after.ru_stime,
        }
        receipt["metrics"] = {
            "wallTime": receipt["monotonicEnd"] - started,
            "cpuTime": (usage_after.ru_utime + usage_after.ru_stime)
            - (usage_before.ru_utime + usage_before.ru_stime),
        }
        raw_prefix.with_suffix(".receipt.json").write_text(
            json.dumps(receipt, indent=2, sort_keys=True) + "\n"
        )
    if any(
        not math.isfinite(value) or value <= 0 for value in receipt["metrics"].values()
    ):
        raise ValueError("invalid evaluation timing")
    return receipt["metrics"]
