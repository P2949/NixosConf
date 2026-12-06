"""Small shared helpers for the Nix-evaluation runner modules."""

from datetime import datetime, timezone
import hashlib
import subprocess


def now():
    return datetime.now(timezone.utc).isoformat()


def digest(path):
    value = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            value.update(block)
    return value.hexdigest()


def command(argv, **kwargs):
    return subprocess.run(
        argv, check=True, text=True, capture_output=True, **kwargs
    ).stdout.strip()
