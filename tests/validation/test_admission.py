"""Exercise admission with real temporary Git repositories and simulated Nix stages."""

import json
import unittest

from fixtures import ValidationFixture


class AdmissionTests(ValidationFixture):
    def test_receipts_and_hook(self):
        self.hook("main", False)
        self.hook("feature", False)
        self.validate("affected")
        self.validate("require-receipt", "affected", self.sha)
        self.hook("feature", True)
        self.hook("main", False)
        self.validate("full")
        self.hook("main", True)
        original = self.receipt("full").read_text()
        for key, value in [
            ("commit", "0" * 40),
            ("tree", "0" * 40),
            ("mode", "affected"),
            ("result", "FAIL"),
            ("stages", []),
            ("flake_lock_sha256", "wrong"),
            ("schema_version", 1),
            ("schema_version", 2.0),
            ("schema_version", True),
            ("clean_tree", 1),
            ("desktop", 1),
            ("integration", 1),
            ("targets", "not-a-list"),
            ("source_ref", "git+file:///wrong?rev=" + self.sha),
            ("started", "not-a-timestamp"),
            ("finished", "not-a-timestamp"),
            ("started", "2026-10-26T12:00:00"),
            ("finished", "2000-01-01T00:00:00+00:00"),
        ]:
            data = json.loads(original)
            data[key] = value
            self.receipt("full").write_text(json.dumps(data))
            self.validate("require-receipt", "full", self.sha, ok=False)
        valid = json.loads(original)
        valid["started"] = "2026-10-26T12:00:00+02:00"
        valid["finished"] = "2026-10-26T11:00:00+00:00"
        self.receipt("full").write_text(json.dumps(valid))
        self.validate("require-receipt", "full", self.sha)
        self.receipt("full").write_text("{broken")
        self.validate("require-receipt", "full", self.sha, ok=False)
        self.receipt("full").write_text(original)
        (self.root / "untracked").touch()
        self.validate("full", ok=False)
        self.validate("require-receipt", "full", self.sha, ok=False)
        (self.root / "untracked").unlink()
        self.env["FAIL_STAGE"] = "yes"
        self.validate("full", ok=False)
        self.assertFalse(self.receipt("full").exists())

    def test_exhaustive_and_head_binding(self):
        self.validate("all")
        data = json.loads(self.receipt("all").read_text())
        self.assertEqual(len(data["stages"]), 20)
        (self.root / "README.md").write_text("docs")
        self.cmd("git", "add", ".")
        self.cmd("git", "commit", "-m", "docs")
        self.validate("affected", "--head", self.sha, ok=False)
        self.validate("affected", "--base", self.sha)
        newsha = self.cmd("git", "rev-parse", "HEAD").stdout.strip()
        data = json.loads(
            (
                self.root / ".git/local-validation/receipts" / newsha / "affected.json"
            ).read_text()
        )
        self.assertEqual(data["targets"], [])
        self.assertFalse(data["desktop"])

    def test_negative_fixture_requires_specific_rejection(self):
        for behavior in ("unrelated", "pass"):
            self.env["NEGATIVE_BEHAVIOR"] = behavior
            self.validate("all", ok=False)
            self.assertFalse(self.receipt("all").exists())
        self.env["NEGATIVE_BEHAVIOR"] = "expected"
        self.env["NEGATIVE_STATUS"] = "130"
        self.validate("all", ok=False)
        self.assertFalse(self.receipt("all").exists())
        self.env["NEGATIVE_STATUS"] = "1"
        self.validate("all")
        data = json.loads(self.receipt("all").read_text())
        self.assertTrue(data["stages"][-1]["expected_failure"])
        del data["stages"][-1]["diagnostic"]
        self.receipt("all").write_text(json.dumps(data))
        self.validate("require-receipt", "all", self.sha, ok=False)

    def test_closed_schema_and_duplicate_keys(self):
        self.validate("full")
        original = self.receipt("full").read_text()
        edits = [
            lambda d: d.update(unknown=True),
            lambda d: d.pop("hostname"),
            lambda d: d.update(base=self.sha),
            lambda d: d["stages"][0].update(extra="unexpected"),
            lambda d: d["stages"][0].pop("result"),
            lambda d: d["stages"][0].update(name=1),
            lambda d: d["stages"][0].update(result=True),
        ]
        for edit in edits:
            data = json.loads(original)
            edit(data)
            self.receipt("full").write_text(json.dumps(data))
            self.validate("require-receipt", "full", self.sha, ok=False)
        for raw in (
            original[:-2] + ', "mode": "full"}',
            original.replace('"name": "fast"', '"name": "fast", "name": "fast"', 1),
        ):
            json.loads(raw)  # Legal JSON syntax with duplicate object keys.
            self.receipt("full").write_text(raw)
            result = self.validate("require-receipt", "full", self.sha, ok=False)
            self.assertIn("duplicate receipt key", result.stderr)
        self.validate("affected")
        data = json.loads(self.receipt("affected").read_text())
        data["base"] = None
        self.receipt("affected").write_text(json.dumps(data))
        self.validate("require-receipt", "affected", self.sha, ok=False)
        self.validate("all")
        original_all = self.receipt("all").read_text()
        for edit in (
            lambda d: d.update(base=self.sha),
            lambda d: d["stages"][-1].update(extra=True),
        ):
            data = json.loads(original_all)
            edit(data)
            self.receipt("all").write_text(json.dumps(data))
            self.validate("require-receipt", "all", self.sha, ok=False)

    def test_reordered_missing_and_duplicated_stages_are_rejected(self):
        self.validate("full")
        original = json.loads(self.receipt("full").read_text())
        self.assertGreater(len(original["stages"]), 1)
        edits = [
            lambda d: d["stages"].reverse(),
            lambda d: d["stages"].pop(),
            lambda d: d["stages"].append(dict(d["stages"][0])),
            lambda d: d.update(stages=[]),
        ]
        for edit in edits:
            data = json.loads(json.dumps(original))
            edit(data)
            self.receipt("full").write_text(json.dumps(data))
            self.validate("require-receipt", "full", self.sha, ok=False)
        self.receipt("full").write_text(json.dumps(original))
        self.validate("require-receipt", "full", self.sha)

    def test_source_modified_while_validating_leaves_no_receipt(self):
        self.env["MUTATE_SOURCE"] = "flake.lock"
        result = self.validate("full", ok=False)
        self.assertIn("clean committed tree", result.stderr + result.stdout)
        self.assertFalse(self.receipt("full").exists())

    def test_a_receipt_cannot_be_reused_for_another_commit_or_tree(self):
        self.validate("full")
        (self.root / "second.txt").write_text("second\n")
        self.cmd("git", "add", ".")
        self.cmd("git", "commit", "-m", "second")
        second = self.head()
        self.validate("require-receipt", "full", second, ok=False)
        # Copying proof for the first commit into the second commit's slot is stale proof.
        target = self.receipt("full", second)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(self.receipt("full").read_text())
        self.validate("require-receipt", "full", second, ok=False)
        # A rewritten lock file also invalidates the original proof.
        self.validate("require-receipt", "full", self.sha)

    def test_feature_push_binds_the_receipt_to_the_merge_base_with_local_main(self):
        feature = self.feature_with_change()
        self.push_hook(feature, ok=False)
        self.validate("affected")
        data = json.loads(self.receipt("affected", feature).read_text())
        self.assertEqual(data["base"], self.sha)
        self.assertTrue(data["targets"])
        self.push_hook(feature)
        self.validate("require-receipt", "affected", feature, "--base", self.sha)

    def test_feature_push_rejects_a_receipt_made_against_head(self):
        feature = self.feature_with_change()
        self.validate("affected", "--base", "HEAD")
        data = json.loads(self.receipt("affected", feature).read_text())
        self.assertEqual(data["base"], feature)
        self.assertEqual(data["targets"], [])
        # Structurally valid on its own, so only the expected base can refuse it.
        self.validate("require-receipt", "affected", feature)
        result = self.push_hook(feature, ok=False)
        self.assertIn("differs from the expected base", result.stderr)

    def test_a_stored_base_that_differs_from_the_expected_base_is_rejected(self):
        feature = self.feature_with_change()
        self.validate("affected")
        other = self.cmd("git", "rev-parse", "HEAD~1").stdout.strip()
        self.assertEqual(other, self.sha)
        path = self.receipt("affected", feature)
        data = json.loads(path.read_text())
        data["base"] = feature
        path.write_text(json.dumps(data))
        result = self.validate(
            "require-receipt", "affected", feature, "--base", self.sha, ok=False
        )
        self.assertIn("differs from the expected base", result.stderr)

    def test_expected_base_is_canonicalized_and_not_accepted_for_full(self):
        feature = self.feature_with_change()
        self.validate("affected")
        self.validate("require-receipt", "affected", feature, "--base", "main")
        self.validate("require-receipt", "affected", feature, "--base", "HEAD~1")
        self.validate("full")
        self.validate("require-receipt", "full", feature)
        self.validate("require-receipt", "full", feature, "--base", self.sha, ok=False)

    def test_main_needs_full_and_does_not_accept_affected(self):
        self.validate("affected")
        self.push_hook(self.sha, branch="main", ok=False)
        self.validate("full")
        self.push_hook(self.sha, branch="main")

    def test_feature_admission_ignores_the_remote_state_and_network(self):
        feature = self.feature_with_change()
        self.cmd("git", "remote", "add", "origin", "/nonexistent/unreachable.git")
        self.validate("affected")
        for remote_sha in ("0" * 40, "f" * 40, feature):
            self.push_hook(feature, remote_sha=remote_sha)
        self.validate("require-receipt", "affected", feature, "--base", self.sha)

    def test_feature_push_fails_closed_without_local_main(self):
        feature = self.feature_with_change()
        self.validate("affected")
        self.cmd("git", "branch", "-m", "main", "trunk")
        result = self.push_hook(feature, ok=False)
        self.assertIn("local main cannot be resolved", result.stderr)

    def test_feature_push_fails_closed_without_a_merge_base(self):
        self.cmd("git", "checkout", "--orphan", "unrelated")
        self.cmd("git", "rm", "-rf", "--quiet", ".")
        (self.root / "flake.lock").write_text("{}")
        self.cmd("git", "add", ".")
        self.cmd("git", "commit", "-m", "unrelated history")
        unrelated = self.head()
        self.push_hook(unrelated, ok=False)


if __name__ == "__main__":
    unittest.main()
