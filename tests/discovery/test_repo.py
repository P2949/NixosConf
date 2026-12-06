"""scripts/repo against real small Git repositories: renames, deletes, spaces, history, ignored files."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]


class RepoFixture(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / "repo with space"
        self.root.mkdir()
        self.env = dict(
            os.environ,
            PYTHONDONTWRITEBYTECODE="1",
            PYTHONPATH=str(ROOT / "scripts"),
            REPO_ROOT=str(self.root),
            GIT_CONFIG_NOSYSTEM="1",
            GIT_CONFIG_GLOBAL=os.devnull,
            GIT_AUTHOR_NAME="T",
            GIT_AUTHOR_EMAIL="t@example.invalid",
            GIT_COMMITTER_NAME="T",
            GIT_COMMITTER_EMAIL="t@example.invalid",
        )
        self.git("init", "-b", "main")
        self.write(
            "modules/workstation/stutter/default.nix",
            "{ imports = [ ../../../packages/p ]; }\n",
        )
        self.write("packages/p/default.nix", "{}\n")
        self.write(
            "hosts/desktop/stutter/default.nix",
            "{ imports = [ ../../../modules/workstation/stutter ]; }\n",
        )
        self.write("docs/stutter.md", "# Stutter\n")
        self.write("docs/baselines/big/evidence.json", "{}\n")
        self.write("README.md", "# r\n")
        self.write(".gitignore", "ignored.log\n")
        self.git("add", ".")
        self.git("commit", "-m", "base")
        self.base = self.git("rev-parse", "HEAD").strip()

    def write(self, name, text):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)

    def git(self, *args):
        return subprocess.run(
            ["git", *args],
            cwd=self.root,
            env=self.env,
            capture_output=True,
            text=True,
            check=True,
        ).stdout

    def repo(self, *args, ok=True):
        result = subprocess.run(
            [sys.executable, "-m", "repository.run", *args],
            cwd=self.root,
            env=self.env,
            capture_output=True,
            text=True,
        )
        if ok:
            self.assertEqual(result.returncode, 0, result.stderr)
        return result


class DiscoveryTests(RepoFixture):
    def test_map_domain_text_and_json_stdout_is_clean(self):
        text = self.repo("map", "--domain", "stutter").stdout
        self.assertIn("services.stutterBounded", text)
        document = json.loads(self.repo("map", "--domain", "stutter", "--json").stdout)
        self.assertEqual(document["schema"], "repo/v1")
        self.assertEqual(document["data"]["domains"][0]["name"], "stutter")

    def test_unknown_domain_and_path_have_useful_errors(self):
        result = self.repo("map", "--domain", "nope", ok=False)
        self.assertEqual(result.returncode, 2)
        self.assertIn("known domains", result.stderr)
        result = self.repo("imports", "missing/file.nix", ok=False)
        self.assertEqual(result.returncode, 2)
        self.assertIn("unknown path", result.stderr)

    def test_files_omit_history_by_default_and_paginate(self):
        self.write("docs/baselines/x.md", "evidence\n")
        paths = [
            r["path"]
            for r in json.loads(self.repo("files", "stutter", "--json").stdout)["data"][
                "files"
            ]
        ]
        self.assertIn("modules/workstation/stutter/default.nix", paths)
        self.assertFalse([p for p in paths if "baselines" in p])
        page = json.loads(
            self.repo("files", "stutter", "--json", "--limit", "1").stdout
        )
        self.assertTrue(page["truncated"])
        self.assertEqual(page["returned"], 1)

    def test_python_imports_resolve_relative_from_imports_and_aliases(self):
        for name in ("output", "receipts", "selection", "policy"):
            self.write(f"tools/pkg/{name}.py", "")
        self.write("tools/pkg/__init__.py", "")
        self.write(
            "tools/pkg/runner.py",
            "from . import output, receipts\n"
            "from . import selection as selector\n"
            "from .policy import check\n"
            "import pkg.output as absolute\n",
        )
        self.git("add", ".")
        rows = json.loads(
            self.repo("imports", "tools/pkg/runner.py", "--json").stdout
        )["data"]["edges"]
        targets = {row["path"] for row in rows}
        self.assertTrue(
            {
                "tools/pkg/output.py",
                "tools/pkg/receipts.py",
                "tools/pkg/selection.py",
                "tools/pkg/policy.py",
            }
            <= targets,
            sorted(targets),
        )

    def test_imports_forward_and_reverse_resolve_directory_defaults(self):
        forward = self.repo("imports", "hosts/desktop/stutter").stdout
        self.assertIn("modules/workstation/stutter/default.nix:1", forward)
        reverse = self.repo("imports", "packages/p", "--reverse").stdout
        self.assertIn("modules/workstation/stutter/default.nix", reverse)
        self.assertIn("static analysis only", forward)

    def test_dynamic_edges_are_unknown(self):
        self.write("modules/dyn.nix", "{ x = builtins.readDir ./.; }\n")
        out = json.loads(self.repo("imports", "modules/dyn.nix", "--json").stdout)
        self.assertIn("unknown", [e["status"] for e in out["data"]["edges"]])

    def test_affected_handles_rename_delete_spaces_and_excludes_docs(self):
        self.git("mv", "packages/p", "packages/q")
        self.write("docs/new topic.md", "# n\n")
        self.git("rm", "-q", "README.md")
        self.write("odd dir/file name.nix", "{}\n")
        self.git("add", ".")
        self.git("commit", "-m", "change")
        out = json.loads(self.repo("affected", "--base", self.base, "--json").stdout)[
            "data"
        ]
        reasons = {r["path"]: r["kind"] for r in out["reasons"]}
        self.assertEqual(reasons["README.md"], "excluded")
        self.assertEqual(reasons["docs/new topic.md"], "excluded")
        self.assertEqual(reasons["packages/p/default.nix"], "selected")
        self.assertEqual(reasons["packages/q/default.nix"], "selected")
        self.assertEqual(reasons["odd dir/file name.nix"], "unknown")
        self.assertTrue(out["desktop"])
        self.assertTrue(out["basis"].startswith("commit diff"))

    def test_dirty_preview_is_labelled_and_ignores_ignored_files(self):
        self.write("ignored.log", "x")
        self.write("scratch.nix", "{}\n")
        out = json.loads(self.repo("affected", "--dirty", "--json").stdout)["data"]
        self.assertIn("dirty preview", out["basis"])
        self.assertEqual([r["path"] for r in out["reasons"]], ["scratch.nix"])

    def test_targets_filter_by_domain_and_report_quality_is_advisory(self):
        ids = [
            t["id"]
            for t in json.loads(
                self.repo("targets", "--domain", "proton", "--json").stdout
            )["data"]["targets"]
        ]
        self.assertEqual(ids, ["proton-lab"])
        self.write("big.py", "x = 1\n" * 900)
        report = json.loads(self.repo("report-quality", "--json").stdout)
        self.assertTrue(report["data"]["advisory"])
        self.assertTrue(any(f["path"] == "big.py" for f in report["data"]["findings"]))

    def test_doctor_reports_without_privileged_inspection(self):
        document = json.loads(self.repo("doctor", "--json").stdout)
        names = {c["check"] for c in document["data"]["checks"]}
        self.assertTrue(
            {"hooks:path", "receipts:location", "tree:clean", "kvm"} <= names
        )

    def test_bounded_text_output(self):
        for i in range(200):
            self.write(f"modules/workstation/stutter/f{i:03}.nix", "{}\n")
        text = self.repo("files", "stutter", "--limit", "500").stdout
        self.assertLessEqual(len(text), 16384 + 200)


class FrozenControlTests(RepoFixture):
    def record(self, **overrides):
        """Commit a frozen-control record and tag it, as the protected tag does."""
        self.write("flake.lock", "{}\n")
        self.git("add", ".")
        self.git("commit", "-m", "frozen")
        self.git("tag", "-a", "-m", "frozen", "stock-v1")
        import hashlib

        values = dict(
            tag="stock-v1",
            tagObject=self.git("rev-parse", "refs/tags/stock-v1").strip(),
            revision=self.git("rev-parse", "HEAD").strip(),
            tree=self.git("rev-parse", "HEAD^{tree}").strip(),
            lockSha256=hashlib.sha256(b"{}\n").hexdigest(),
        )
        values.update(overrides)
        body = "".join(f'  {k} = "{v}";\n' for k, v in values.items())
        self.write("optimization/control/stock.nix", "{\n" + body + "}\n")

    def check(self):
        sys.path.insert(0, str(ROOT / "scripts"))
        from repository import discovery

        return discovery.frozen_control(self.root)

    def test_matching_record_is_accepted(self):
        self.record()
        ok, detail = self.check()
        self.assertTrue(ok, detail)

    def test_each_wrong_field_is_rejected_by_name(self):
        for field in ("tagObject", "tree", "revision", "lockSha256"):
            with self.subTest(field=field):
                self.record(**{field: "0" * 40 if field != "lockSha256" else "0" * 64})
                ok, detail = self.check()
                self.assertFalse(ok)
                self.assertIn(field, detail)
                self.git("tag", "-d", "stock-v1")
                self.git("reset", "-q", "--hard", self.base)

    def test_absent_tag_is_reported_not_failed(self):
        self.write(
            "optimization/control/stock.nix",
            '{\n  tag = "missing-tag";\n}\n',
        )
        ok, detail = self.check()
        self.assertTrue(ok)
        self.assertIn("not present locally", detail)


class EntryPointIsolationTests(unittest.TestCase):
    """A checkout-local module must never shadow the implementation `scripts/repo` pins."""

    def test_working_directory_modules_do_not_shadow_the_repository_package(self):
        with tempfile.TemporaryDirectory() as temp:
            shadow = Path(temp) / "repository"
            shadow.mkdir()
            (shadow / "__init__.py").write_text("")
            (shadow / "run.py").write_text("print('SHADOWED')\n")
            result = subprocess.run(
                [str(ROOT / "scripts" / "repo"), "--help"],
                cwd=temp,
                env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"),
                capture_output=True,
                text=True,
            )
        self.assertNotIn("SHADOWED", result.stdout + result.stderr)
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
