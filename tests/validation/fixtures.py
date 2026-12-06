"""Exercise admission with real temporary Git repositories and simulated Nix stages."""

import json
import textwrap
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]


class ValidationFixture(unittest.TestCase):
    """Real temporary Git repository with a simulated Nix; subclasses add the scenarios."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        shutil.copytree(ROOT / "scripts", self.root / "scripts")
        shutil.copytree(ROOT / ".githooks", self.root / ".githooks")
        # Nix-store sources are read-only; fixtures that edit or remove files must be writable.
        for tree in (self.root / "scripts", self.root / ".githooks"):
            for path in [tree, *tree.rglob("*")]:
                path.chmod(path.stat().st_mode | 0o200)
        (self.root / "flake.lock").write_text("{}")
        self.env = dict(
            os.environ,
            PYTHONDONTWRITEBYTECODE="1",
            GIT_CONFIG_NOSYSTEM="1",
            GIT_CONFIG_GLOBAL=os.devnull,
            GIT_AUTHOR_NAME="Test",
            GIT_AUTHOR_EMAIL="test@example.invalid",
            GIT_COMMITTER_NAME="Test",
            GIT_COMMITTER_EMAIL="test@example.invalid",
            PYTHONPATH=str(self.root / "scripts"),
        )
        self.cmd("git", "init", "-b", "main")
        self.cmd("git", "add", ".")
        self.cmd("git", "commit", "-m", "initial")
        self.sha = self.cmd("git", "rev-parse", "HEAD").stdout.strip()
        self.bin = self.root / ".git" / "test-bin"
        self.bin.mkdir()
        fake_nix = textwrap.dedent(r"""            import json
            import os
            from pathlib import Path
            import subprocess
            import sys
            from urllib.parse import parse_qs, urlsplit

            args = sys.argv[1:]
            if not args or args == ["--version"]:
                print("test-version")
                sys.exit(0)
            if args[0] == "run":
                ref = next(arg for arg in args if arg.startswith("git+file:"))
                rev = parse_qs(urlsplit(ref.split("#")[0]).query)["rev"][0]
                with Path(".git/bootstrap.jsonl").open("a") as log:
                    log.write(json.dumps({"args": args, "ref": ref, "revision": rev}) + "\n")
                snapshot = Path(".git/fake-apps") / rev
                snapshot.mkdir(parents=True, exist_ok=True)
                names = subprocess.check_output(["git", "ls-tree", "-r", "--name-only", rev, "scripts/validation"], text=True).split()
                for name in names:
                    target = snapshot / name.removeprefix("scripts/")
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(subprocess.check_output(["git", "show", rev + ":" + name]))
                originals = {}
                if os.environ.get("BOOTSTRAP_EDIT"):
                    for name in ("flake.lock", "scripts/validation/runner.py", "scripts/validation/receipts.py"):
                        path = Path(name)
                        originals[path] = path.read_bytes()
                        path.write_text("transient checkout content, never authoritative")
                try:
                    env = dict(os.environ, NIXOSCONF_VALIDATOR_REV=rev, PYTHONPATH=str(snapshot))
                    status = subprocess.run([sys.executable, "-m", "validation", *args[args.index("--") + 1:]], env=env).returncode
                finally:
                    for path, content in originals.items():
                        path.write_bytes(content)
                sys.exit(status)
            def noise():
                for i in range(int(os.environ.get("NOISY_LINES", "0"))):
                    print(f"noise line {i}")
                if os.environ.get("HUGE_LINE"):
                    sys.stdout.write("x" * int(os.environ["HUGE_LINE"]) + "\n")
                sys.stdout.flush()

            if os.environ.get("SLEEP_STAGE"):
                Path(".git/child.pid").write_text(str(os.getpid()))
                import time

                time.sleep(int(os.environ["SLEEP_STAGE"]))
            if os.environ.get("MUTATE_SOURCE"):
                Path(os.environ["MUTATE_SOURCE"]).write_text("modified while validating\n")
            noise()
            if args[0] == "build" and args[1].endswith("#stock-contamination-negative"):
                behavior = os.environ.get("NEGATIVE_BEHAVIOR", "expected")
                if behavior == "expected":
                    print("System closure /nix/store/aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa-nixos-system-fixture contains the following disallowed paths:")
                    print("/nix/store/bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb-nixos-opt-pgo-fixture")
                    noise()
                    sys.exit(int(os.environ.get("NEGATIVE_STATUS", "1")))
                if behavior == "unrelated":
                    print("unrelated build failure")
                    sys.exit(1)
                sys.exit(0)
            sys.exit(1 if os.environ.get("FAIL_STAGE") == "yes" else 0)
        """)
        for name in ("nix", "nixos-version"):
            script = self.bin / name
            script.write_text("#!" + sys.executable + "\n" + fake_nix)
            script.chmod(0o755)
        self.env["PATH"] = str(self.bin) + os.pathsep + os.environ["PATH"]

    def cmd(self, *args, ok=True, input=None, env=None):
        result = subprocess.run(
            args,
            cwd=self.root,
            env=self.env if env is None else env,
            text=True,
            input=input,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        if ok:
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        else:
            self.assertNotEqual(result.returncode, 0, result.stdout + result.stderr)
        return result

    def validate(self, *args, **kw):
        requested = args[2] if args[0] == "require-receipt" else "HEAD"
        revision = self.cmd("git", "rev-parse", requested + "^{commit}").stdout.strip()
        env = dict(self.env, NIXOSCONF_VALIDATOR_REV=revision)
        return self.cmd(sys.executable, "-m", "validation", *args, env=env, **kw)

    def bootstrap(self, *args, **kw):
        return self.cmd("sh", "scripts/validate", *args, **kw)

    def bootstrap_records(self):
        return [
            json.loads(line)
            for line in (self.root / ".git/bootstrap.jsonl").read_text().splitlines()
        ]

    def receipt(self, mode, sha=None):
        return (
            self.root
            / ".git/local-validation/receipts"
            / (sha or self.sha)
            / (mode + ".json")
        )

    def hook(self, branch, ok):
        self.cmd(
            "sh",
            ".githooks/pre-push",
            input=f"refs/heads/main {self.sha} refs/heads/{branch} {'0' * 40}\n",
            ok=ok,
        )

    def head(self):
        return self.cmd("git", "rev-parse", "HEAD").stdout.strip()

    def push_hook(self, sha, branch="feature", remote_sha="0" * 40, ok=True):
        return self.cmd(
            "sh",
            ".githooks/pre-push",
            input=f"refs/heads/{branch} {sha} refs/heads/{branch} {remote_sha}\n",
            ok=ok,
        )

    def feature_with_change(self):
        self.cmd("git", "checkout", "-b", "feature")
        path = self.root / "home/p2949/change.py"
        path.parent.mkdir(parents=True)
        path.write_text("print('change')\n")
        self.cmd("git", "add", ".")
        self.cmd("git", "commit", "-m", "feature change")
        return self.head()
