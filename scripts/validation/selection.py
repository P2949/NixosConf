"""Select local integration builds from a NUL-delimited git diff on stdin."""

import json
from pathlib import Path
import sys

CATALOGUE = Path(__file__).with_name("catalogue.json")
TIERS = {"fast", "integration", "extra", "explicit", "none"}
EXPECTED = {"pass", "expected-failure", "fails-on-productive-source"}


# Every target must be reachable through the mode its tier promises, so the catalogue pins which
# kind sits in which tier, which domains an integration target may declare, and which expectation
# classes a tier supports.
KIND_TIER = {
    "check": "fast",
    "integration": "integration",
    "extra": "extra",
    "explicit": "explicit",
    "package": "none",
    "image": "none",
}
DOMAINS = {"storage", "optimization", "workstation"}
# The one extra stage whose build must fail. The runner records its rejection evidence and the
# receipt verifier requires it to be the last stage of `all`, so the catalogue may not move it,
# duplicate the semantics onto another target or omit it.
NEGATIVE_STAGE = "stock-contamination-negative"
EXPECTED_BY_TIER = {
    "expected-failure": {"extra"},
    "fails-on-productive-source": {"explicit"},
}


def check_target(target):
    """Reject a target that no qualification mode would execute or whose class is unsupported."""
    name = target["id"]
    if KIND_TIER.get(target["kind"]) != target["tier"]:
        raise ValueError(
            f"kind {target['kind']} cannot be in tier {target['tier']}: {name}"
        )
    prefix = "checks." if target["kind"] == "check" else "packages."
    if not target["output"].startswith(prefix) or target["output"] == prefix:
        raise ValueError(f"output must be {prefix}NAME for a {target['kind']}: {name}")
    # The runner builds `#<id>` for integration and extra targets, so for those the id must be the
    # output name. Non-executable aliases (tier none, explicit tools) may differ.
    if target["tier"] in {"integration", "extra"} and target["output"] != prefix + name:
        raise ValueError(f"id must equal the built output {prefix}NAME: {name}")
    domains = target["domains"]
    if target["tier"] == "integration":
        if not domains or not set(domains) <= DOMAINS:
            raise ValueError(
                f"integration target needs known domains {sorted(DOMAINS)}: {name}"
            )
    elif domains:
        raise ValueError(f"only integration targets declare domains: {name}")
    expected = target.get("expected", "pass")
    if expected not in EXPECTED:
        raise ValueError("unknown expected outcome: " + name)
    if expected != "pass" and target["tier"] not in EXPECTED_BY_TIER[expected]:
        raise ValueError(
            f"expected {expected} is unsupported in tier {target['tier']}: {name}"
        )
    if (expected == "expected-failure") != (name == NEGATIVE_STAGE):
        raise ValueError(
            f"only {NEGATIVE_STAGE} is an expected failure, and it must be one: {name}"
        )
    if "order" in target and target["tier"] != "extra":
        raise ValueError(f"only extra stages are ordered: {name}")


def load_catalogue(path=CATALOGUE):
    """Load the catalogue, rejecting unknown tiers, duplicates and unreachable or misclassified targets."""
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
        check_target(target)
    orders = [t.get("order") for t in data["targets"] if t["tier"] == "extra"]
    if any(type(o) is not int for o in orders) or sorted(orders) != list(
        range(1, len(orders) + 1)
    ):
        raise ValueError("extra stages need unique consecutive integer orders from 1")
    negative = [t for t in data["targets"] if t["id"] == NEGATIVE_STAGE]
    if (
        len(negative) != 1
        or negative[0]["tier"] != "extra"
        or negative[0]["order"] != len(orders)
    ):
        raise ValueError(f"{NEGATIVE_STAGE} must be the last extra stage")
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
INTEGRATION = {t["id"] for t in _CATALOGUE["targets"] if t["tier"] == "integration"}
EXTRA = [
    t["id"]
    for t in sorted(_CATALOGUE["targets"], key=lambda t: t.get("order", 0))
    if t["tier"] == "extra"
]


