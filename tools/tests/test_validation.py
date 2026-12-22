"""Focused false-green regressions; no bootstrap executables are run.

Run with: python3 -m unittest discover -s tools/tests -v
Each CLI test uses a tiny, independent temporary book/source checkout.
"""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


TOOLS = Path(__file__).resolve().parents[1]


class BookFixture(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="book-checker-test-")
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        for name in ("tools", "book", "forth-bootstrap/seed", "forth-bootstrap/forth",
                     "forth-bootstrap/cc", "rendered"):
            (self.root / name).mkdir(parents=True, exist_ok=True)
        for tool in ("check-links.py",):
            shutil.copy2(TOOLS / tool, self.root / "tools" / tool)
        self.write("book/SUMMARY.md", "- [Chapter](01-test.md)\n")
        self.write("book/01-test.md", "# Chapter\n")

    def write(self, name, text):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def run_tool(self, tool, *args):
        command = ["bash" if tool.endswith(".sh") else sys.executable,
                   str(self.root / "tools" / tool), *args]
        env = {k: v for k, v in os.environ.items() if k != "FORTH_BOOTSTRAP"}
        return subprocess.run(command, cwd=self.root, env=env, capture_output=True,
                              text=True, timeout=10)


class RenderedLinksTests(BookFixture):
    def check_html(self):
        return self.run_tool("check-links.py", "--html", str(self.root / "rendered"))

    def test_missing_published_page_fails(self):
        result = self.check_html()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("missing rendered page", result.stdout)

    def test_missing_expected_heading_fails(self):
        self.write("rendered/01-test.html", '<h1 id="different">Chapter</h1>')
        result = self.check_html()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("expected anchor #chapter missing", result.stdout)

    def test_non_heading_ids_and_extra_renderer_ids_are_valid(self):
        self.write("book/01-test.md", '# Chapter\n<a id="raw"></a>\n[raw](#raw)\n')
        self.write("rendered/01-test.html",
                   "<h1 id='chapter'>Chapter</h1><div id='raw'></div><nav id='menu'></nav>")
        result = self.check_html()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_missing_explicit_anchor_fails(self):
        self.write("book/01-test.md", '# Chapter\n<a id="raw"></a>\n[raw](#raw)\n')
        self.write("rendered/01-test.html", '<h1 id="chapter">Chapter</h1>')
        result = self.check_html()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("expected anchor #raw missing", result.stdout)

    def test_retired_page_does_not_need_rendering(self):
        self.write("book/99-retired.md", "# Retired\n")
        self.write("rendered/01-test.html", '<h1 id="chapter">Chapter</h1>')
        result = self.check_html()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
