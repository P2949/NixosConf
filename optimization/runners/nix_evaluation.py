"""Nix-evaluation experiment CLI (`run`, `verify`) and the import facade for its modules.

The implementation lives in nix_evaluation_{util,admission,observation,run,verify,identity}.py;
this file keeps the original command line and the original import names.
"""

import argparse
import json
from pathlib import Path
import subprocess
import sys

from nix_evaluation_admission import validate_corpus, validate_libraries  # noqa: F401
from nix_evaluation_identity import support_modules  # noqa: F401
from nix_evaluation_observation import execute_observation, process_binding  # noqa: F401
from nix_evaluation_run import run
from nix_evaluation_util import command, digest, now  # noqa: F401
from nix_evaluation_verify import verify


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    subparsers = parser.add_subparsers(dest="action", required=True)
    run_parser = subparsers.add_parser("run")
    for name in ("specification", "build", "output", "repository"):
        run_parser.add_argument(name, type=Path)
    verify_parser = subparsers.add_parser("verify")
    verify_parser.add_argument("output", type=Path)
    args = parser.parse_args()
    try:
        if args.action == "run":
            run(args.specification, args.build, args.output, args.repository)
        else:
            print(json.dumps(verify(args.output), indent=2, sort_keys=True))
    except (
        ValueError,
        KeyError,
        TypeError,
        OSError,
        subprocess.SubprocessError,
    ) as error:
        print(f"Experiment refused or failed: {error}", file=sys.stderr)
        sys.exit(1)
