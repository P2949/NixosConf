import importlib.util
import tempfile
import unittest
from pathlib import Path

spec = importlib.util.spec_from_file_location('checker', Path(__file__).parents[1] / 'scripts/check-markdown-links.py')
checker = importlib.util.module_from_spec(spec)
spec.loader.exec_module(checker)


class MarkdownLinks(unittest.TestCase):
    def test_rendered_local_targets_and_examples(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'docs').mkdir()
            (root / 'docs/a b.md').write_text('# Heading')
            (root / 'README.md').write_text('''# Heading
[ok](docs/a%20b.md#heading)
[absolute](/docs/a%20b.md)
[external](https://invalid.example/no-network)
[heading](#heading)
`[example](missing.md)`
```markdown
[example](missing.md)
```
![broken](image.png)
[reference]: docs/missing.md
''')
            errors = checker.check(root)
            self.assertEqual(len(errors), 2)
            self.assertTrue(any('image.png' in error for error in errors))
            self.assertTrue(any('docs/missing.md' in error for error in errors))

    def test_relative_paths_and_repository_boundary(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'docs').mkdir()
            (root / 'README.md').write_text('# Index')
            (root / 'docs/index.md').write_text('[ok](../README.md)\n[escape](../../outside.md)')
            self.assertEqual(len(checker.check(root)), 1)
            self.assertIn('outside repository', checker.check(root)[0])


class Anchors(unittest.TestCase):
    def run_check(self, files):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name, text in files.items():
                (root / name).parent.mkdir(parents=True, exist_ok=True)
                (root / name).write_text(text)
            return checker.check(root)

    def test_heading_slugs_duplicates_and_encoding(self):
        doc = '# Title: `code` & more\n## Same\n## Same\n## Über uns\n'
        links = '[a](d.md#title-code--more) [b](d.md#same) [c](d.md#same-1) [d](d.md#%C3%BCber-uns)'
        self.assertEqual(self.run_check({'d.md': doc, 'r.md': links}), [])

    def test_missing_and_duplicate_overflow_anchors_report_line_and_id(self):
        errors = self.run_check(
            {'d.md': '# One\n## Same\n## Same\n', 'r.md': 'x\n[a](d.md#nope)\n[b](d.md#same-2)\n[c](#absent)'}
        )
        self.assertEqual(len(errors), 3)
        self.assertTrue(errors[0].startswith('DOC001 r.md:2: missing anchor #nope'))
        self.assertIn('r.md:4', errors[2])

    def test_fenced_headings_and_html_anchors(self):
        doc = '```\n# Not a heading\n```\n<a id="manual"></a>\n'
        errors = self.run_check({'d.md': doc, 'r.md': '[a](d.md#manual) [b](d.md#not-a-heading)'})
        self.assertEqual(len(errors), 1)
        self.assertIn('not-a-heading', errors[0])

    def test_non_markdown_targets_ignore_fragments(self):
        self.assertEqual(self.run_check({'f.nix': '{}', 'r.md': '[a](f.nix#L10)'}), [])


if __name__ == '__main__':
    unittest.main()
