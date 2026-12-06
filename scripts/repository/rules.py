"""Executable architecture rules. Each finding names a stable ID, location, edge and correction."""

from dataclasses import dataclass
import json
from pathlib import Path
import re

from . import inventory, nixgraph

POLICY = "docs/architecture.md"


@dataclass(frozen=True)
class Finding:
    rule: str
    path: str
    line: int
    edge: str
    reason: str
    fix: str

    def render(self):
        where = f"{self.path}:{self.line}" if self.line else self.path
        return (
            f"{self.rule} {where}: {self.edge}\n"
            f"  reason: {self.reason}\n  fix: {self.fix}\n"
            f"  policy: {POLICY}#{self.rule.lower()}"
        )


class Repository:
    """Read-only view: inventory, file text and the static Nix edge graph."""

    def __init__(self, root, rules=None):
        self.root = Path(root).resolve()
        self.rules = rules or json.loads(
            Path(__file__).with_name("rules.json").read_text()
        )
        self.files = inventory.source_files(self.root)
        self.hygiene_paths = inventory.all_paths(self.root)
        self._set = set(self.files)
        self._dirs = {"."}
        for name in self.files:
            parts = name.split("/")[:-1]
            for k in range(1, len(parts) + 1):
                self._dirs.add("/".join(parts[:k]))
        self._edges = None

    def exists(self, path):
        return path in self._set

    def is_dir(self, path):
        return path in self._dirs

    def text(self, path):
        return (self.root / path).read_text(errors="replace")

    def nix_edges(self):
        if self._edges is None:
            self._edges = [
                edge
                for name in self.files
                if name.endswith(".nix")
                for edge in nixgraph.edges(
                    name, self.text(name), self.exists, self.is_dir
                )
            ]
        return self._edges


def exception_keys(repo, rule):
    return {
        (e["path"], e.get("target", ""))
        for e in repo.rules["exceptions"]
        if e["rule"] == rule
    }


def apply_exceptions(repo, rule, findings, keyed):
    """Drop findings covered by exact exceptions; stale exceptions are themselves findings."""
    allowed = exception_keys(repo, rule)
    used = set()
    kept = []
    for finding, key in zip(findings, keyed):
        if key in allowed:
            used.add(key)
        else:
            kept.append(finding)
    for path, target in sorted(allowed - used):
        kept.append(
            Finding(
                rule,
                "scripts/repository/rules.json",
                0,
                f"stale exception {path} -> {target or '*'}",
                "an exception that matches nothing hides future violations",
                "remove the exception from rules.json",
            )
        )
    return kept


def boundaries(repo):
    """ARCH001: forbidden static dependency, missing or escaping path, new unresolved edge."""
    allowed = repo.rules["allowed"]
    baseline = {(b["path"], b["literal"]) for b in repo.rules["unresolvedBaseline"]}
    findings, keyed = [], []
    for edge in repo.nix_edges():
        if edge.status == "dynamic":
            if (edge.source, edge.literal) not in baseline:
                findings.append(
                    Finding(
                        "ARCH001",
                        edge.source,
                        edge.line,
                        f"unresolved dynamic edge `{edge.literal}`",
                        "dynamic path construction cannot be checked statically",
                        "use an explicit path, or add a reasoned entry to unresolvedBaseline",
                    )
                )
                keyed.append(None)
            continue
        if edge.status in ("missing", "escapes"):
            findings.append(
                Finding(
                    "ARCH001",
                    edge.source,
                    edge.line,
                    f"{edge.status} path `{edge.literal}`",
                    "the referenced path does not exist inside the repository",
                    "fix the relative path or restore the file",
                )
            )
            keyed.append(None)
            continue
        source_area = inventory.area(edge.source)
        target_area = inventory.area(edge.target)
        permitted = allowed.get(source_area, [source_area])
        if "*" in permitted or target_area in permitted or target_area == source_area:
            continue
        findings.append(
            Finding(
                "ARCH001",
                edge.source,
                edge.line,
                f"{source_area} -> {target_area}: {edge.target}",
                f"`{source_area}` may depend only on {', '.join(permitted)}",
                "move the shared piece into an allowed owner or pass it explicitly from flake/",
            )
        )
        keyed.append((edge.source, edge.target))
    return apply_exceptions(repo, "ARCH001", findings, keyed)


