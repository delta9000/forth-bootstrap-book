"""Check cumulative teaching jobs and their separation from published source."""
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import edition
import steps


class CompilerSteps(unittest.TestCase):
    def setUp(self):
        self.blocks = []
        for name in steps.STEPS:
            self.blocks.extend([
                ("lesson.md:1", ["forth", f"step={name}"], f": {name} 42 ;\n"),
                ("lesson.md:4", ["forth", f"run={name}"], f"{name} .\n"),
            ])

    def test_only_definitions_carry_forward_in_reading_order(self):
        self.blocks.insert(2, ("part.md:1", ["forth", "step=digits"], ": ten 10 ;\n"))
        self.blocks.insert(3, ("part.md:4", ["forth", "file=cc/other.fth"], "other\n"))
        jobs = steps.programs(self.blocks)
        self.assertEqual(jobs["emit"], ": emit 42 ;\n\nemit .\n")
        self.assertEqual(jobs["digits"], ": emit 42 ;\n\n: ten 10 ;\n\n: digits 42 ;\n\ndigits .\n")

    def test_bad_metadata_or_empty_fragment(self):
        for info, body in [(["c", "step=digits"], "42"),
                           (["forth", "step=digits", "extra"], "42"),
                           (["forth", "step=unknown"], "42"),
                           (["forth", "step=digits"], " \n")]:
            with self.subTest(info=info), self.assertRaisesRegex(ValueError, "lesson.md:7"):
                steps.programs([*self.blocks[:2], ("lesson.md:7", info, body), *self.blocks[3:]])

    def test_incomplete_reordered_or_repeated_steps(self):
        blocks = self.blocks
        cases = {
            "missing definitions": blocks[:2] + blocks[3:],
            "missing last run": blocks[:-1],
            "digits before emit": blocks[2:4] + blocks[:2] + blocks[4:],
            "repeated run": blocks[:2] + blocks[1:],
            "repeated last step": blocks + blocks[-2:],
        }
        for case, broken in cases.items():
            with self.subTest(case=case), self.assertRaises(ValueError):
                steps.programs(broken)

    def test_teaching_fragment_cannot_supply_missing_source(self):
        with tempfile.TemporaryDirectory() as folder:
            page = Path(folder) / "article.md"
            page.write_text(f"```hex0 file={edition.SEED}\n01\n```\n"
                            "```forth step=emit\n: emit 42 ;\n```\n"
                            "```forth run=emit\nemit .\n```\n")
            blocks = list(edition.fences([page]))
        self.assertEqual(edition.tangle(blocks), {edition.SEED: b"01\n"})
        excerpt = ("article.md:10", ["forth", "excerpt=cc/emit.fth", "lines=1-1"], ": emit 42 ;\n")
        with self.assertRaisesRegex(ValueError, "cc/emit.fth"):
            edition.tangle([*blocks, excerpt])
