"""Read-only repository discovery: map, files, imports, targets, affected, doctor, report-quality.

Every subcommand is bounded (rows and bytes), deterministic, offline and side-effect free. `--json`
prints one versioned document on stdout and nothing else; diagnostics go to stderr.
"""

import argparse
import ast
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

from . import rules

SCHEMA = "repo/v1"
DEFAULT_LIMIT = 50
MAX_BYTES = 16384
HISTORICAL = ("docs/baselines/", "optimization/results/", "docs/history/")


class UsageError(Exception):
    """A user error: unknown domain or path. Exit status 2."""


def load_json(name):
    return json.loads(Path(__file__).with_name(name).read_text())


TOOL_SCRIPTS = Path(__file__).resolve().parents[1]


def root_of(path=None):
    """The repository to inspect: REPO_ROOT (used by fixtures) or the checkout this tool lives in."""
    start = Path(path or os.environ.get("REPO_ROOT") or TOOL_SCRIPTS.parent)
    out = subprocess.run(
        ["git", "-C", str(start), "rev-parse", "--show-toplevel"],
        capture_output=True,
        text=True,
    )
    return Path(out.stdout.strip()) if out.returncode == 0 else start


def page(rows, args):
    """Apply --offset/--limit and report truncation honestly."""
    start = max(args.offset, 0)
    end = start + max(args.limit, 1)
    shown = rows[start:end]
    return shown, {
        "total": len(rows),
        "offset": start,
        "returned": len(shown),
        "truncated": end < len(rows),
    }


def emit(args, command, data, lines, paging=None):
    paging = paging or {"truncated": False}
    if args.json:
        print(
            json.dumps(
                {"schema": SCHEMA, "command": command, "data": data, **paging}, indent=2
            )
        )
        return 0
    out, size = [], 0
    for line in lines:
        size += len(line) + 1
        if size > MAX_BYTES:
            out.append(
                f"... output capped at {MAX_BYTES} bytes; refine with --domain or --limit"
            )
            break
        out.append(line)
    print("\n".join(out))
    if paging.get("truncated"):
        nxt = paging["offset"] + paging["returned"]
        print(f"... {paging['total'] - nxt} more; use --offset {nxt}")
    return 0


def domain_or_error(name):
    domains = load_json("domains.json")["domains"]
    if name is None:
        return domains
    chosen = [d for d in domains if d["name"] == name]
    if not chosen:
        raise UsageError(
            f"unknown domain '{name}'; known domains: {', '.join(d['name'] for d in domains)}"
        )
    return chosen


def cmd_map(args):
    domains = domain_or_error(args.domain)
    lines = []
    for d in domains:
        lines += [
            f"{d['name']}: {d['summary']}",
            f"  entry:     {d['entry']}",
            f"  owner:     {', '.join(d['owner'])}",
            f"  interface: {d['interface']}",
            f"  checks:    {', '.join(d['checks'])}",
        ]
        if d.get("tests"):
            lines.append(f"  tests:     {', '.join(d['tests'])}")
        if d["docs"]:
            lines.append(f"  docs:      {', '.join(d['docs'])}")
    return emit(args, "map", {"domains": domains}, lines)


def classify_file(path):
    if path.startswith(HISTORICAL):
        return "evidence"
    if path.startswith("tests/"):
        return "test"
    if path.startswith("docs/") or path.endswith(".md"):
        return "docs"
    return "source"


def cmd_files(args):
    (domain,) = domain_or_error(args.domain)
    roots = [
        domain["entry"],
        *domain["owner"],
        *domain.get("tests", []),
        *domain["docs"],
    ]
    repo = rules.Repository(root_of())
    rows = []
    for name in repo.files:
        if any(name == r or name.startswith(r.rstrip("/") + "/") for r in roots):
            kind = classify_file(name)
            if kind == "evidence" and not args.include_history:
                continue
            rows.append({"path": name, "kind": kind})
    rows.sort(
        key=lambda r: (
            ["source", "test", "docs", "evidence"].index(r["kind"]),
            r["path"],
        )
    )
    shown, paging = page(rows, args)
    lines = [f"{r['kind']:8} {r['path']}" for r in shown]
    return emit(
        args, "files", {"domain": domain["name"], "files": shown}, lines, paging
    )


