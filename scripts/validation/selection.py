"""Select local integration builds from a NUL-delimited git diff on stdin."""

import json
from pathlib import Path
import sys

CATALOGUE = Path(__file__).with_name("catalogue.json")
TIERS = {"fast", "integration", "extra", "explicit", "none"}


def load_catalogue(path=CATALOGUE):
    """Load the catalogue and reject unknown tiers, duplicate ids and duplicate outputs."""
    data = json.loads(Path(path).read_text())
    if data.get("schemaVersion") != 1:
        raise ValueError("unsupported catalogue schema")
    seen_ids, seen_outputs = set(), set()
    for target in data["targets"]:
        if target["tier"] not in TIERS:
            raise ValueError("unknown tier: " + target["tier"])
        if target["id"] in seen_ids or target["output"] in seen_outputs:
            raise ValueError("duplicate catalogue target: " + target["id"])
        seen_ids.add(target["id"])
        seen_outputs.add(target["output"])
    return data


def domain(name, catalogue):
    return {
        t["id"]
        for t in catalogue["targets"]
        if t["tier"] == "integration" and name in t["domains"]
    }


_CATALOGUE = load_catalogue()
STORAGE = domain("storage", _CATALOGUE)
OPTIMIZATION = domain("optimization", _CATALOGUE)
WORKSTATION = domain("workstation", _CATALOGUE)
EXTRA = [
    t["id"]
    for t in sorted(_CATALOGUE["targets"], key=lambda t: t.get("order", 0))
    if t["tier"] == "extra"
]


def select(paths, mode):
    targets = set()
    if mode not in {"affected", "full"}:
        raise ValueError("invalid validation mode")
    desktop = mode == "full"
    for path in paths:
        if path.endswith(".md") or path.startswith("optimization/results/"):
            continue
        broad = path in {
            "flake.nix",
            "flake.lock",
            "tests/default.nix",
            "scripts/local-ci.py",
            "tests/test_ci_targets.py",
        } or path.startswith(
            (
                ".github/",
                "scripts/validation-",
                "scripts/validation/",
                "scripts/repository/",
                "tests/architecture/",
                "flake/",
                "scripts/validate",
                "scripts/setup-local-validation",
                ".githooks/",
                "tests/test_validation_",
                "tests/validation/",
                "profiles/",
                "modules/workstation/",
                "modules/core/",
                "modules/compatibility/",
            )
        )
        storage = broad or path.startswith(
            (
                "modules/storage/",
                "home/p2949/persistence/",
                "tests/storage/",
                "images/recovery",
                "hosts/desktop/storage",
                "hosts/desktop/ephemeral-root.nix",
                "hosts/desktop/default.nix",
                "hosts/desktop/disko",
                "hosts/desktop/persistence",
            )
        )
        if storage:
            targets.update(STORAGE)
        if broad or path.startswith(
            (
                "home/",
                "hosts/",
                "modules/",
                "tests/workstation/",
                "profiles/",
                "packages/gamemode-gpu-profile/",
                "packages/lact/",
            )
        ):
            targets.add("workstation-smoke")
        if broad or path.startswith(("optimization/", "tests/build/")):
            targets.update(OPTIMIZATION)
        if broad or path.startswith(
            ("hosts/", "home/", "modules/", "profiles/", "packages/", "images/")
        ):
            desktop = True
    if mode == "full":
        targets.update(STORAGE | OPTIMIZATION | WORKSTATION)
    return {
        "targets": sorted(targets),
        "integration": bool(targets),
        "desktop": desktop,
    }


if __name__ == "__main__":
    result = select(sys.stdin.buffer.read().decode().split("\0"), sys.argv[1])
    print(json.dumps(result))
