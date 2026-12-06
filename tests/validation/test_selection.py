"""Regression coverage for local validation selection decisions."""

import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
from validation import selection as ci  # noqa: E402


class SelectionTests(unittest.TestCase):
    def test_docs_and_results_skip_expensive_builds(self):
        for path in [
            "README.md",
            "docs/impermanence.md",
            "optimization/results/run.json",
        ]:
            result = ci.select([path], "affected")
            self.assertFalse(result["desktop"])
            self.assertFalse(result["integration"])

    def test_storage_and_core_fan_out(self):
        for path in [
            "hosts/desktop/ephemeral-root.nix",
            "modules/storage/reset.sh",
            "modules/core/nix.nix",
            "flake.lock",
        ]:
            result = ci.select([path], "affected")
            self.assertTrue(ci.STORAGE <= set(result["targets"]))
            self.assertTrue(result["desktop"])

    def test_home_selects_workstation_smoke(self):
        self.assertIn(
            "workstation-smoke",
            ci.select(["home/p2949/default.nix"], "affected")["targets"],
        )

    def test_home_persistence_selects_full_storage_validation(self):
        for path in [
            "home/p2949/persistence/default.nix",
            "home/p2949/persistence/ephemeral-directories.nix",
            "home/p2949/persistence/ephemeral-files.nix",
        ]:
            with self.subTest(path=path):
                result = ci.select([path], "affected")
                self.assertTrue(ci.STORAGE <= set(result["targets"]))
                self.assertIn("workstation-smoke", result["targets"])
                self.assertTrue(result["desktop"])
                self.assertTrue(result["integration"])

    def test_subsystem_selections(self):
        result = ci.select(["optimization/default.nix"], "affected")
        self.assertEqual(set(result["targets"]), ci.OPTIMIZATION)
        self.assertFalse(result["desktop"])
        result = ci.select(["home/p2949/default.nix"], "affected")
        self.assertEqual(result["targets"], ["workstation-smoke"])
        self.assertTrue(result["desktop"])

    def test_full_and_plumbing(self):
        expected = ci.STORAGE | ci.OPTIMIZATION | {"workstation-smoke"}
        self.assertEqual(set(ci.select([], "full")["targets"]), expected)
        self.assertTrue(ci.select([], "full")["desktop"])
        for path in [
            "scripts/validate",
            "scripts/local-ci.py",
            "tests/test_ci_targets.py",
            "scripts/validation-receipts.py",
            "scripts/setup-local-validation",
            ".githooks/pre-commit",
            ".githooks/pre-push",
            "tests/test_validation_runner.py",
            "scripts/validation/runner.py",
            "scripts/validation/selection.py",
            "tests/validation/test_admission.py",
            "flake/validation.nix",
            "scripts/repository/rules.py",
            "tests/architecture/test_rules.py",
            "tests/default.nix",
            "flake.nix",
        ]:
            result = ci.select([path], "affected")
            self.assertEqual(set(result["targets"]), expected, path)
            self.assertTrue(result["desktop"])

    def test_only_affected_and_full_modes_exist(self):
        ci.select([], "affected")
        ci.select([], "full")
        for mode in ("changed", "main", "other"):
            with self.subTest(mode=mode), self.assertRaises(ValueError):
                ci.select([], mode)

    def test_gpu_helper_selects_workstation(self):
        for path in [
            "packages/gamemode-gpu-profile/helper.py",
            "packages/lact/lact-auto-reset.patch",
        ]:
            with self.subTest(path=path):
                result = ci.select([path], "affected")
                self.assertEqual(result["targets"], ["workstation-smoke"])
                self.assertTrue(result["desktop"])


class CatalogueTests(unittest.TestCase):
    """The catalogue reproduces the original stage membership and order independently."""

    def test_original_membership_and_order(self):
        self.assertEqual(
            ci.STORAGE,
            {
                "granular-impermanence",
                "reset-control",
                "impermanence-root-safety",
                "interrupted-recovery",
                "persistent-identity",
                "persistent-fallback",
                "blank-disk-reconstruction",
                "recovery-iso",
                "activation-safety-actions",
            },
        )
        self.assertEqual(
            ci.OPTIMIZATION,
            {"boehmgc-compiler-preparation", "nix-evaluation-gc-consumers"},
        )
        self.assertEqual(ci.WORKSTATION, {"workstation-smoke"})
        self.assertEqual(
            ci.EXTRA,
            [
                "benchmark-appliance-test",
                "immutable-etc-userborn",
                "aarch64-binfmt",
                "kexec-diagnostic-test",
                "distributed-builds",
                "stock-contamination-negative",
            ],
        )

    def write(self, mutate):
        data = json.loads(ci.CATALOGUE.read_text())
        mutate(data)
        path = Path(tempfile.mkdtemp()) / "catalogue.json"
        path.write_text(json.dumps(data))
        return path

    def test_rejects_unknown_tier_duplicates_and_schema(self):
        def tier(d):
            d["targets"][0]["tier"] = "sometimes"

        def duplicate_id(d):
            d["targets"].append(dict(d["targets"][0], output="checks.other"))

        def duplicate_output(d):
            d["targets"].append(dict(d["targets"][0], id="other"))

        def schema(d):
            d["schemaVersion"] = 2

        for mutate in (tier, duplicate_id, duplicate_output, schema):
            with self.subTest(mutate=mutate.__name__), self.assertRaises(ValueError):
                ci.load_catalogue(self.write(mutate))

    def test_shipped_catalogue_is_valid_and_complete_per_kind(self):
        data = ci.load_catalogue()
        for target in data["targets"]:
            prefix = "checks." if target["kind"] == "check" else "packages."
            self.assertTrue(target["output"].startswith(prefix), target["id"])
            self.assertTrue(target["purpose"], target["id"])


if __name__ == "__main__":
    unittest.main()
