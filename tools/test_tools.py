#!/usr/bin/env python3
"""Tests for the wiki tools: python3 tools/test_tools.py

Each test builds a small wiki in a temporary folder, plants one mistake, and
runs the real tool on it. No PDF or capture is needed.
"""
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
CAPTURE = """Title: T
=== PAGE 1 [text] ===
The quick brown fox jumps over the lazy dog.
=== PAGE 2 [text] ===
Nothing of note.
=== PAGE 3 [text] ===
Nothing here either.
"""


class Wiki(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.root)
        shutil.copytree(TOOLS, self.root / "tools",
                        ignore=shutil.ignore_patterns("__pycache__"))
        for d in ("raw", "wiki/sources", "wiki/concepts", "wiki/synthesis"):
            (self.root / d).mkdir(parents=True)
        (self.root / "index.md").write_text("# Index\n")
        (self.root / "raw/src.txt").write_text(CAPTURE)

    def page(self, path, body, kind="concept"):
        (self.root / "wiki" / path).write_text(
            f"---\ntitle: T\ntype: {kind}\ncreated: 2026-12-29\n"
            f"updated: 2026-12-29\ntags: [t]\n---\n\n# T\n\n> Summary.\n\n{body}\n")

    def run_tool(self, name, *args):
        r = subprocess.run([sys.executable, str(self.root / "tools" / name), *args],
                           capture_output=True, text=True)
        return r.returncode, r.stdout + r.stderr


class CheckCitations(Wiki):
    def check(self, body, path="concepts/c.md"):
        self.page(path, body)
        return self.run_tool("check_citations.py")

    def assertFlags(self, kind, body, path="concepts/c.md"):
        code, out = self.check(body, path)
        self.assertEqual(code, 1, out)
        self.assertIn(f"\n{kind}: ", out)

    def test_good_page_passes(self):
        code, out = self.check('He says "quick brown fox jumps" ([[src]], p. 1).')
        self.assertEqual(code, 0, out)

    def test_page_that_does_not_exist(self):
        self.assertFlags("bad-page", "A claim ([[src]], p. 9).")
        self.assertFlags("bad-page", "A claim (p. 9).", "sources/src.md")

    def test_invented_quote(self):
        self.assertFlags("quote", 'He says "always write in the rain" ([[src]], p. 1).')

    def test_quote_on_the_wrong_page(self):
        for path in ("concepts/c.md", "sources/src.md"):
            self.assertFlags("quote-page", 'He says "quick brown fox jumps" ([[src]], p. 3).', path)

    def test_claim_without_a_page(self):
        self.assertFlags("no-page", "He says that every writer must plan the whole "
                                    "story before the first draft begins ([[src]]).")

    def test_image_only_quote_is_counted_not_flagged(self):
        code, out = self.check('He says "words in a picture" ([[src]], p. 1, image).')
        self.assertEqual(code, 0, out)
        self.assertIn("1 quotation(s) marked as image-only", out)


class BuildIndex(Wiki):
    def test_new_concept_is_listed_and_staleness_is_caught(self):
        self.page("concepts/brand-new.md", "Text.")
        self.assertEqual(self.run_tool("build_index.py", "--check")[0], 1)
        self.assertEqual(self.run_tool("build_index.py")[0], 0)
        self.assertIn("[[brand-new]]", (self.root / "index.md").read_text())
        self.assertEqual(self.run_tool("build_index.py", "--check")[0], 0)


if __name__ == "__main__":
    unittest.main()
