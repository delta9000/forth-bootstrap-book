"""Exercise compiler-step comparisons with synthetic images and no executables."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stdout
from importlib import import_module
import io
from pathlib import Path
import subprocess
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from steps import STEPS

tryit = import_module("check-tryit")
WHOLE_FILES = [
    ("main", "load.md"), ("locals", "cc-locals.md"), ("branch", "cc-branch.md"),
    ("loop", "cc-loop.md"), ("functions", "cc-functions.md"), ("functions", "cc-memory.md"),
]


def small_image(code):
    body = code + bytes.fromhex("89 c3 b8 01 00 00 00 cd 80")
    size = (84 + len(body)).to_bytes(4, "little")
    return b"\x7fELF" + bytes(64) + size * 2 + bytes(8) + body


class StepImages(unittest.TestCase):
    def test_malformed_input_requires_silent_refusal(self):
        for status, out, err in [(0, b"\x7fELF", b""), (1, b"x", b""), (1, b"", b"x")]:
            result = subprocess.CompletedProcess([], status, out, err)
            with self.subTest(result=result), patch.object(subprocess, "run", return_value=result):
                with self.assertRaisesRegex(ValueError, "refusal"):
                    tryit.check_step("digits", b"42;", [], tryit.Refusal(1, b""))

    def test_math_refusal_requires_code_line_and_empty_output(self):
        err = b"cc: line 1: error 131\n"
        expected = tryit.diagnostic({"error": "131", "line": "1"})
        for args in [(1, b"", err), (131, b"ELF", err), (131, b"", err.replace(b"1:", b"2:"))]:
            result = subprocess.CompletedProcess([], *args)
            with self.subTest(result=result), patch.object(subprocess, "run", return_value=result):
                with self.assertRaisesRegex(ValueError, "refusal"):
                    tryit.check_step("math", b"84LL / 2", [], expected)

    def check_images(self, target=None, offset=None):
        # Use page names as distinct inputs, including the two functions trials.
        pages = [page for _, page in WHOLE_FILES] + ["cc-expressions.md"]
        examples = [(page, "compiler", page, {"status": "42"}) for page in pages]
        images = {page: bytes(0xcc) + bytes(range(64)) + page.encode() for page in pages}
        jobs = {step: step for step in STEPS}

        def compile_step(step, source, runner, status):
            if isinstance(status, tryit.Refusal):
                return None
            if step in ("emit", "digits", "literal"):
                if step == "digits":
                    value = int(source)
                else:
                    value = 8 if b"010" in source else 42
                self.assertEqual(status, value & 255)
                image = small_image(b"\xb8" + value.to_bytes(4, "little"))
            elif step in ("pair", "math"):
                image = small_image(bytes(range(6 if step == "pair" else 64)))
            else:
                image = images[source.decode()]
            # With no target, corrupt all 98-byte outputs identically.
            selected = len(image) == 98 if target is None else target == (step, source)
            if offset is not None and selected:
                image = bytearray(image)
                image[offset] ^= 1
            return image

        with ThreadPoolExecutor(1) as pool, patch.object(tryit, "check_step", compile_step):
            with redirect_stdout(io.StringIO()):
                tryit.check_steps(jobs, examples, images, [], pool)

    def test_matching_images(self):
        self.check_images()

    def test_digits_cannot_truncate_298_to_42(self):
        with self.assertRaises(ValueError):
            self.check_images(("digits", b"298"), 86)

    def test_leading_zero_is_octal_only_in_c(self):
        for step, source in [("digits", b"010"), ("literal", b"int main(void) { return 010; }\n")]:
            # Flip a high byte. The guest still reports the expected low byte.
            with self.subTest(step=step), self.assertRaisesRegex(ValueError, "offset 85"):
                self.check_images((step, source), 86)

    def test_identical_short_programs_can_share_a_bad_header(self):
        for offset in (68, 72):
            with self.subTest(offset=offset), self.assertRaises(ValueError):
                self.check_images(offset=offset)

    def test_both_segment_lengths_and_helper_instructions(self):
        for step, source in [("pair", b"load.md"), ("math", b"cc-expressions.md")]:
            for offset in (68, 72, 84, -10, -1):
                with self.subTest(step=step, offset=offset), self.assertRaises(ValueError):
                    self.check_images((step, source), offset)

    def test_whole_file_matches_include_the_last_byte(self):
        for step, page in WHOLE_FILES:
            with self.subTest(page=page), self.assertRaisesRegex(ValueError, page):
                self.check_images((step, page.encode()), -1)