BROAD_FILES = {
    "flake.nix",
    "flake.lock",
    "tests/default.nix",
    "scripts/local-ci.py",
    "tests/test_ci_targets.py",
}
BROAD_PREFIXES = (
    ".github/",
    "scripts/validation-",
    "scripts/validation/",
    "scripts/repository/",
    "scripts/repo",
    "tests/discovery/",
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
STORAGE_PREFIXES = (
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
WORKSTATION_PREFIXES = (
    "home/",
    "hosts/",
    "modules/",
    "tests/workstation/",
    "profiles/",
    "packages/gamemode-gpu-profile/",
    "packages/lact/",
    "packages/proton/",
    "tests/packages/",
    "scripts/proton-lab",
)
OPTIMIZATION_PREFIXES = ("optimization/", "tests/build/")
DESKTOP_PREFIXES = ("hosts/", "home/", "modules/", "profiles/", "packages/", "images/")
# Documentation and recorded results that no derivation consumes. Markdown elsewhere may be
# consumed by source, so only these locations are excluded.
EXCLUDED_FILES = {"AGENTS.md", "CONTRIBUTING.md", "optimization/README.md"}
EXCLUDED_PREFIXES = ("docs/",)
EVIDENCE_PREFIXES = ("optimization/results/", "docs/baselines/")
# Covered completely by the fast checks; no integration build can depend on them.
FAST_ONLY_FILES = {
    ".gitignore",
    "statix.toml",
    "scripts/check-markdown-links.py",
    "scripts/nixos-baseline-info.sh",
    "tests/test_markdown_links.py",
}
EXTRA_QUALIFICATION_PREFIXES = (
    "images/benchmark-appliance",
    "images/diagnostic",
    "tests/images/",
    "tests/system-models/",
    "tests/build/",
)


def classify(path):
    """Why a path selects what it does: the single source of truth for selection and explanation."""
    root_markdown = "/" not in path and path.endswith(".md")
    if (
        root_markdown
        or path in EXCLUDED_FILES
        or path.startswith(EVIDENCE_PREFIXES)
        or (path.startswith(EXCLUDED_PREFIXES) and path.endswith(".md"))
    ):
        return dict(
            kind="excluded",
            reason="documentation or recorded result consumed by no derivation",
        )
    if path in FAST_ONLY_FILES:
        return dict(kind="fast-only", reason="covered by the fast flake checks")
    broad = path in BROAD_FILES or path.startswith(BROAD_PREFIXES)
    storage = broad or path.startswith(STORAGE_PREFIXES)
    workstation = broad or path.startswith(WORKSTATION_PREFIXES)
    optimization = broad or path.startswith(OPTIMIZATION_PREFIXES)
    desktop = broad or path.startswith(DESKTOP_PREFIXES)
    if not (storage or workstation or optimization or desktop):
        if path.startswith(EXTRA_QUALIFICATION_PREFIXES):
            return dict(
                kind="extra-qualification",
                reason="image or system-model change; qualify with `all`",
                storage=False,
                workstation=False,
                optimization=False,
                desktop=False,
            )
        return dict(
            kind="unknown",
            reason="unclassified path selects everything (fail closed)",
            storage=True,
            workstation=True,
            optimization=True,
            desktop=True,
        )
    reason = (
        "composition, validation or shared input"
        if broad
        else "path-selected by directory"
    )
    if path.startswith(EXTRA_QUALIFICATION_PREFIXES):
        reason += "; also qualify with `all`"
    return dict(
        kind="broad" if broad else "selected",
        reason=reason,
        storage=storage,
        workstation=workstation,
        optimization=optimization,
        desktop=desktop,
    )


def select(paths, mode):
    targets = set()
    if mode not in {"affected", "full"}:
        raise ValueError("invalid validation mode")
    desktop = mode == "full"
    for path in paths:
        if not path:
            continue
        result = classify(path)
        if result["kind"] in {"excluded", "fast-only", "extra-qualification"}:
            continue
        if result["storage"]:
            targets.update(STORAGE)
        if result["workstation"]:
            targets.update(WORKSTATION)
        if result["optimization"]:
            targets.update(OPTIMIZATION)
        desktop = desktop or result["desktop"]
    if mode == "full":
        targets.update(INTEGRATION)
    return {
        "targets": sorted(targets),
        "integration": bool(targets),
        "desktop": desktop,
    }


def explain(paths, mode="affected"):
    """Per-path reasons computed with the same classifier as select()."""
    rows = []
    for path in paths:
        if path:
            rows.append(dict(path=path, **classify(path)))
    return rows


if __name__ == "__main__":
    result = select(sys.stdin.buffer.read().decode().split("\0"), sys.argv[1])
    print(json.dumps(result))
