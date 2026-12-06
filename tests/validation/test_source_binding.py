"""Exercise admission with real temporary Git repositories and simulated Nix stages."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from fixtures import ValidationFixture


class SourceBindingTests(ValidationFixture):
    def test_transient_edits_cannot_change_qualified_source(self):
        # This fake Nix records the source revision each command actually addresses.
        # Dirty the checkout during fast, then restore it after the desktop build.
        executable = self.bin / "nix"
        executable.write_text(
            "#!"
            + sys.executable
            + "\n"
            + "\n".join(
                [
                    "import json, subprocess, sys",
                    "from pathlib import Path",
                    "from urllib.parse import parse_qs, urlsplit",
                    "args = sys.argv[1:]",
                    "if args == ['--version']: print('test-nix-version'); sys.exit(0)",
                    "ref = args[2] if args[0] == 'flake' else args[1]",
                    "parsed = urlsplit(ref.split('#')[0])",
                    "assert parsed.scheme == 'git+file'",
                    "rev = parse_qs(parsed.query)['rev'][0]",
                    "source = subprocess.check_output(['git', 'show', rev + ':flake.lock'], text=True)",
                    "with Path('.git/stage-sources.jsonl').open('a') as log: log.write(json.dumps({'ref': ref, 'revision': rev, 'source': source, 'checkout': Path('flake.lock').read_text()}) + '\\n')",
                    "if args[0] == 'flake': Path('flake.lock').write_text('{\"transient_change\":true}')",
                    "if ref.endswith('#nixosConfigurations.desktop.config.system.build.toplevel'): Path('flake.lock').write_text('{}')",
                ]
            )
            + "\n"
        )
        self.validate("full")
        self.validate("require-receipt", "full", self.sha)
        stages = [
            json.loads(line)
            for line in (self.root / ".git/stage-sources.jsonl")
            .read_text()
            .splitlines()
        ]
        self.assertEqual(len(stages), 14)
        self.assertTrue(
            all(
                stage["revision"] == self.sha and stage["source"] == "{}"
                for stage in stages
            )
        )
        self.assertTrue(all(stage["checkout"] != "{}" for stage in stages[1:]))
        self.assertEqual((self.root / "flake.lock").read_text(), "{}")

    def test_bootstrap_exact_refs_and_transient_edits(self):
        self.env["FAIL_STAGE"] = "yes"
        for mode in ("fast", "affected", "full", "all"):
            self.bootstrap(mode, ok=False)
            record = self.bootstrap_records()[-1]
            self.assertEqual(record["revision"], self.sha)
            self.assertEqual(
                record["ref"],
                f"git+file://{self.root}?rev={self.sha}&allRefs=1#validation",
            )
            self.assertIn("--no-write-lock-file", record["args"])
            self.assertEqual(record["args"][record["args"].index("--builders") + 1], "")
            self.assertNotIn("--inputs-from", record["args"])
            self.assertFalse(
                any(
                    "validation" in arg.split("/")[-1].split(".")
                    and arg.endswith(".py")
                    for arg in record["args"]
                )
            )
        self.env.pop("FAIL_STAGE")
        self.env["BOOTSTRAP_EDIT"] = "yes"
        self.bootstrap("fast")
        self.assertEqual(self.bootstrap_records()[-1]["revision"], self.sha)
        self.assertEqual(self.cmd("git", "status", "--porcelain").stdout, "")

    def test_bootstrap_rejects_unsupported_repository_path(self):
        with tempfile.TemporaryDirectory() as directory:
            destination = Path(directory) / "repo with space"
            self.cmd(
                "git", "clone", "--quiet", "--shared", str(self.root), str(destination)
            )
            result = subprocess.run(
                ["sh", "scripts/validate", "fast"],
                cwd=destination,
                env=self.env,
                text=True,
                capture_output=True,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("Unsupported repository path", result.stderr)
            self.assertFalse((destination / ".git/bootstrap.jsonl").exists())

    def test_embedded_revision_is_mandatory_and_exact(self):
        for revision in ("", "dirty", self.sha[:12], "0" * 40):
            env = dict(self.env, NIXOSCONF_VALIDATOR_REV=revision)
            self.cmd(
                sys.executable,
                "-m",
                "validation",
                "fast",
                env=env,
                ok=False,
            )
        env = dict(self.env)
        env.pop("NIXOSCONF_VALIDATOR_REV", None)
        self.cmd(sys.executable, "-m", "validation", "fast", env=env, ok=False)


if __name__ == "__main__":
    unittest.main()
