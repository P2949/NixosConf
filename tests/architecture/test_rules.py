"""Fixture repositories prove each architecture rule rejects its violation and accepts valid code."""

import copy
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
from repository import nixgraph, rules  # noqa: E402

BASE_RULES = json.loads((ROOT / "scripts/repository/rules.json").read_text())


def make(files, exceptions=None, baseline=None):
    directory = Path(tempfile.mkdtemp())
    for name, text in files.items():
        path = directory / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    config = copy.deepcopy(BASE_RULES)
    config["exceptions"] = exceptions or []
    config["unresolvedBaseline"] = baseline or []
    return rules.Repository(directory, config)


def ids(findings):
    return sorted({f.rule for f in findings})


class LexerTests(unittest.TestCase):
    def literals(self, text):
        return [(kind, literal) for _, kind, literal in nixgraph.lex(text)]

    def test_paths_in_code_and_interpolation_but_not_comments_or_string_text(self):
        text = (
            "# ./commented.nix\n"
            '{ a = import ./real.nix; b = "./in-string";\n'
            "  c = ''\n    ./shell-text\n    ${./interpolated.nix}\n  ''; }\n"
        )
        self.assertEqual(
            self.literals(text),
            [("path", "./real.nix"), ("path", "./interpolated.nix")],
        )

    def test_dynamic_constructs_are_unresolved_not_ignored(self):
        self.assertEqual(self.literals("x = ./dir/${name};"), [("dynamic", "./dir/")])
        self.assertIn(
            ("dynamic", "builtins.readDir"), self.literals("x = builtins.readDir ./d;")
        )

    def test_directory_default_and_escape_are_resolved(self):
        exists = {"a/b/default.nix", "a/x.nix"}.__contains__
        is_dir = {"a", "a/b"}.__contains__
        self.assertEqual(
            nixgraph.resolve("a/x.nix", "./b", exists, is_dir),
            ("a/b/default.nix", "ok"),
        )
        self.assertEqual(
            nixgraph.resolve("a/x.nix", "../../out.nix", exists, is_dir)[1], "escapes"
        )
        self.assertEqual(
            nixgraph.resolve("a/x.nix", "./none.nix", exists, is_dir)[1], "missing"
        )


class BoundaryTests(unittest.TestCase):
    def test_module_importing_host_is_rejected_with_the_edge(self):
        repo = make(
            {
                "modules/m/default.nix": "{ imports = [ ../../hosts/h.nix ]; }",
                "hosts/h.nix": "{}",
            }
        )
        (finding,) = rules.boundaries(repo)
        self.assertEqual(finding.rule, "ARCH001")
        self.assertEqual((finding.path, finding.line), ("modules/m/default.nix", 1))
        self.assertIn("modules -> hosts", finding.edge)
        self.assertIn("docs/architecture.md#arch001", finding.render())

    def test_valid_package_and_directory_imports_are_accepted(self):
        repo = make(
            {
                "modules/m/default.nix": "{ imports = [ ./sub ]; p = import ../../packages/p; }",
                "modules/m/sub/default.nix": "{}",
                "packages/p/default.nix": "{}",
                "hosts/h/default.nix": "{ imports = [ ../../profiles/r.nix ]; }",
                "profiles/r.nix": "{ imports = [ ../modules/m ]; }",
            }
        )
        self.assertEqual(rules.boundaries(repo), [])

    def test_missing_and_escaping_paths_are_rejected(self):
        repo = make(
            {"modules/m.nix": "{ a = ./nothing.nix; b = ../../../escape.nix; }"}
        )
        self.assertEqual(
            [f.edge.split()[0] for f in rules.boundaries(repo)], ["missing", "escapes"]
        )

    def test_exact_exception_accepts_only_its_edge_and_stale_ones_fail(self):
        files = {
            "hosts/h.nix": "{ a = ../home/d.nix; b = ../home/e.nix; }",
            "home/d.nix": "{}",
            "home/e.nix": "{}",
        }
        exception = {
            "rule": "ARCH001",
            "path": "hosts/h.nix",
            "target": "home/d.nix",
            "reason": "data",
        }
        findings = rules.boundaries(make(files, [exception]))
        self.assertEqual([f.edge for f in findings], ["hosts -> home: home/e.nix"])
        stale = dict(exception, target="home/gone.nix")
        findings = rules.boundaries(make(files, [exception, stale]))
        self.assertTrue(any("stale exception" in f.edge for f in findings))

    def test_new_unresolved_edges_are_ratcheted(self):
        files = {"modules/m.nix": "{ x = builtins.path { path = ./m.nix; }; }"}
        self.assertEqual(ids(rules.boundaries(make(files))), ["ARCH001"])
        baseline = [{"path": "modules/m.nix", "literal": "builtins.path"}]
        self.assertEqual(rules.boundaries(make(files, baseline=baseline)), [])


class CycleTests(unittest.TestCase):
    def test_cycle_reports_the_chain_and_self_reference_is_not_a_cycle(self):
        repo = make(
            {"modules/a.nix": "import ./b.nix", "modules/b.nix": "import ./a.nix"}
        )
        (finding,) = rules.cycles(repo)
        self.assertIn("modules/a.nix -> modules/b.nix -> modules/a.nix", finding.edge)
        repo = make({"modules/a.nix": '{ h = builtins.hashFile "sha256" ./a.nix; }'})
        self.assertEqual(rules.cycles(repo), [])


