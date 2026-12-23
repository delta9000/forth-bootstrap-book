"""Exercise the Bash helper with stand-ins for the extractor, seed and program."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


TOOLS = Path(__file__).resolve().parents[1]
PROGRAM = b"\x7fELFstub"
REPORT = f"{len(PROGRAM)}\nexit 42\n"


class LessonListing(unittest.TestCase):
    def test_printed_helper_matches_the_file(self):
        chapter = (TOOLS.parent / "book/cc-first.md").read_bytes()
        helper = (TOOLS / "lesson.sh").read_bytes()
        self.assertIn(b"```sh\n" + helper + b"```\n", chapter)


class LessonShell(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="lesson test ")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.mine = self.root / "forth-notes/cc.fth"
        self.mine.parent.mkdir()
        self.mine.write_text("handwritten\n")
        tools = self.root / "tools"
        tools.mkdir()
        shutil.copyfile(TOOLS / "lesson.sh", tools / "lesson.sh")
        (tools / "steps.py").write_text("""\
import sys
if sys.argv[1] == 'unknown':
    sys.exit(2)
print('published', sys.argv[1])
""")
        self.cwd = self.root / "forth-bootstrap"
        self.cwd.mkdir()
        self.trace = self.cwd / "trace"
        runner = self.cwd / "runner"
        runner.write_text("""#!/bin/sh
if [ "$1" = ./seed-forth ]; then exec "$@"; fi
test -x "$1" && cmp -s "$1" program || exit 1
echo ran >> trace
exit 42
""")
        runner.chmod(0o700)
        (self.cwd / "program").write_bytes(PROGRAM)
        seed = self.cwd / "seed-forth"
        seed.write_text("""\
#!/bin/sh
echo "$1" >> trace
cat "$2" - >> trace
cat program
if [ -f refuse ]; then
    echo 'bad input' >&2
    exit 131
fi
""")
        seed.chmod(0o700)

    def shell(self, commands, stdin="", status=0):
        env = dict(PATH=os.environ["PATH"], HOME=str(self.root), TMPDIR=str(self.root))
        result = subprocess.run(["bash", "-c", "source ../tools/lesson.sh\n" + commands],
                                cwd=self.cwd, env=env, input=stdin, capture_output=True,
                                text=True, timeout=5)
        self.assertEqual(result.returncode, status, result.stderr)
        self.assertEqual(self.mine.read_text(), "handwritten\n")
        return result

    def test_setup_leaves_input_alone_and_makes_fresh_directories(self):
        result = self.shell("""
            first=$work
            [[ -d "$first" ]] && touch "$first/keep" || exit 1
            source ../tools/lesson.sh
            [[ -f "$first/keep" && -d "$work" && ! -e "$work/keep" ]] || exit 1
            cat
        """, "unread\n")
        self.assertEqual(result.stdout, "unread\n")
        self.assertFalse(self.trace.exists())

    def test_named_then_handwritten_with_runner_and_stdin(self):
        result = self.shell("""
            wrap() { echo "wrapped ${1##*/}" >> trace; ./runner "$@"; }
            runner=(wrap)
            build digits
            build <<< 17
        """, "42\n")
        self.assertEqual(result.stdout, REPORT * 2)
        self.assertEqual(self.trace.read_text().splitlines(), [
            "wrapped seed-forth", "forth/010-lib.fth", "published digits", "42",
            "wrapped out", "ran",
            "wrapped seed-forth", "forth/010-lib.fth", "handwritten", "17",
            "wrapped out", "ran",
        ])

    def test_extraction_failure_does_not_reuse_last_build(self):
        result = self.shell("""
            runner=(./runner)
            build emit
            build unknown
            rc=$?
            test ! -s "$work/out" || exit 1
            exit "$rc"
        """, status=2)
        self.assertEqual(result.stdout, REPORT)
        self.assertEqual(self.trace.read_text(), "forth/010-lib.fth\npublished emit\nran\n")

    def test_empty_or_text_output_is_never_run(self):
        for bad in (b"", b"#!/bin/sh\necho ran >> trace\n"):
            with self.subTest(output=bad):
                (self.cwd / "program").write_bytes(bad)
                result = self.shell("build", status=1)
                self.assertIn("Expected an ELF", result.stderr)
                self.assertNotIn("ran", self.trace.read_text())

    def test_compiler_failure_never_runs_even_executable_output(self):
        result = self.shell("runner=(./runner)\nbuild emit\ntouch refuse\nbuild", status=131)
        self.assertEqual(result.stdout, REPORT)
        self.assertEqual(result.stderr, "bad input\n")
        self.assertEqual(self.trace.read_text(), "forth/010-lib.fth\npublished emit\nran\n"
                                                "forth/010-lib.fth\nhandwritten\n")