def cycles(repo):
    """ARCH002: explicit structural import cycles, reported with the path chain."""
    graph = {}
    for edge in repo.nix_edges():
        # A file naming itself (for example to hash its own source) is not an import cycle.
        if (
            edge.status == "ok"
            and edge.target.endswith(".nix")
            and edge.target != edge.source
        ):
            graph.setdefault(edge.source, set()).add(edge.target)
    findings, state, stack = [], {}, []

    def visit(node):
        state[node] = 1
        stack.append(node)
        for nxt in sorted(graph.get(node, ())):
            if state.get(nxt) == 1:
                chain = stack[stack.index(nxt) :] + [nxt]
                findings.append(
                    Finding(
                        "ARCH002",
                        node,
                        0,
                        " -> ".join(chain),
                        "files import each other, so no load order exists",
                        "extract the shared definitions into a third file",
                    )
                )
            elif nxt not in state:
                visit(nxt)
        stack.pop()
        state[node] = 2

    for node in sorted(graph):
        if node not in state:
            visit(node)
    return findings


OWNERSHIP = (
    (re.compile(r'"[0-9a-f]{4}:[0-9a-f]{4}"'), "a selected USB device identity"),
    (re.compile(r'serial\s*=\s*"[0-9a-f]{16,}"'), "a device serial number"),
    (re.compile(r'binarySha256\s*=\s*"[0-9a-f]{64}"'), "a pinned Stutter binary hash"),
    (re.compile(r"/dev/disk/by-id/(?!virtio-)[\w.:-]+"), "a physical disk identity"),
    (re.compile(r"/dev/nvme\d"), "a physical NVMe device"),
)


def ownership(repo):
    """ARCH003: host-selected identities and policy belong to hosts/, not reusable code."""
    findings = []
    for name in repo.files:
        if inventory.area(name) not in repo.rules["reusableAreas"]:
            continue
        if not name.endswith((".nix", ".py", ".sh")):
            continue
        for number, line in enumerate(repo.text(name).splitlines(), 1):
            if line.lstrip().startswith("#"):
                continue
            for pattern, what in OWNERSHIP:
                if pattern.search(line):
                    findings.append(
                        Finding(
                            "ARCH003",
                            name,
                            number,
                            f"{what}: {pattern.search(line).group(0)}",
                            "reusable code must stay host-neutral; hosts own physical facts",
                            "declare a typed option with a neutral default and set it in hosts/",
                        )
                    )
    return findings


def optimization_isolation(repo):
    """ARCH004: productive areas never depend on optimization implementation."""
    findings = []
    for edge in repo.nix_edges():
        if (
            edge.status == "ok"
            and inventory.area(edge.source) in repo.rules["productionAreas"]
            and inventory.area(edge.target) == "optimization"
        ):
            findings.append(
                Finding(
                    "ARCH004",
                    edge.source,
                    edge.line,
                    f"{edge.source} -> {edge.target}",
                    "optimization experiments must not be injected into the productive system",
                    "keep the dependency in flake/ or tests/ composition only",
                )
            )
    return findings


SECRET = re.compile(r"/persist/secrets/[\w.-]+")


def test_isolation(repo):
    """ARCH005: production never imports tests; VM fixtures never touch real credentials or disks."""
    findings = []
    for edge in repo.nix_edges():
        if (
            edge.status == "ok"
            and inventory.area(edge.source) in repo.rules["productionAreas"]
            and inventory.area(edge.target) == "tests"
        ):
            findings.append(
                Finding(
                    "ARCH005",
                    edge.source,
                    edge.line,
                    f"{edge.source} -> {edge.target}",
                    "tests and debug fixtures are not runtime implementation",
                    "move shared logic out of tests/ into its production owner",
                )
            )
    production = set()
    for name in repo.files:
        if inventory.area(name) in repo.rules["productionAreas"] and name.endswith(
            ".nix"
        ):
            production.update(SECRET.findall(repo.text(name)))
    for name in repo.files:
        if inventory.area(name) != "tests" or not name.endswith((".nix", ".py")):
            continue
        for number, line in enumerate(repo.text(name).splitlines(), 1):
            for secret in SECRET.findall(line):
                if secret in production:
                    findings.append(
                        Finding(
                            "ARCH005",
                            name,
                            number,
                            f"fixture names the real credential path {secret}",
                            "VM fixtures must use private fixture credentials",
                            "use a /persist/secrets/fixture-* path owned by the test",
                        )
                    )
            m = re.search(r"/dev/disk/by-id/(?!virtio-)[\w.:-]+|/dev/nvme\d", line)
            if m:
                findings.append(
                    Finding(
                        "ARCH005",
                        name,
                        number,
                        f"fixture names physical device {m.group(0)}",
                        "VM tests must never address host disks",
                        "use a virtio-* fixture device",
                    )
                )
    return findings


