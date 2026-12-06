"""The semantic map is explicit data: its paths exist, its checks are catalogued and docs agree."""

import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[2]
DOMAINS = json.loads((ROOT / "scripts/repository/domains.json").read_text())["domains"]
CATALOGUE = json.loads((ROOT / "scripts/validation/catalogue.json").read_text())


class DomainTests(unittest.TestCase):
    def test_names_are_unique_and_paths_exist(self):
        names = [d["name"] for d in DOMAINS]
        self.assertEqual(len(names), len(set(names)))
        for domain in DOMAINS:
            for path in [
                domain["entry"],
                *domain["owner"],
                *domain.get("tests", []),
                *domain["docs"],
            ]:
                self.assertTrue((ROOT / path).exists(), f"{domain['name']}: {path}")

    def test_checks_are_catalogued_targets(self):
        ids = {t["id"] for t in CATALOGUE["targets"]}
        for domain in DOMAINS:
            for check in domain["checks"]:
                self.assertIn(check, ids, domain["name"])

    def test_architecture_document_routes_every_domain(self):
        text = (ROOT / "docs/architecture.md").read_text()
        for domain in DOMAINS:
            row = next(
                (
                    line
                    for line in text.splitlines()
                    if line.startswith(f"| `{domain['name']}` |")
                ),
                "",
            )
            self.assertTrue(row, f"no row for {domain['name']}")
            self.assertIn(domain["entry"], row, domain["name"])
            self.assertIn(
                domain["interface"].split(",")[0].strip(), row, domain["name"]
            )


if __name__ == "__main__":
    unittest.main()