def python_imports(repo, path):
    """Resolve Python imports that name repository files; unresolved names are not repository edges.

    `from package import name` also resolves `name` as a submodule (aliases included), so the
    individual implementation files appear, not just the package's __init__.py.
    """
    tree = ast.parse(repo.text(path))
    base = os.path.dirname(path)
    search = [base, "scripts", "packages/proton", ""]

    def locate(root, parts):
        candidate = "/".join(p for p in [root, *parts] if p)
        for option in (candidate + ".py", candidate + "/__init__.py"):
            if repo.exists(option):
                return option
        return None

    def first(roots, parts):
        for root in roots:
            option = locate(root, parts)
            if option:
                return option
        return None

    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                option = first(search, alias.name.split("."))
                if option:
                    found.append((node.lineno, alias.name, option))
        elif isinstance(node, ast.ImportFrom):
            roots = [base] if node.level else search
            for _ in range(node.level - 1):
                roots = [os.path.dirname(root) for root in roots]
            parts = node.module.split(".") if node.module else []
            dots = "." * node.level + (node.module or "")
            option = first(roots, parts)
            if option:
                found.append((node.lineno, dots or ".", option))
            for alias in node.names:
                if alias.name == "*":
                    continue
                option = first(roots, [*parts, alias.name])
                if option:
                    found.append(
                        (node.lineno, f"{dots}.{alias.name}".lstrip("."), option)
                    )
    return sorted(set(found))


def cmd_imports(args):
    repo = rules.Repository(root_of())
    path = args.path.strip("/")
    if repo.is_dir(path):
        default = path + "/default.nix"
        path = default if repo.exists(default) else path
    if not repo.exists(path):
        raise UsageError(f"unknown path '{args.path}': not a tracked repository file")
    rows = []
    if path.endswith(".nix"):
        for edge in repo.nix_edges():
            if args.reverse and edge.target == path:
                rows.append(
                    {
                        "path": edge.source,
                        "line": edge.line,
                        "via": edge.literal,
                        "status": "ok",
                    }
                )
            elif not args.reverse and edge.source == path:
                status = "unknown" if edge.status == "dynamic" else edge.status
                rows.append(
                    {
                        "path": edge.target or edge.literal,
                        "line": edge.line,
                        "via": edge.literal,
                        "status": status,
                    }
                )
    if path.endswith(".py") and not args.reverse:
        for line, name, target in python_imports(repo, path):
            rows.append({"path": target, "line": line, "via": name, "status": "ok"})
    if path.endswith(".py") and args.reverse:
        for name in repo.files:
            if name.endswith(".py") and name != path:
                for line, via, target in python_imports(repo, name):
                    if target == path:
                        rows.append(
                            {"path": name, "line": line, "via": via, "status": "ok"}
                        )
    rows.sort(key=lambda r: (r["path"], r["line"]))
    shown, paging = page(rows, args)
    direction = "imported by" if args.reverse else "imports"
    lines = [f"{path} {direction}:"] + [
        f"  {r['path']}:{r['line']} ({r['via']}) [{r['status']}]" for r in shown
    ]
    lines.append("static analysis only: 'unknown' edges are dynamic and not resolved")
    return emit(
        args,
        "imports",
        {"path": path, "reverse": args.reverse, "edges": shown},
        lines,
        paging,
    )


def cmd_targets(args):
    sys.path.insert(0, str(TOOL_SCRIPTS))
    from validation import selection

    catalogue = selection.load_catalogue()
    domains = domain_or_error(args.domain)
    wanted = None
    if args.domain:
        wanted = set(domains[0]["checks"])
    rows = [t for t in catalogue["targets"] if wanted is None or t["id"] in wanted]
    rows.sort(key=lambda t: (t["tier"], t["id"]))
    shown, paging = page(rows, args)
    lines = [f"{t['tier']:11} {t['kind']:11} {t['id']}  {t['purpose']}" for t in shown]
    return emit(args, "targets", {"targets": shown}, lines, paging)


def git_paths(root, *revs):
    out = subprocess.run(
        ["git", "-C", str(root), "diff", "--no-renames", "--name-only", "-z", *revs],
        capture_output=True,
    )
    if out.returncode:
        raise UsageError(out.stderr.decode().strip() or "git diff failed")
    return [p for p in out.stdout.decode().split("\0") if p]


