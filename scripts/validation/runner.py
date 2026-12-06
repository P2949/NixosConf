"""Canonical local validation and exact-commit admission."""

import argparse
import fcntl
from datetime import datetime, timezone
import json
import os
import re
import signal
import socket
import subprocess
import sys

sys.dont_write_bytecode = True


from . import output, receipts  # noqa: E402
from . import selection as selector  # noqa: E402


def now():
    return datetime.now(timezone.utc).isoformat()


def stage_result(name, status, evidence):
    if name == "stock-contamination-negative":
        if (
            status not in {1, 100}
            or evidence is None
            or not evidence.marker
            or not evidence.fixture
        ):
            raise ValueError(
                "negative fixture did not prove forbidden-dependency rejection"
            )
        return dict(
            name=name,
            result="PASS",
            expected_failure=True,
            exit_code=status,
            diagnostic="forbidden-dependency",
        )
    if status:
        raise ValueError("stage failed: " + name)
    return dict(name=name, result="PASS")


def terminate(process):
    """Stop only the stage process group this runner started."""
    if process.poll() is not None:
        return
    for sig, wait in ((signal.SIGTERM, 15), (signal.SIGKILL, None)):
        try:
            os.killpg(process.pid, sig)
        except ProcessLookupError:
            return
        try:
            process.wait(timeout=wait)
            return
        except subprocess.TimeoutExpired:
            continue


def execute(name, command, logdir, verbose):
    """Run one stage: complete private log, concise console, bounded failure tail."""
    log_path = logdir / (name + ".log")
    recorder = output.StageRecorder(
        name, log_path, verbose, evidence=name == "stock-contamination-negative"
    )
    started = output.announce(name)
    with log_path.open("w") as log:
        log.write(json.dumps(command) + "\n")
        log.flush()
        process = subprocess.Popen(
            command,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            errors="replace",
            start_new_session=True,
        )
        try:
            recorder.consume(process.stdout, log)
            status = process.wait()
        except BaseException:
            terminate(process)
            raise
        finally:
            process.stdout.close()
    try:
        result = stage_result(name, status, recorder.evidence)
    except ValueError:
        output.finish(name, started, "FAIL")
        print(recorder.failure_report(), file=sys.stderr)
        raise
    output.finish(name, started, "PASS")
    return result


def acquire_lock(commit, mode):
    """Serialize validation of the same commit and mode; concurrent admission fails closed."""
    directory = receipts.metadata() / "locks"
    directory.mkdir(parents=True, exist_ok=True)
    handle = (directory / f"{commit}-{mode}.lock").open("w")
    try:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        handle.close()
        raise ValueError(
            f"another validation of {commit[:12]} in mode {mode} is already running"
        ) from None
    return handle


def on_sigterm(signum, frame):
    raise SystemExit(128 + signum)