HYGIENE_PATHS = (
    (re.compile(r"(^|/)__pycache__/|\.py[co]$"), "Python bytecode cache"),
    (
        re.compile(r"(^|/)\.ruff_cache/|(^|/)\.mypy_cache/|(^|/)\.pytest_cache/"),
        "tool cache",
    ),
    (re.compile(r"(^|/)result(-[\w.]+)?$"), "Nix build result link"),
    (re.compile(r"(^|/)\.env$|\.pem$|(^|/)id_(rsa|ed25519)$"), "secret material"),
    (re.compile(r"(^|/)local-validation/"), "local validation receipt"),
    (
        re.compile(r"(^|/)PLAN[\w.-]*\.md$|(^|/)scratch[\w.-]*$|\.(log|orig|rej)$"),
        "scratch plan or log",
    ),
)
PRIVATE_KEY = re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")
HYGIENE_ALLOWED_PREFIXES = (
    "docs/baselines/",
    "optimization/results/",
    "tests/architecture/fixtures/",
)


def hygiene(repo):
    """REPO001: no committed caches, results, secrets, receipts or scratch material."""
    findings = []
    for name in repo.hygiene_paths:
        if name.startswith(HYGIENE_ALLOWED_PREFIXES):
            continue
        for pattern, what in HYGIENE_PATHS:
            if pattern.search(name):
                findings.append(
                    Finding(
                        "REPO001",
                        name,
                        0,
                        f"{what} in the source tree",
                        "generated or private material must stay out of the repository",
                        "delete it and extend .gitignore if it recurs",
                    )
                )
                break
    for name in repo.files:
        if name.startswith(HYGIENE_ALLOWED_PREFIXES):
            continue
        if name.endswith(
            (".nix", ".py", ".sh", ".md", ".json", ".toml")
        ) and PRIVATE_KEY.search(repo.text(name)):
            findings.append(
                Finding(
                    "REPO001",
                    name,
                    0,
                    "private key block",
                    "credentials must never be committed",
                    "remove the key and rotate it",
                )
            )
    return findings


MKOPTION = re.compile(r"\bmkOption\b")


def module_contracts(repo):
    """NIX001: every mkOption in a reusable module is typed and described."""
    findings = []
    for name in repo.files:
        if (
            not name.endswith(".nix")
            or inventory.area(name) not in repo.rules["reusableAreas"]
        ):
            continue
        text = repo.text(name)
        for match in MKOPTION.finditer(text):
            start = text.find("{", match.end())
            if start < 0:
                continue
            depth, i = 0, start
            while i < len(text):
                if text[i] == "{":
                    depth += 1
                elif text[i] == "}":
                    depth -= 1
                    if depth == 0:
                        break
                i += 1
            block = text[start : i + 1]
            line = text.count("\n", 0, match.start()) + 1
            for field in ("type", "description"):
                if not re.search(rf"\b{field}\s*=", block):
                    findings.append(
                        Finding(
                            "NIX001",
                            name,
                            line,
                            f"mkOption without `{field}`",
                            "options are the module's public interface",
                            f"add `{field} = ...;` to the option",
                        )
                    )
    return findings


CHECKS = {
    "architecture-boundaries": boundaries,
    "architecture-cycles": cycles,
    "architecture-ownership": ownership,
    "architecture-optimization-isolation": optimization_isolation,
    "architecture-test-isolation": test_isolation,
    "repository-hygiene": hygiene,
    "module-contracts": module_contracts,
}