def cmd_affected(args):
    root = root_of()
    sys.path.insert(0, str(TOOL_SCRIPTS))
    from validation import selection

    if args.dirty:
        tracked = git_paths(root, "HEAD")
        extra = (
            subprocess.run(
                [
                    "git",
                    "-C",
                    str(root),
                    "ls-files",
                    "-z",
                    "--others",
                    "--exclude-standard",
                ],
                capture_output=True,
            )
            .stdout.decode()
            .split("\0")
        )
        paths = sorted(set(tracked) | {p for p in extra if p})
        label = "dirty preview (working tree vs HEAD; not a commit diff)"
    else:
        base = args.base
        head = args.head
        for ref in (base, head):
            probe = subprocess.run(
                ["git", "-C", str(root), "rev-parse", "--verify", ref + "^{commit}"],
                capture_output=True,
            )
            if probe.returncode:
                raise UsageError(f"unknown revision '{ref}'")
        paths = git_paths(root, base, head)
        label = f"commit diff {base}..{head}"
    selected = selection.select(paths, "affected")
    reasons = selection.explain(paths)
    excluded = [r for r in reasons if r["kind"] in {"excluded", "fast-only"}]
    shown, paging = page(reasons, args)
    data = {
        "basis": label,
        "targets": selected["targets"],
        "desktop": selected["desktop"],
        "integration": selected["integration"],
        "reasons": shown,
        "excluded": [r["path"] for r in excluded],
    }
    lines = [
        label,
        f"integration targets: {', '.join(selected['targets']) or '(none)'}",
        f"desktop build: {'yes' if selected['desktop'] else 'no'}",
        f"changed paths: {len(paths)}",
    ]
    lines += [f"  {r['path']}: {r['kind']} - {r['reason']}" for r in shown]
    if excluded:
        lines.append(f"excluded from integration builds: {len(excluded)} path(s)")
    return emit(args, "affected", data, lines, paging)


def tool(name):
    return shutil.which(name)


def frozen_control(root):
    """Verify the frozen control record in stock.nix against its own protected Git tag."""
    stock = root / "optimization/control/stock.nix"
    if not stock.is_file():
        return True, "no frozen control record"
    text = stock.read_text()

    def field(name):
        match = re.search(rf'^\s*{name}\s*=\s*"([^"]*)";', text, re.M)
        return match.group(1) if match else None

    def git(*args):
        done = subprocess.run(
            ["git", "-C", str(root), *args], capture_output=True, text=True
        )
        return done.stdout.strip() if done.returncode == 0 else None

    tag = field("tag")
    if not tag:
        return False, "stock.nix names no tag"
    tag_object = git("rev-parse", "--verify", "--quiet", f"refs/tags/{tag}")
    if tag_object is None:
        return True, f"tag {tag} not present locally; identity not re-verified"
    problems = []
    if tag_object != field("tagObject"):
        problems.append("tagObject")
    if git("rev-parse", f"{tag}^{{tree}}") != field("tree"):
        problems.append("tree")
    if git("rev-parse", f"{tag}^{{commit}}") != field("revision"):
        problems.append("revision")
    lock = subprocess.run(
        ["git", "-C", str(root), "show", f"{tag}:flake.lock"], capture_output=True
    )
    if lock.returncode != 0 or hashlib.sha256(lock.stdout).hexdigest() != field(
        "lockSha256"
    ):
        problems.append("lockSha256")
    if problems:
        return False, f"{tag} disagrees with stock.nix on: {', '.join(problems)}"
    return True, f"{tag} matches stock.nix (tag object, tree, revision, lock)"


def cmd_doctor(args):
    root = root_of()
    checks = []

    def add(name, ok, detail):
        checks.append({"check": name, "ok": bool(ok), "detail": detail})

    for name in ("git", "nix", "python3", "rg", "shellcheck", "ruff"):
        add(
            f"tool:{name}",
            tool(name),
            tool(name) or "not on PATH (the dev shell provides it)",
        )
    hooks = subprocess.run(
        ["git", "-C", str(root), "config", "core.hooksPath"],
        capture_output=True,
        text=True,
    ).stdout.strip()
    add(
        "hooks:path",
        hooks == ".githooks",
        hooks or "core.hooksPath unset; run scripts/setup-local-validation",
    )
    for hook in ("pre-commit", "pre-push"):
        path = root / ".githooks" / hook
        add(
            f"hooks:{hook}",
            path.is_file() and os.access(path, os.X_OK),
            str(path.relative_to(root)),
        )
    receipts = subprocess.run(
        [
            "git",
            "-C",
            str(root),
            "rev-parse",
            "--path-format=absolute",
            "--git-path",
            "local-validation",
        ],
        capture_output=True,
        text=True,
    ).stdout.strip()
    add("receipts:location", bool(receipts), receipts or "not a Git checkout")
    dirty = subprocess.run(
        ["git", "-C", str(root), "status", "--porcelain", "--untracked-files=all"],
        capture_output=True,
        text=True,
    ).stdout.splitlines()
    add("tree:clean", not dirty, f"{len(dirty)} uncommitted path(s)")
    ok, detail = frozen_control(root)
    add("control:frozen-tag", ok, detail)
    repo = rules.Repository(root)
    hygiene = rules.hygiene(repo)
    add("hygiene:repository", not hygiene, f"{len(hygiene)} finding(s)")
    store = shutil.disk_usage("/nix") if Path("/nix").exists() else None
    add(
        "nix:store-space",
        store and store.free > 20 * 2**30,
        f"{store.free // 2**30} GiB free" if store else "no /nix",
    )
    add(
        "kvm",
        Path("/dev/kvm").exists(),
        "/dev/kvm present"
        if Path("/dev/kvm").exists()
        else "no /dev/kvm; VM tests cannot run",
    )
    sys.path.insert(0, str(TOOL_SCRIPTS))
    from validation import policy

    violations = policy.violations(root)
    add(
        "policy:local-only", not violations, f"{len(violations)} hosted-CI violation(s)"
    )
    lines = [
        f"[{'ok' if c['ok'] else 'FAIL'}] {c['check']}: {c['detail']}" for c in checks
    ]
    code = emit(args, "doctor", {"checks": checks}, lines)
    return code if all(c["ok"] for c in checks) or args.json else 0