class OwnershipTests(unittest.TestCase):
    def test_host_identities_in_reusable_code_are_rejected_typed_defaults_accepted(
        self,
    ):
        for line in (
            'usbId = "1b1c:0c1c";',
            'serial = "e3072091824547ba7680aee53091005f";',
            'binarySha256 = "' + "a" * 64 + '";',
            'dev = "/dev/disk/by-id/' + 'nvme-Samsung_X";',
        ):
            with self.subTest(line=line):
                findings = rules.ownership(make({"modules/m.nix": "{ " + line + " }"}))
                self.assertEqual(ids(findings), ["ARCH003"])
        accepted = make(
            {
                "modules/m.nix": '{ usbId = lib.mkOption { type = lib.types.str; default = ""; }; }',
                "hosts/h.nix": '{ usbId = "1b1c:0c1c"; }',
                "modules/t.nix": '{ dev = "/dev/disk/by-id/virtio-fixture"; }',
            }
        )
        self.assertEqual(rules.ownership(accepted), [])


class IsolationTests(unittest.TestCase):
    def test_productive_dependency_on_optimization_is_rejected(self):
        repo = make(
            {
                "modules/m.nix": "import ../optimization/x.nix",
                "optimization/x.nix": "{}",
            }
        )
        self.assertEqual(ids(rules.optimization_isolation(repo)), ["ARCH004"])
        ok = make(
            {"flake.nix": "import ./optimization/x.nix", "optimization/x.nix": "{}"}
        )
        self.assertEqual(rules.optimization_isolation(ok), [])

    def test_production_importing_tests_and_vm_credential_device_leaks(self):
        repo = make({"modules/m.nix": "import ../tests/t.nix", "tests/t.nix": "{}"})
        self.assertEqual(ids(rules.test_isolation(repo)), ["ARCH005"])
        leak = make(
            {
                "hosts/h.nix": '{ hashedPasswordFile = "/persist/secrets/real-hash"; }',
                "tests/vm.nix": '{ a = "/persist/secrets/real-hash"; d = "/dev/'
                + 'nvme0n1"; }',
            }
        )
        messages = [f.edge for f in rules.test_isolation(leak)]
        self.assertTrue(any("real credential" in m for m in messages))
        self.assertTrue(any("physical device" in m for m in messages))
        fine = make(
            {
                "hosts/h.nix": '{ p = "/persist/secrets/real-hash"; }',
                "tests/vm.nix": '{ a = "/persist/secrets/fixture-hash"; d = "/dev/disk/by-id/virtio-x"; }',
            }
        )
        self.assertEqual(rules.test_isolation(fine), [])


class HygieneAndContractTests(unittest.TestCase):
    def test_committed_artifacts_are_rejected_and_canonical_evidence_allowed(self):
        repo = make(
            {
                "tools/x.pyc": "",
                "result": "",
                "notes/scratch-plan": "",
                "run.log": "",
                "docs/baselines/capture.log": "evidence",
                "k.md": "-----BEGIN OPENSSH " + "PRIVATE KEY-----",
            }
        )
        flagged = sorted(f.path for f in rules.hygiene(repo))
        self.assertEqual(
            flagged,
            [
                "k.md",
                "notes/scratch-plan",
                "result",
                "run.log",
                "tools/x.pyc",
            ],
        )

    def prohibited_tree(self, git):
        """A tree with a cache directory and an external build-result link, packaged or in Git."""
        directory = Path(tempfile.mkdtemp())
        (directory / "pkg/__pycache__").mkdir(parents=True)
        (directory / "pkg/__pycache__/fixture").write_text("")
        (directory / "pkg/ok.py").write_text("")
        os.symlink("/nonexistent/outside-the-root", directory / "result")
        if git:
            env = dict(
                os.environ,
                GIT_CONFIG_NOSYSTEM="1",
                GIT_CONFIG_GLOBAL=os.devnull,
                GIT_AUTHOR_NAME="T",
                GIT_AUTHOR_EMAIL="t@example.invalid",
                GIT_COMMITTER_NAME="T",
                GIT_COMMITTER_EMAIL="t@example.invalid",
            )
            for command in (
                ["init", "-q"],
                ["add", "-A", "-f"],
                ["commit", "-q", "-m", "x"],
            ):
                subprocess.run(
                    ["git", "-C", str(directory), *command], check=True, env=env
                )
        config = copy.deepcopy(BASE_RULES)
        config["exceptions"] = []
        config["unresolvedBaseline"] = []
        return rules.Repository(directory, config)

    def test_hygiene_sees_caches_and_result_links_in_git_and_packaged_trees(self):
        for git in (True, False):
            with self.subTest(git=git):
                repo = self.prohibited_tree(git)
                self.assertEqual(
                    sorted(f.path for f in rules.hygiene(repo)),
                    ["pkg/__pycache__/fixture", "result"],
                )
                # Discovery never follows an external link; only hygiene must still see its name.
                self.assertNotIn("result", repo.files)

    def test_options_need_type_and_description(self):
        bad = make({"modules/m.nix": "{ options.a = lib.mkOption { default = 1; }; }"})
        self.assertEqual(
            [f.edge for f in rules.module_contracts(bad)],
            ["mkOption without `type`", "mkOption without `description`"],
        )
        good = make(
            {
                "modules/m.nix": '{ options.a = lib.mkOption { type = lib.types.int; description = "d"; }; }'
            }
        )
        self.assertEqual(rules.module_contracts(good), [])


class RealRepositoryTests(unittest.TestCase):
    def test_the_repository_satisfies_every_rule(self):
        repo = rules.Repository(ROOT)
        for name, check in rules.CHECKS.items():
            with self.subTest(check=name):
                self.assertEqual([f.render() for f in check(repo)], [])


if __name__ == "__main__":
    unittest.main()
