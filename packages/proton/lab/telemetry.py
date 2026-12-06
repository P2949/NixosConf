"""Launch classification and MangoHud frame-stream interpretation."""

import csv
import math
import re


def classify(exit_code, timed_out):
    return "INCONCLUSIVE" if timed_out else ("PASS" if exit_code == 0 else "FAIL")


def classify_fixture(launcher_exit, timed_out, output):
    markers = re.findall(r"^PROTON_LAB result=(\d+)\s*$", output, re.MULTILINE)
    target_exit = int(markers[0]) if len(markers) == 1 else None
    if timed_out:
        return "INCONCLUSIVE", target_exit
    if launcher_exit != 0:
        return "FAIL", target_exit
    if target_exit is None:
        return "INCONCLUSIVE", None
    return ("PASS" if target_exit == 0 else "FAIL"), target_exit


def telemetry_frames(directory, duration_seconds=None):
    """Keep one observed frame stream; metadata/summary rows are not samples."""
    streams = {}
    impossible = {}
    for path in sorted(directory.glob("*.csv")):
        if path.name.endswith("_summary.csv"):
            continue
        frames = []
        header = None
        with path.open(errors="replace", newline="") as f:
            for row in csv.reader(f):
                if row[:2] == ["fps", "frametime"]:
                    header = row
                    continue
                if header is None or len(row) != len(header):
                    continue
                try:
                    value = float(row[1])
                except ValueError:
                    continue
                if math.isfinite(value) and value > 0:
                    # A newly launched process cannot have a frame interval
                    # longer than its observed lifetime (swapchain init sentinel).
                    if duration_seconds is not None and value > duration_seconds * 1000:
                        impossible[path.name] = impossible.get(path.name, 0) + 1
                        continue
                    frames.append(value)
        if frames:
            streams[path.name] = frames
    if len(streams) == 1:
        name, frames = next(iter(streams.items()))
        identity = {"status": "MEASURED", "files": [name]}
        if impossible:
            identity["rejected_beyond_run_lifetime"] = impossible
        return frames, identity
    identity = {
        "status": "INCONCLUSIVE" if streams else "NOT_TESTED",
        "files": list(streams),
        "reason": "Need exactly one valid frame stream; never pool different swapchains/sessions",
    }
    if impossible:
        identity["rejected_beyond_run_lifetime"] = impossible
    return [], identity
