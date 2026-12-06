"""Exercise admission with real temporary Git repositories and simulated Nix stages."""

import importlib.util
import os
from pathlib import Path
import sys
import unittest

from fixtures import ROOT, ValidationFixture


class HookTests(ValidationFixture):
    def test_non_head_hook_uses_pushed_validator(self):
        self.bootstrap("affected")
        self.bootstrap("full")
        (self.root / "README.md").write_text("newer commit")
        self.cmd("git", "add", ".")
        self.cmd("git", "commit", "-m", "newer")
        newer = self.cmd("git", "rev-parse", "HEAD").stdout.strip()
        self.assertNotEqual(newer, self.sha)
        # The existing hook sends self.sha while HEAD is the newer commit.
        for branch, mode in (("feature", "affected"), ("main", "full")):
            self.hook(branch, True)
            record = self.bootstrap_records()[-1]
            self.assertEqual(record["revision"], self.sha)
            expected = ["require-receipt", mode, self.sha]
            if mode == "affected":
                # The hook binds feature receipts to the merge base with local main.
                expected += ["--base", self.sha]
            self.assertEqual(record["args"][-len(expected) :], expected)
        # A direct caller cannot substitute HEAD's validator for the requested SHA.
        env = dict(self.env, NIXOSCONF_VALIDATOR_REV=newer)
        self.cmd(
            sys.executable,
            "-m",
            "validation",
            "require-receipt",
            "full",
            self.sha,
            env=env,
            ok=False,
        )

    def test_setup_idempotent(self):
        self.cmd("sh", "scripts/setup-local-validation")
        self.cmd("sh", "scripts/setup-local-validation")
        self.assertEqual(
            self.cmd("git", "config", "core.hooksPath").stdout.strip(), ".githooks"
        )

    def test_pre_commit_runs_policy_and_formatting_and_nothing_heavier(self):
        log = self.root / ".git/nix-calls"
        nix = self.bin / "nix"
        nix.write_text(
            '#!/bin/sh\necho "$*" >> "$NIX_CALL_LOG"\n'
            'if [ "$1" = "shell" ]; then\n shift\n'
            ' while [ "$1" != "--command" ]; do shift; done\n shift\n exec "$@"\nfi\n'
            '[ "${FAIL_FMT:-}" != "yes" ]\n'
        )
        nix.chmod(0o755)
        os.symlink(sys.executable, self.bin / "python3")
        self.env["NIX_CALL_LOG"] = str(log)
        self.cmd("sh", ".githooks/pre-commit")
        calls = log.read_text().splitlines()
        self.assertEqual(len(calls), 2)
        self.assertIn("nixpkgs#python3", calls[0])
        self.assertTrue(calls[1].startswith("fmt "))
        self.assertTrue(calls[1].endswith("-- --ci"))
        self.assertFalse(any("flake check" in call for call in calls))
        self.env["FAIL_FMT"] = "yes"
        self.cmd("sh", ".githooks/pre-commit", ok=False)
        del self.env["FAIL_FMT"]
        workflow = self.root / ".github/workflows/check.yml"
        workflow.parent.mkdir(parents=True)
        workflow.touch()
        result = self.cmd("sh", ".githooks/pre-commit", ok=False)
        self.assertIn("Remote CI is prohibited", result.stderr)

    def test_setup_requires_both_hooks_before_changing_git_config(self):
        for hook in ("pre-commit", "pre-push"):
            path = self.root / ".githooks" / hook
            mode = path.stat().st_mode
            path.chmod(0o644)
            self.cmd("sh", "scripts/setup-local-validation", ok=False)
            self.cmd("git", "config", "core.hooksPath", ok=False)
            path.unlink()
            self.cmd("sh", "scripts/setup-local-validation", ok=False)
            self.cmd("git", "config", "core.hooksPath", ok=False)
            path.write_text("#!/bin/sh\n")
            path.chmod(mode)
        self.cmd("sh", "scripts/setup-local-validation")
        self.assertEqual(
            self.cmd("git", "config", "core.hooksPath").stdout.strip(), ".githooks"
        )


class LocalCiDispatchTests(unittest.TestCase):
    def test_every_command_maps_to_the_canonical_orchestrator(self):
        spec = importlib.util.spec_from_file_location(
            "local_ci", ROOT / "scripts/local-ci.py"
        )
        local_ci = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(local_ci)
        seen = []
        local_ci.subprocess.call = lambda argv, cwd=None: seen.append(argv) or 0
        for argv in (["fast"], ["changed"], ["changed", "--base", "HEAD~1"], ["full"]):
            self.assertEqual(local_ci.main(argv), 0)
        self.assertEqual(
            [[Path(a).name for a in call[:2]] + call[2:] for call in seen],
            [
                ["validate", "fast"],
                ["validate", "affected"],
                ["validate", "affected", "--base", "HEAD~1"],
                ["validate", "full"],
            ],
        )
        local_ci.main(["policy"])
        local_ci.main(["setup"])
        self.assertTrue(seen[-2][1].endswith("validation/policy.py"))
        self.assertTrue(seen[-1][0].endswith("setup-local-validation"))


if __name__ == "__main__":
    unittest.main()
