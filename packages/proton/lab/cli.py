"""Private, isolated Proton experiments. No Steam account or prefix edits."""

import argparse
import json
import os
from pathlib import Path
import sys

from .execution import ROOT, probe, report, run
from .manifest import inventory, load_manifest


def main():
    parser = argparse.ArgumentParser(prog="proton-lab", description=__doc__)
    parser.add_argument(
        "--manifest",
        default=os.environ.get("PROTON_LAB_MANIFEST", "/etc/proton-lab.json"),
    )
    sub = parser.add_subparsers(dest="operation", required=True)
    sub.add_parser("inventory")
    sub.add_parser("probe")
    runner = sub.add_parser("run")
    runner.add_argument("--fork", required=True)
    runner.add_argument("--case", required=True)
    runner.add_argument("--target", required=True)
    runner.add_argument("--results", type=Path, default=ROOT / "results")
    runner.add_argument(
        "--fixture",
        action="store_true",
        help="Require the built-in fixture completion marker; report its target exit code",
    )
    runner.add_argument("--monitor")
    runner.add_argument("--timeout", type=int, default=180)
    runner.add_argument("target_args", nargs="*")
    reporter = sub.add_parser("report")
    reporter.add_argument("directory", type=Path)
    args = parser.parse_args()
    os.umask(0o077)
    if args.operation == "report":
        report(args.directory.expanduser())
        return 0
    manifest = load_manifest(args.manifest)
    if args.operation == "inventory":
        inventory(manifest)
    elif args.operation == "probe":
        print(json.dumps(probe(manifest), indent=2))
    else:
        return run(manifest, args)
    return 0


def run_cli():
    try:
        sys.exit(main())
    except (KeyError, ValueError, OSError) as e:
        sys.exit(str(e))