def run(mode, base=None, head="HEAD", verbose=False):
    fast = [
        "nix",
        "flake",
        "check",
        "--no-write-lock-file",
        "--print-build-logs",
        "--builders",
        "",
        "--max-jobs",
        "2",
        "--cores",
        "2",
    ]
    signal.signal(signal.SIGTERM, on_sigterm)
    if mode == "fast":
        head_commit = receipts.git("rev-parse", "HEAD")
        lock = acquire_lock(head_commit, "fast")
        logdir = (
            receipts.metadata()
            / "logs"
            / head_commit
            / ("fast-" + now().replace(":", "-"))
        )
        logdir.mkdir(parents=True, exist_ok=True)
        execute("fast", fast, logdir, verbose)
        lock.close()
        return
    receipts.clean()
    source = receipts.identity(head)
    if source["commit"] != receipts.git("rev-parse", "HEAD"):
        raise ValueError("--head must be the checked-out commit")
    if mode == "affected":
        base = (
            receipts.git("rev-parse", "--verify", base + "^{commit}")
            if base
            else receipts.git("merge-base", head, "main")
        )
        paths = subprocess.check_output(
            ["git", "diff", "--no-renames", "--name-only", "-z", base, source["commit"]]
        )
        selected = selector.select(paths.decode().split("\0"), "affected")
    else:
        selected = selector.select([], "full")
    lock = acquire_lock(source["commit"], mode)
    destination = receipts.receipt_path(mode, source["commit"])
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.unlink(missing_ok=True)
    logdir = receipts.metadata() / "logs" / source["commit"]
    logdir.mkdir(parents=True, exist_ok=True)
    started = now()
    data = dict(
        source,
        mode=mode,
        base=base,
        **selected,
        started=started,
        nix_version=subprocess.check_output(["nix", "--version"], text=True).strip(),
        nixos_version=subprocess.check_output(["nixos-version"], text=True).strip(),
        hostname=socket.gethostname(),
        stages=[],
    )
    # Pin Nix to committed Git content, independently of concurrent checkout edits.
    fast.insert(3, source["source_ref"])
    commands = [("fast", fast)]
    targets = selected["targets"] + (
        ["nixosConfigurations.desktop.config.system.build.toplevel"]
        if selected["desktop"]
        else []
    )
    if mode == "all":
        targets += selector.EXTRA
    for target in targets:
        name = "desktop" if target.startswith("nixosConfigurations.") else target
        commands.append(
            (
                name,
                [
                    "nix",
                    "build",
                    source["source_ref"] + "#" + target,
                    "--no-link",
                    "--no-write-lock-file",
                    "--print-build-logs",
                    "--builders",
                    "",
                    "--max-jobs",
                    "1",
                    "--cores",
                    "2",
                ],
            )
        )
    logdir = logdir / (mode + "-" + started.replace(":", "-"))
    logdir.mkdir(parents=True, exist_ok=True)
    for name, command in commands:
        data["stages"].append(execute(name, command, logdir, verbose))
    print("logs: " + str(logdir))
    receipts.clean()
    if receipts.identity("HEAD") != source:
        raise ValueError("source changed during validation")
    data.update(finished=now(), result="PASS")
    temporary = destination.with_suffix(".tmp")
    temporary.write_text(json.dumps(data, indent=2) + "\n")
    os.replace(temporary, destination)
    receipts.require(mode, source["commit"], selector)
    lock.close()
    print("PASS receipt: " + str(destination))


def check_validator_revision(expected):
    embedded = os.environ.get("NIXOSCONF_VALIDATOR_REV", "")
    if not re.fullmatch(r"(?:[0-9a-f]{40}|[0-9a-f]{64})", embedded):
        raise ValueError("validator requires an embedded canonical Git commit SHA")
    if receipts.git("rev-parse", "--verify", embedded + "^{commit}") != embedded:
        raise ValueError("validator revision is not canonical")
    if embedded != receipts.git("rev-parse", "--verify", expected + "^{commit}"):
        raise ValueError("validator revision differs from the operation's commit")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--verbose", action="store_true", help="stream complete stage output"
    )
    sub = parser.add_subparsers(dest="mode", required=True)
    for mode in ("fast", "affected", "full", "all"):
        child = sub.add_parser(mode)
        if mode == "affected":
            child.add_argument("--base")
            child.add_argument("--head", default="HEAD")
    child = sub.add_parser("require-receipt")
    child.add_argument("required", choices=["affected", "full", "all"])
    child.add_argument("commit")
    child.add_argument("--base")
    args = parser.parse_args()
    os.chdir(receipts.git("rev-parse", "--show-toplevel"))
    check_validator_revision(args.commit if args.mode == "require-receipt" else "HEAD")
    if args.mode == "require-receipt":
        receipts.require(args.required, args.commit, selector, args.base)
    else:
        run(
            args.mode,
            getattr(args, "base", None),
            getattr(args, "head", "HEAD"),
            args.verbose,
        )


def entry():
    try:
        main()
    except (
        ValueError,
        KeyError,
        TypeError,
        OSError,
        subprocess.CalledProcessError,
    ) as error:
        sys.exit(str(error))
