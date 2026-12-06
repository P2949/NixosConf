"""Manifest loading, case selection and the human-readable inventory."""

import json
import shlex
from pathlib import Path

BLOCKED = {"unavailable", "hardware-inapplicable", "unverified"}


def load_manifest(path):
    data = json.loads(Path(path).read_text())
    tools = data["tools"]
    if set(tools) != {"cachyos", "cachyosV3", "ge", "em"}:
        raise ValueError("Expected the four selected tools")
    for field in ["id", "displayName", "path"]:
        values = [tool[field] for tool in tools.values()]
        if (
            not all(isinstance(value, str) and value for value in values)
            or len(set(values)) != 4
        ):
            raise ValueError(f"Tools need four distinct {field} values")
    if any(
        feature["runtime_status"] != "NOT_TESTED"
        for feature in data["features"].values()
    ):
        raise ValueError("Feature metadata cannot establish runtime functionality")
    return data


def select_case(manifest, fork, case):
    feature = manifest["features"][case]
    if fork not in feature["forks"]:
        raise ValueError(f"{case} is not supported by {fork}")
    if feature["availability"] in BLOCKED:
        raise ValueError(f"{case}: {feature['availability']}: {feature['requires']}")
    return dict(feature["env"])


def inventory(manifest):
    for fork, tool in manifest["tools"].items():
        print(f"{fork}: {tool['displayName']} ({tool['version']})\n  {tool['path']}")
        print("  source: " + json.dumps(tool["source"], sort_keys=True))
        for case, feature in manifest["features"].items():
            if fork not in feature["forks"]:
                continue
            options = " ".join(
                f"{k}={shlex.quote(v)}" for k, v in feature["env"].items()
            )
            print(f"  {case}: {feature['availability']}; {feature['requires']}")
            if feature["availability"] not in BLOCKED:
                print(f"    {options} %command%".strip())
