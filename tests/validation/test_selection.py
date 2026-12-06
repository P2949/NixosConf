"""Regression coverage for local validation selection decisions."""

import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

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


class ClassificationTests(unittest.TestCase):
    def test_unknown_paths_fail_closed_instead_of_selecting_nothing(self):
        for path in ["mystery/file.bin", "newdir/x.nix", "Makefile"]:
            with self.subTest(path=path):
                result = ci.select([path], "affected")
                self.assertTrue(result["desktop"])
                self.assertTrue(ci.STORAGE <= set(result["targets"]))
                self.assertEqual(ci.classify(path)["kind"], "unknown")

    def test_explicit_exclusions_fast_only_and_extra_qualification(self):
        for path in [
            "docs/status.md",
            "docs/baselines/x/evidence.json",
            "AGENTS.md",
            "optimization/results/r.json",
        ]:
            self.assertEqual(ci.classify(path)["kind"], "excluded", path)
            self.assertFalse(ci.select([path], "affected")["integration"])
        for path in [".gitignore", "statix.toml", "scripts/check-markdown-links.py"]:
            self.assertEqual(ci.classify(path)["kind"], "fast-only", path)
            self.assertEqual(ci.select([path], "affected")["targets"], [])
        self.assertEqual(
            ci.classify("tests/system-models/immutable-etc.nix")["kind"],
            "extra-qualification",
        )
        self.assertIn("all", ci.classify("images/diagnostic.nix")["reason"])

    def test_markdown_outside_documentation_is_not_assumed_inert(self):
        self.assertNotEqual(ci.classify("modules/core/NOTES.md")["kind"], "excluded")
        self.assertTrue(ci.select(["modules/core/NOTES.md"], "affected")["desktop"])

    def test_proton_sources_and_tests_select_the_smoke_and_desktop(self):
        for path in [
            "packages/proton/lab/cli.py",
            "tests/packages/proton/test_lab.py",
            "scripts/proton-lab",
        ]:
            result = ci.select([path], "affected")
            self.assertIn("workstation-smoke", result["targets"], path)

    def test_explanation_uses_the_selector_classification(self):
        paths = ["hosts/desktop/persistence.nix", "docs/status.md"]
        rows = ci.explain(paths)
        self.assertEqual([r["path"] for r in rows], paths)
        self.assertEqual(rows[0]["kind"], "selected")
        self.assertEqual(rows[1]["kind"], "excluded")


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

        def expected(d):
            d["targets"][0]["expected"] = "maybe"

        for mutate in (tier, duplicate_id, duplicate_output, schema, expected):
            with self.subTest(mutate=mutate.__name__), self.assertRaises(ValueError):
                ci.load_catalogue(self.write(mutate))

    def test_unreachable_or_misclassified_targets_are_rejected(self):
        def by_id(d, name):
            return next(t for t in d["targets"] if t["id"] == name)

        def unknown_domain(d):
            by_id(d, "workstation-smoke")["domains"] = ["laptop"]

        def integration_without_domain(d):
            by_id(d, "workstation-smoke")["domains"] = []

        def domain_on_a_check(d):
            by_id(d, "validation-catalogue-integrity")["domains"] = ["storage"]

        def integration_tier_for_a_package(d):
            by_id(d, "workstation-smoke")["kind"] = "package"

        def extra_without_order(d):
            del by_id(d, "aarch64-binfmt")["order"]

        def duplicate_extra_order(d):
            by_id(d, "aarch64-binfmt")["order"] = 1

        def order_gap(d):
            by_id(d, "stock-contamination-negative")["order"] = 9

        def order_on_a_non_extra(d):
            by_id(d, "workstation-smoke")["order"] = 1

        def expected_failure_outside_extra(d):
            by_id(d, "workstation-smoke")["expected"] = "expected-failure"

        def productive_failure_outside_explicit(d):
            by_id(d, "workstation-smoke")["expected"] = "fails-on-productive-source"

        def output_prefix_mismatch(d):
            by_id(d, "workstation-smoke")["output"] = "checks.workstation-smoke"

        def swapped_integration_output(d):
            # The runner builds `#<id>`; ids pointing at each other's outputs would build the
            # wrong derivation while every prefix check still passed.
            ordinary = by_id(d, "proton-lab-package")
            required = by_id(d, "workstation-smoke")
            ordinary["output"], required["output"] = (
                required["output"],
                ordinary["output"],
            )

        def swapped_extra_outputs(d):
            first, second = by_id(d, "aarch64-binfmt"), by_id(d, "distributed-builds")
            first["output"], second["output"] = second["output"], first["output"]

        def expected_failure_on_another_extra(d):
            by_id(d, "aarch64-binfmt")["expected"] = "expected-failure"

        def negative_stage_expected_to_pass(d):
            by_id(d, "stock-contamination-negative")["expected"] = "pass"

        def negative_stage_not_last(d):
            negative, other = (
                by_id(d, "stock-contamination-negative"),
                by_id(d, "aarch64-binfmt"),
            )
            negative["order"], other["order"] = other["order"], negative["order"]

        def negative_stage_missing(d):
            d["targets"] = [
                t for t in d["targets"] if t["id"] != "stock-contamination-negative"
            ]

        def negative_stage_demoted_from_extra(d):
            negative = by_id(d, "stock-contamination-negative")
            negative.update(tier="explicit", kind="explicit")
            del negative["order"]

        for mutate in (
            swapped_integration_output,
            swapped_extra_outputs,
            expected_failure_on_another_extra,
            negative_stage_expected_to_pass,
            negative_stage_not_last,
            negative_stage_missing,
            negative_stage_demoted_from_extra,
            unknown_domain,
            integration_without_domain,
            domain_on_a_check,
            integration_tier_for_a_package,
            extra_without_order,
            duplicate_extra_order,
            order_gap,
            order_on_a_non_extra,
            expected_failure_outside_extra,
            productive_failure_outside_explicit,
            output_prefix_mismatch,
        ):
            with self.subTest(mutate=mutate.__name__), self.assertRaises(ValueError):
                ci.load_catalogue(self.write(mutate))

    def test_affected_workstation_selection_uses_the_declared_target_set(self):
        self.assertEqual(
            ci.select(["home/p2949/x.nix"], "affected")["targets"],
            sorted(ci.WORKSTATION),
        )
        with mock.patch.object(ci, "WORKSTATION", {"workstation-smoke", "new-target"}):
            targets = ci.select(["home/p2949/x.nix"], "affected")["targets"]
        self.assertIn("new-target", targets)

    def test_full_runs_every_declared_integration_target(self):
        data = ci.load_catalogue()
        declared = {t["id"] for t in data["targets"] if t["tier"] == "integration"}
        self.assertEqual(set(ci.select([], "full")["targets"]), declared)
        extras = [t["id"] for t in data["targets"] if t["tier"] == "extra"]
        self.assertEqual(sorted(ci.EXTRA), sorted(extras))
        # The runner builds `#<id>`: every executed id must be exactly its declared output.
        outputs = {t["id"]: t["output"] for t in data["targets"]}
        for name in [*ci.select([], "full")["targets"], *ci.EXTRA]:
            self.assertEqual(outputs[name], "packages." + name)
        self.assertEqual(ci.EXTRA[-1], ci.NEGATIVE_STAGE)

    def test_shipped_catalogue_is_valid_and_complete_per_kind(self):
        data = ci.load_catalogue()
        for target in data["targets"]:
            prefix = "checks." if target["kind"] == "check" else "packages."
            self.assertTrue(target["output"].startswith(prefix), target["id"])
            self.assertTrue(target["purpose"], target["id"])


if __name__ == "__main__":
    unittest.main()
