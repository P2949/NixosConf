"""Run architecture checks: `python -m repository check NAME|all [ROOT]`."""

import argparse
import sys

from . import rules


def main(argv=None):
    parser = argparse.ArgumentParser(prog="repository", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    check = sub.add_parser("check", help="run one check or all of them")
    check.add_argument("name", choices=[*rules.CHECKS, "all"])
    check.add_argument("root", nargs="?", default=".")
    args = parser.parse_args(argv)
    repo = rules.Repository(args.root)
    names = list(rules.CHECKS) if args.name == "all" else [args.name]
    findings = [f for name in names for f in rules.CHECKS[name](repo)]
    for finding in findings:
        print(finding.render(), file=sys.stderr)
    return 1 if findings else 0
