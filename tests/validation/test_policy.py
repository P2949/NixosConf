"""Exercise admission with real temporary Git repositories and simulated Nix stages."""

import importlib.util
from pathlib import Path
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]


class PolicyTests(unittest.TestCase):
    def test_remote_infrastructure_and_history(self):
        spec = importlib.util.spec_from_file_location(
            "policy", ROOT / "scripts/validation/policy.py"
        )
        policy = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(policy)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "history.md").write_text("GITHUB_ACTIONS workflow_dispatch")
            for name in [
                "docs/history/old.yml",
                "docs/reports/old.yaml",
                "docs/baselines/old.nix",
                "optimization/results/old.yml",
            ]:
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("GITHUB_ACTIONS workflow_dispatch")
            cache = root / "scripts/__pycache__/old.pyc"
            cache.parent.mkdir(parents=True)
            cache.write_bytes(b"GITHUB_ACTIONS workflow_dispatch")
            self.assertEqual(policy.violations(root), [])
            for name in policy.FORBIDDEN_PATHS:
                for target in (name, name + "/config"):
                    path = root / target
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.touch()
                    self.assertTrue(policy.violations(root), target)
                    path.unlink()
                    if target != name:
                        path.parent.rmdir()
            self.assertEqual(
                {
                    ".github/workflows",
                    ".github/actions",
                    ".gitlab-ci.yml",
                    ".gitlab-ci.yaml",
                    ".circleci",
                    ".travis.yml",
                    "azure-pipelines.yml",
                    "Jenkinsfile",
                    ".buildkite",
                    ".drone.yml",
                    ".woodpecker",
                    "bitbucket-pipelines.yml",
                },
                set(policy.FORBIDDEN_PATHS),
            )
            for token in policy.TOKENS:
                for name in ("scripts/test.sh", "hosts/host.nix", "tools/job.json"):
                    path = root / name
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_text("x " + token + " y")
                    self.assertTrue(policy.violations(root), token + " in " + name)
                    path.unlink()
            for text in (
                "steps:\n  - uses: owner/action@v1\n",
                "steps:\n  - uses: actions/checkout@v4\n",
                "steps:\n  - uses: some-org/some-action@0123abc\n",
            ):
                path = root / "config/steps.yaml"
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(text)
                self.assertTrue(policy.violations(root), text)
                path.unlink()

    def test_legitimate_github_use_and_fixtures_are_accepted(self):
        spec = importlib.util.spec_from_file_location(
            "policy", ROOT / "scripts/validation/policy.py"
        )
        policy = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(policy)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "flake.nix").write_text(
                'inputs.nixpkgs.url = "github:NixOS/nixpkgs";'
            )
            (root / ".github").mkdir()
            (root / ".github/CODEOWNERS").write_text("* @owner")
            (root / "notes.md").write_text("runs-on: GITHUB_ACTIONS ${{ github.sha }}")
            (root / "local.yaml").write_text("steps:\n  - uses: ./local/action\n")
            for name in ("target", "node_modules", ".llm-runs", "dist", "result"):
                path = root / name / "x.sh"
                path.parent.mkdir()
                path.write_text("GITHUB_ACTIONS")
            for name in (
                "scripts/validation/policy.py",
                "tests/validation/test_policy.py",
            ):
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("GITHUB_ACTIONS runs-on:")
            self.assertEqual(policy.violations(root), [])


if __name__ == "__main__":
    unittest.main()