def function_stats(tree):
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            length = node.end_lineno - node.lineno + 1
            branches = sum(
                isinstance(
                    n,
                    (
                        ast.If,
                        ast.For,
                        ast.While,
                        ast.Try,
                        ast.BoolOp,
                        ast.ExceptHandler,
                        ast.comprehension,
                    ),
                )
                for n in ast.walk(node)
            )
            yield node.name, node.lineno, length, branches + 1


def cmd_report_quality(args):
    repo = rules.Repository(root_of())
    rows = []
    docs = 0
    for name in repo.files:
        if name.startswith(HISTORICAL):
            continue
        if name.endswith(".md"):
            docs += 1
        if not name.endswith((".nix", ".py", ".sh", ".md")):
            continue
        text = repo.text(name)
        lines = text.count("\n") + 1
        if lines > 800:
            rows.append(
                {"kind": "file-size", "path": name, "value": lines, "threshold": 800}
            )
        if name.endswith(".py"):
            try:
                tree = ast.parse(text)
            except SyntaxError:
                continue
            for fn, line, length, complexity in function_stats(tree):
                if length > 100:
                    rows.append(
                        {
                            "kind": "function-length",
                            "path": f"{name}:{line}",
                            "name": fn,
                            "value": length,
                            "threshold": 100,
                        }
                    )
                if complexity > 15:
                    rows.append(
                        {
                            "kind": "complexity",
                            "path": f"{name}:{line}",
                            "name": fn,
                            "value": complexity,
                            "threshold": 15,
                        }
                    )
    unresolved = sum(1 for e in repo.nix_edges() if e.status == "dynamic")
    rows.sort(key=lambda r: (-r["value"], r["path"]))
    shown, paging = page(rows, args)
    lines = ["advisory only; none of these is a hard limit"]
    lines += [
        f"  {r['kind']:15} {r['value']:5} (> {r['threshold']}) {r['path']}"
        for r in shown
    ]
    lines += [
        f"unresolved dynamic Nix edges: {unresolved}",
        f"documentation files: {docs}",
    ]
    data = {
        "findings": shown,
        "unresolvedEdges": unresolved,
        "docs": docs,
        "advisory": True,
    }
    return emit(args, "report-quality", data, lines, paging)


def parser():
    top = argparse.ArgumentParser(
        prog="repo",
        description="Read-only repository discovery. No network, builds or receipts.",
    )
    sub = top.add_subparsers(dest="command", required=True)

    def command(name, func, help_text):
        p = sub.add_parser(name, help=help_text, description=help_text)
        p.add_argument("--json", action="store_true", help="versioned JSON on stdout")
        p.add_argument("--limit", type=int, default=DEFAULT_LIMIT, help="rows per page")
        p.add_argument("--offset", type=int, default=0, help="first row")
        p.set_defaults(func=func)
        return p

    command(
        "map", cmd_map, "semantic routes: entry, owner, interface, focused checks"
    ).add_argument("--domain")
    p = command(
        "files", cmd_files, "tracked files of a domain by source/test/docs/evidence"
    )
    p.add_argument("domain")
    p.add_argument(
        "--include-history",
        action="store_true",
        help="include bulky historical evidence",
    )
    p = command("imports", cmd_imports, "static imports of a file or directory")
    p.add_argument("path")
    p.add_argument("--reverse", action="store_true", help="who imports PATH")
    command(
        "targets", cmd_targets, "validation targets from the catalogue"
    ).add_argument("--domain")
    p = command("affected", cmd_affected, "checks selected for a change, with reasons")
    p.add_argument("--base", default="main")
    p.add_argument("--head", default="HEAD")
    p.add_argument(
        "--dirty",
        action="store_true",
        help="preview the working tree instead of a commit diff",
    )
    command("doctor", cmd_doctor, "local prerequisites and hygiene")
    command("report-quality", cmd_report_quality, "advisory size and complexity report")
    return top


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        return args.func(args)
    except UsageError as error:
        print(f"repo: {error}", file=sys.stderr)
        return 2
