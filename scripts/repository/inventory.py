"""Repository file inventory: Git-tracked when a repository is present, else a bounded walk."""

import os
from pathlib import Path
import subprocess

SKIPPED = {".git", "result", "__pycache__", ".ruff_cache", "node_modules", "target"}


def source_files(root):
    """Repo-relative POSIX paths of source files; never follows symlinks out of the root."""
    root = Path(root)
    if (root / ".git").exists():
        raw = subprocess.check_output(
            [
                "git",
                "-C",
                str(root),
                "ls-files",
                "-z",
                "--cached",
                "--others",
                "--exclude-standard",
            ]
        )
        names = [n for n in raw.decode().split("\0") if n]
        return sorted(
            n
            for n in names
            if (root / n).exists()
            and not (root / n).is_symlink()
            or (root / n).is_symlink()
            and inside(root, root / n)
        )
    found = []
    for directory, dirs, files in os.walk(root):
        dirs[:] = sorted(d for d in dirs if d not in SKIPPED)
        for name in sorted(files):
            path = Path(directory, name)
            if path.is_symlink() and not inside(root, path):
                continue
            found.append(path.relative_to(root).as_posix())
    return sorted(found)


def all_paths(root):
    """Every path name a packaged or checked-out source tree carries, for the hygiene check.

    Unlike source_files this skips nothing but `.git`: prohibited caches and build-result links
    must stay visible even where discovery ignores them. Symlinks are listed, never followed.
    """
    root = Path(root)
    if (root / ".git").exists():
        raw = subprocess.check_output(
            [
                "git",
                "-C",
                str(root),
                "ls-files",
                "-z",
                "--cached",
                "--others",
                "--exclude-standard",
            ]
        )
        return sorted({n for n in raw.decode().split("\0") if n})
    found = []
    for directory, dirs, files in os.walk(root, followlinks=False):
        dirs[:] = sorted(d for d in dirs if d != ".git")
        base = Path(directory)
        for name in files + [d for d in dirs if (base / d).is_symlink()]:
            found.append((base / name).relative_to(root).as_posix())
    return sorted(found)


def inside(root, path):
    try:
        return Path(os.path.realpath(path)).is_relative_to(os.path.realpath(root))
    except OSError:
        return False


def area(path):
    """Structural area of a repo-relative path."""
    head = path.split("/", 1)[0]
    if head in {"flake.nix", "flake.lock"} or head == "flake":
        return "flake"
    if "/" not in path:
        return "root"
    return head
