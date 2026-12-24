"""Exercise the Bash helper with stand-ins for extraction and guest execution."""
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
        boot = self.cwd / "boot"
        boot.mkdir(parents=True)
        self.trace = self.cwd / "trace"
        (self.cwd / "program").write_bytes(PROGRAM)
        (boot / "lesson.py").write_text("""\
from pathlib import Path
import sys
_, action, job, option, out = sys.argv
assert (action, option) == ('build', '-o')
assert Path(out).read_bytes() == b''
with open("trace", "ab") as trace:
    trace.write(Path(job).read_bytes() + sys.stdin.buffer.read())
if Path("refuse").exists():
    print("bad input", file=sys.stderr)
    sys.exit(131)
program = Path("program").read_bytes()
Path(out).write_bytes(program)
print(len(program))
print("exit 42")
""")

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

    def test_named_then_handwritten_preserve_exact_input(self):
        result = self.shell("""
            build digits
            build <<< 17
            cmp "$work/out" program && test ! -x "$work/out"
        """, "42")
        self.assertEqual(result.stdout, REPORT * 2)
        self.assertEqual(result.stderr, "")
        self.assertEqual(self.trace.read_bytes(), b"published digits\n42handwritten\n17\n")

    def test_extraction_failure_does_not_reuse_last_build(self):
        result = self.shell("""
            build emit
            build unknown
            rc=$?
            test ! -s "$work/out" || exit 1
            exit "$rc"
        """, status=2)
        self.assertEqual(result.stdout, REPORT)
        self.assertEqual(self.trace.read_text(), "published emit\n")

    def test_compiler_failure_preserves_diagnostic_and_status(self):
        result = self.shell("build emit\ntouch refuse\nbuild", status=131)
        self.assertEqual(result.stdout, REPORT)
        self.assertEqual(result.stderr, "bad input\n")
        self.assertEqual(self.trace.read_text(), "published emit\nhandwritten\n")
