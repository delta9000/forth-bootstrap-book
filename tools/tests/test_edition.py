"""Exercise the publication boundary without running seed or generated code."""
import ast
import contextlib
import hashlib
import importlib.util
import io
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

TOOLS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOLS))
import edition

spec = importlib.util.spec_from_file_location("tryit", TOOLS / "check-tryit.py")
tryit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tryit)


class SourceContract(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.src = Path(folder.name)
        self.layers = ["forth/020-cc-arena.fth", "cc/030-cc-io.fth"]
        self.files = {name: b"example\n" for name in
                      [edition.SEED, edition.LIBRARY, *self.layers, *edition.JOBS, *edition.BOOT]}
        self.files[edition.IMAGE] = bytes(510) + b"\x55\xaa"
        self.files[edition.LAYERS] = "".join(f"include {p}\n" for p in self.layers).encode()
        for path, data in self.files.items():
            target = self.src / path
            target.parent.mkdir(exist_ok=True, parents=True)
            target.write_bytes(data)
        digest = hashlib.sha256(self.files[edition.IMAGE]).hexdigest()
        (self.src / "boot/pins.sha256").write_text(digest + "  sector.bin\n")

    def test_sector_listing_preserves_source_and_checks_addresses(self):
        rows = [body for _, tag, body in edition.fences(edition.published_files())
                if tag == ["text", "file=boot/sector.s"]]
        self.assertEqual(len(rows), 1)
        listing = rows[0]
        src, binary = edition.sector_listing(listing)
        windows, same = edition.sector_listing(listing.replace("\n", "\r\n"))
        self.assertEqual(windows, src.replace("\n", "\r\n"))
        self.assertEqual(same, binary)
        for damaged in (listing.replace("7C00  FA", "7C01  FA", 1),
                        listing.replace("7DFE  55 AA", "7DFE  AA 55", 1)):
            with self.assertRaises(ValueError):
                edition.sector_listing(damaged)

    def test_edited_sector_must_match_the_pin(self):
        self.files[edition.IMAGE] = b"X" + self.files[edition.IMAGE][1:]
        with self.assertRaisesRegex(ValueError, "boot/pins"):
            self.verify()

    def verify(self):
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            edition.verify(self.files, self.src)

    def test_file_set_bytes_and_line_endings(self):
        self.verify()
        self.files[edition.LIBRARY] = b"example\r\n"
        with self.assertRaisesRegex(ValueError, "source mismatch"):
            self.verify()
        del self.files[edition.LIBRARY]
        with self.assertRaisesRegex(ValueError, "missing listings"):
            self.verify()

    def test_unlisted_numbered_layer(self):
        (self.src / "cc/040-new.fth").touch()
        with self.assertRaisesRegex(ValueError, "all numbered layers"):
            self.verify()

    def test_repeated_and_reordered_layers(self):
        for order in (self.layers[::-1], self.layers * 2):
            (self.src / edition.LAYERS).write_text("".join(f"include {p}\n" for p in order))
            with self.assertRaisesRegex(ValueError, "numeric order"):
                self.verify()

    def test_only_summary_order_contributes(self):
        (self.src / "SUMMARY.md").write_text("- [B](b.md)\n- [A](a.md)\n")
        for page in "abc":
            (self.src / f"{page}.md").write_text(
                f"```hex0 file={edition.SEED}\n{page}\n```\n")
        blocks = edition.fences(edition.published_files(self.src))
        self.assertEqual(edition.tangle(blocks), {edition.SEED: b"b\na\n"})

    def test_excerpt_repeats_consecutive_whole_lines_without_adding_source(self):
        files = [("seed", ["hex0", f"file={edition.SEED}"], "01\n"),
                 ("part1", ["forth", "file=cc/sample.fth"], "one\ntwo\n"),
                 ("part2", ["forth", "file=cc/sample.fth"], "three\n")]

        def with_excerpt(text, path="cc/sample.fth", span="2-3"):
            info = ["forth", f"excerpt={path}", f"lines={span}"]
            return edition.tangle([("chapter", info, text), *files])

        self.assertEqual(with_excerpt("two\nthree\n"), edition.tangle(files))
        for text in ("one\nthree\n", "two \n", "wo\n", "", "\n"):
            with self.assertRaisesRegex(ValueError, "chapter: excerpt"):
                with_excerpt(text)
        for span in ("0-3", "1-2", "2-4", "3-2", "2", ""):
            with self.assertRaisesRegex(ValueError, "chapter: excerpt"):
                with_excerpt("two\nthree\n", span=span)
        with self.assertRaisesRegex(ValueError, "missing.fth"):
            with_excerpt("two\n", "cc/missing.fth")

    def test_unclosed_fence(self):
        page = self.src / "bad.md"
        page.write_text("```forth example=seed status=0\n")
        with self.assertRaisesRegex(ValueError, "unclosed fence"):
            list(edition.fences([page]))

    def test_seed_chunks_are_used_once_and_paths_stay_relative(self):
        chunk = ("a", ["hex0", "chunk=part"], "01\n")
        root = ("b", ["hex0", f"file={edition.SEED}"], "<<part>>\n")
        self.assertEqual(edition.tangle([root, chunk])[edition.SEED], b"01\n")
        for extra in ([root], [root, root, chunk], [root, chunk, chunk],
                      [root, chunk, ("c", ["hex0", "chunk=other"], "02\n")],
                      [root, chunk, ("d", ["forth", "file=../out.fth"], "bye\n")]):
            with self.assertRaises(ValueError):
                edition.tangle(extra)


class BuildComparison(unittest.TestCase):
    @staticmethod
    def seed_image():
        source = edition.tangle(edition.fences(edition.published_files()))[edition.SEED]
        return bytes.fromhex(re.sub(r"[;#].*", "", source.decode("ascii")))

    def test_seed_size_and_pin_from_the_published_hex(self):
        image = self.seed_image()
        size = len(image)
        self.assertEqual(int.from_bytes(image[68:72], "little"), size)  # p_filesz
        pin = (edition.SOURCE / "tests/pins/seed.sha256").read_text().split()
        self.assertEqual(pin, [hashlib.sha256(image).hexdigest(), "seed-forth"])
        chapter = (edition.BOOK / "hex0.md").read_text()
        self.assertIn(f"{size:,}-byte", chapter)
        self.assertIn(f"`{size} bytes`", chapter)
        for page in edition.published_files():
            if page.name not in ("hex0.md", "LICENSE.md"):
                self.assertNotIn("hex0", page.read_text().lower(), page)

    def test_twice_calls_the_dup_in_this_seed(self):
        image = self.seed_image()
        base = int.from_bytes(image[60:64], "little")  # p_vaddr
        entry = bytes(4) + b"\x00\x03dup"  # full link, tag, count, name
        address = base + image.index(entry) + 4  # address of the tag
        xt = address + 2 + len("dup")
        reader = (edition.BOOK / "hex0.md").read_text()
        self.assertIn(f"0x{address:08X} + 2 + 3 = 0x{xt:08X}", reader)
        store = image.index(b"\x01!") - 1
        tag = image[store]
        self.assertEqual(base + store - (tag >> 1), address)
        self.assertIn(f"0x{base + store:08X} minus {tag >> 1}", reader)

        chapter = (edition.BOOK / "hex0.md").read_text()
        target = int(re.search(r"^code address of dup +(0x\w+)", chapter, re.M)[1], 16)
        code = bytes.fromhex(re.search(r"^first seven bytes +([A-F0-9 ]+)$", chapter, re.M)[1])
        self.assertEqual(code[:3], b"\x6a\x00\xe8")
        after = 0x0805A000 + 6 + len("twice") + 7
        self.assertEqual(xt, target)
        displacement = int.from_bytes(code[3:], "little", signed=True)
        self.assertEqual(after + displacement, xt)
        self.assertIn(f"{displacement} = 0x{displacement & 0xffffffff:08X}", chapter)

        semicolon = image.index(b"\x01;") - 1
        tag = image[semicolon]
        self.assertEqual(tag & 1, 1)
        self.assertEqual(semicolon - (tag >> 1), image.index(b"\x05state") - 1)
        self.assertIn(f"{tag} = 2 × {tag >> 1} + {tag & 1}", chapter)

    def test_original_find_byte_before_the_library_redirect(self):
        source = (edition.SOURCE / "boot/reader.fth").read_text()
        find = source.split("code: find\n", 1)[1]
        first = int(re.match(r"(\d+) c,", find)[1])
        arena = (edition.BOOK / "arena.md").read_text()
        self.assertIn(f"status becomes {first} (hex `{first:02X}`)", arena)

    def test_source_ranges_follow_the_pinned_files(self):
        sections = re.compile(
            r"^<summary>[^\n]* · lines (\d+)–(\d+)</summary>\n\n"
            r"```forth file=(\S+)\n(.*?)^```$", re.M | re.S)
        for chapter in edition.BOOK.glob("cc-*.md"):
            text = chapter.read_text()
            matches = sections.findall(text)
            self.assertEqual(len(matches), text.count(" · lines "), chapter)
            for first, last, name, body in matches:
                lines = (edition.SOURCE / name).read_text().splitlines(keepends=True)
                self.assertGreaterEqual(int(first), 1)
                self.assertLessEqual(int(last), len(lines))
                self.assertEqual(body, "".join(lines[int(first) - 1:int(last)]), name)

    def test_first_twice_compiled_by_the_boot_sector(self):
        sector = edition.tangle(edition.fences(edition.published_files()))[edition.IMAGE]
        chapter = (edition.BOOK / "boot.md").read_text()
        rows = re.findall(r"^(30[0-9a-f]{3})  ([0-9a-f]{2}(?: [0-9a-f]{2})*)  +\S", chapter, re.M)
        addresses = [int(address, 16) for address, _ in rows]
        parts = [bytes.fromhex(raw) for _, raw in rows]
        self.assertEqual(addresses, [0x30000, 0x30004, 0x3000b, 0x30012, 0x30019])
        self.assertEqual(list(map(len, parts)), [4, 7, 7, 7, 3])
        link, header, dup, add, ret = parts
        self.assertEqual(header, b"\x00\x05twice")
        self.assertEqual(ret, b"\xc2\x04\x00")  # RET 4

        base = 0x7c00
        latest = sector.index(b"\x66\xc7\x46\x08") + 4  # MOV word [ESI+8], imm16
        tag = int.from_bytes(link, "little") - base
        self.assertEqual(base + tag, int.from_bytes(sector[latest:latest + 2], "little"))
        self.assertEqual(sector[tag + 1:tag + 3], b"\x01:")
        targets = {}
        while True:
            end = tag + 2 + sector[tag + 1]
            targets[sector[tag + 2:end]] = base + end
            distance = sector[tag] >> 1
            if not distance:
                break
            tag -= distance
        for code, after, word in [(dup, addresses[3], b"dup"), (add, addresses[4], b"+")]:
            self.assertEqual(code[:3], b"\x6a\x00\xe8")
            self.assertEqual(after + int.from_bytes(code[3:], "little", signed=True), targets[word])

        # The chapters before the boot listing work out this call by hand.
        reader = (edition.BOOK / "reader.md").read_text()
        compiler = (edition.BOOK / "compiler-loop.md").read_text()
        tag = targets[b"dup"] - 5
        swap = targets[b"swap"] - 6
        self.assertIn(f"0x{tag:04X} + 2 + 3 = 0x{targets[b'dup']:04X}", reader)
        self.assertEqual(swap - (sector[swap - base] >> 1), tag)
        self.assertIn(f"0x{swap:04X} minus {swap - tag}", reader)
        immediate = sector[targets[b";"] - 3 - base]
        self.assertEqual(immediate & 1, 1)
        self.assertIn(f"{immediate} = 2 × {immediate >> 1} + 1", compiler)
        shown = re.search(r"^first seven bytes +([A-F0-9 ]+)$", compiler, re.M)[1]
        self.assertEqual(bytes.fromhex(shown), dup)
        offset = targets[b"dup"] - addresses[3]
        self.assertIn(f"{offset} = 0x{offset & 0xffffffff:08X}", compiler)

    def test_register_example_uses_the_pinned_forth_words(self):
        chapter = (edition.BOOK / "boot.md").read_text()
        kernel = (edition.SOURCE / "boot/kernel.fth").read_text()
        self.assertIn("eax ebx mov,", kernel.splitlines())
        definitions = []
        for path, words in [(edition.LIBRARY, ["cell[]"]),
                            ("boot/x86.fth", ["reg-no", "modrm,", "mov,"])]:
            source = (edition.SOURCE / path).read_text()
            for word in words:
                # More than one definition may share a source line.
                pattern = rf"^: {re.escape(word)} [^;\n]+;"
                definitions.append(re.search(pattern, source, re.M)[0])
        self.assertIn("```forth\n" + "\n".join(definitions) + "\n```", chapter)

    def test_tinycc_startup_wrapper(self):
        chapter = (edition.BOOK / "tinycc.md").read_text()
        wrapper = (edition.SOURCE / "tinycc/mes-libc-native.c").read_bytes()
        shown = re.search(r"```c\n(.*?)\n```", chapter, re.S)[1]
        self.assertEqual((shown + "\n").encode(), b"".join(wrapper.splitlines(keepends=True)[-7:]))

    def test_destinations_of_the_three_calls_to_main(self):
        chapter = (edition.BOOK / "tinycc.md").read_text()
        # The host builds are checked separately. Decode the bytes in the table.
        start = int(re.search(r"Call at `(0x[0-9a-f]+)`", chapter)[1], 16)
        self.assertEqual(start, 0x90)
        calls = re.findall(r" bytes \| `(e8(?: [0-9a-f]{2}){4})` \|", chapter)
        self.assertEqual(len(calls), 3)
        for call, target in zip(calls, (0xc0, 0xe1, 0x10bf)):
            raw = bytes.fromhex(call)
            distance = int.from_bytes(raw[1:], "little", signed=True)
            self.assertEqual(start + len(raw) + distance, target)
            self.assertIn(hex(target), chapter)
        self.assertIn(f"315\n{calls[1]}\nexit 43", chapter)
        self.assertIn(f"Expect `{calls[2]}`", chapter)

    def test_first_agreement_and_local_compiler_pins(self):
        chapter = (edition.BOOK / "tinycc.md").read_text()
        rows = re.findall(r"^\| `(tcc[\w-]*)` \| `([0-9a-f]{8})` \| `([0-9a-f]{8})` \|", chapter, re.M)
        self.assertEqual([name for name, *_ in rows], ["tcc-mes", "tcc-boot0", "tcc-boot1", "tcc"])
        self.assertEqual([ours == published for _, ours, published in rows], [False, False, True, True])
        pins = (edition.SOURCE / "tests/pins/tinycc.sha256").read_text()
        local = {path: digest[:8] for digest, path in re.findall(r"^([0-9a-f]{64})  (\S+)$", pins, re.M)}
        self.assertEqual(rows[0][1], local["tinycc/tcc-first"])
        self.assertEqual(rows[1][1], local["tinycc/junction/usr/bin/tcc-boot0"])
        # The book's exercises need no upstream archives. Compare its
        # prefixes with the pinned project's transcription. The boot
        # checks the last two compilers against the upstream manifest.
        comparison = (edition.SOURCE / "tinycc/README.md").read_text()
        upstream = re.findall(r"^\| *`/usr/bin/(tcc[\w-]*)` *\| *`([0-9a-f]{8})(?:…|\.\.\.)?` *\|",
                              comparison, re.M)
        self.assertEqual([(name, digest) for name, _, digest in rows], upstream)
        sources = (edition.SOURCE / "tinycc/SOURCES").read_text()
        commit = re.search(r"live-bootstrap-([0-9a-f]{40})\.tar\.gz", sources)[1]
        self.assertIn(f"fosslinux/live-bootstrap/blob/{commit}/steps/tcc-0.9.26/"
                      "tcc-0.9.26.x86.checksums", chapter)

    def test_linked_exit_walkthrough(self):
        chapter = (edition.BOOK / "tinycc.md").read_text()
        script = (edition.SOURCE / "tests/tinycc/answer.py").read_text().splitlines()
        line = int(re.search(r"pdb -c 'break (\d+)'", chapter)[1])
        self.assertIn("guest TinyCC: twice(21) exited 42", script[line - 1])
        # Check the printed byte counts, patched target and common exit.
        # The two files themselves are produced by the separate full boot.
        rows = re.search(r"^```text\n(e8 [0-9a-f ]+)\n(e8 [0-9a-f ]+)\n```$", chapter, re.M)
        obj, exe = map(bytes.fromhex, rows.groups())
        for start, row in [(0x34, obj), (0x74, exe)]:
            call = start + 0x34
            self.assertIn(f".read_bytes()[{call:#x}:{call + len(row):#x}]", chapter)
            self.assertEqual(row[5:], bytes.fromhex("89 c3 b8 01 00 00 00 cd 80"))
        # R_386_PC32 uses the field address. The processor uses the next instruction.
        addend = int.from_bytes(obj[1:5], "little", signed=True)
        distance = int.from_bytes(exe[1:5], "little", signed=True)
        self.assertEqual(addend, -4)
        self.assertEqual(distance, 0xcf + addend - 0xa9)
        self.assertEqual(0xad + distance, 0xcf)

    def test_last_c_example_is_the_program_sent_to_guest_tinycc(self):
        # Read the literal without importing or running the boot test.
        script = (edition.SOURCE / "tests/tinycc/answer.py").read_text()
        source, = [ast.literal_eval(node.value) for node in ast.parse(script).body
                   if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name)
                   and node.targets[0].id == "SOURCE"]
        chapter = (edition.BOOK / "tinycc.md").read_text()
        examples = re.findall(r"^```c\n(.*?)^```$", chapter, re.M | re.S)
        self.assertEqual(examples[-1], source)


class ExecutedExamples(unittest.TestCase):
    def test_expectations_are_explicit(self):
        for tag in ("forth example=sector status=42", "forth example=primitives stack=-1",
                    "c example=sector stack=2", "forth example=sector stack=42 status=0",
                    "c example=compiler", "c example=compiler status=256",
                    "forth example=seed error=2 line=1", "sh example=seed status=0",
                    "forth example=seed status=0 hex=0", "forth example=seed status=0 hex=gg",
                    "c example=compiler status=1 output=hello", "c example=compiler error=131", "forth example=library status=0 typo=1",
                    "forth example=functions status=42", "c example=functions status=42 output=hi"):
            with self.assertRaises(ValueError, msg=tag):
                list(tryit.examples([("sample", tag.split(), "source\n")]))

    def test_return_stack_diagrams(self):
        def trace(page):
            text = (edition.BOOK / page).read_text()
            table = text.split('<div class="stack-trace">', 1)[1].split('</div>', 1)[0]
            rows = re.findall(r"^\| .*? \| (.*?) \| (.*?) \|$", table, re.M)[1:]
            return [(data.strip("*`"), ret.replace("`", "").replace("*", "")) for data, ret in rows]

        # The two calls to >r must preserve R and their own temporary return T.
        def to_return_stack(value):
            return [(value, "R"), (value, "R T"), ("—", f"R {value} T"), ("—", f"R {value}")]

        self.assertEqual(trace("seed.md"), to_return_stack("21") + [
            ("—", "R 21 U"), ("21", "R U"), ("21", "R"), ("21", "—")])
        self.assertEqual(trace("library.md"), to_return_stack("xt") + [
            ("—", "R"), ("21", "R"), ("21", "—")])

    def test_price_and_argument_stacks(self):
        def stacks(page):
            section = (edition.BOOK / page).read_text().split('<div class="stack-trace">')[1]
            rows = re.findall(r"^\| .*? \| (.*?) \|$", section.split('</div>')[0], re.M)
            return [re.findall(r"`([^`]+)`", row) for row in rows[1:]]

        self.assertEqual(stacks("control.md"), [
            ["0", "2"], ["0", "1"], ["1", "0"], ["1", "0", "1"],
            ["1", "0", "9"], ["1", "9"], ["9", "1"]])
        self.assertEqual(stacks("cc-functions.md"), [
            ["2", "0"], ["2", "0", "2"], ["2", "0", "1"],
            ["2", "0", "1", "0"], ["2", "0", "true"], ["2", "0"]])

    def test_argument_order_and_exchange(self):
        # The actual two-argument call, starting with the load of 49.
        image = bytes(0x10a) + bytes.fromhex("""
            b8 31 00 00 00 99 52 50 b8 07 00 00 00 99 52 50
            8b 84 24 00 00 00 00 8b 8c 24 08 00 00 00
            89 8c 24 00 00 00 00 89 84 24 08 00 00 00
            8b 84 24 04 00 00 00 8b 8c 24 0c 00 00 00
            89 8c 24 04 00 00 00 89 84 24 0c 00 00 00
            e8 69 ff ff ff 81 c4 10 00 00 00""")
        tryit.check_exchange(image, 2)
        for index in (0x10b, 0x124, 0x139, 0x153, 0x159):
            damaged = bytearray(image)
            damaged[index] ^= 1
            with self.subTest(offset=index), self.assertRaisesRegex(ValueError, "gap"):
                tryit.check_exchange(damaged, 2)

    def test_compiler_cursor_trace(self):
        source = (edition.BOOK / "load.md").read_text()
        program = re.search(r"^int main.*$", source, re.M)[0].encode()
        keyword_end = program.index(b"return") + len(b"return")
        number_end = program.index(b"42") + 2
        semicolon_end = program.index(b";") + 1
        chapter = (edition.BOOK / "cc-statements.md").read_text()
        table = chapter.split('<div class="cursor-trace">', 1)[1].split('</div>', 1)[0]
        rows = re.findall(r"^\| .*? \| (\d+) \| (.*?) \| `(0x[0-9a-f]+)` \|$", table, re.M)
        actual = [(int(i), token.strip("`"), int(out, 16)) for i, token, out in rows]
        self.assertEqual(actual, [
            (keyword_end, "none", 0xcc), (number_end, "none", 0xcc),
            (number_end, "42", 0xcc), (semicolon_end, ";", 0xd2),
            (semicolon_end, ";", 0xd8), (semicolon_end, "none", 0xd8),
        ])

    def test_call_bytes_in_the_trace_match_the_example(self):
        chapter = (edition.BOOK / "hex0.md").read_text()
        shown = re.search(r"^first seven bytes +([A-F0-9 ]+)$", chapter, re.M)[1]
        expected = re.search(r"example=seed status=0 hex=(\w+)", chapter)[1]
        self.assertEqual(bytes.fromhex(shown), bytes.fromhex(expected))

    def test_losing_a_worked_trace_is_an_error(self):
        cases = list(tryit.examples(edition.fences(edition.published_files())))
        tryit.required_cases(cases)
        for i, (where, *_) in enumerate(cases):
            with self.assertRaisesRegex(ValueError, where.split(":")[0]):
                tryit.required_cases(cases[:i] + cases[i+1:])

    def test_exit_and_both_streams_are_exact(self):
        for status, out, err in ((0, b"Hi\n", b""), (2, b"Hi", b""), (2, b"Hi\n", b"oops")):
            result = subprocess.CompletedProcess([], status, out, err)
            with patch.object(tryit.subprocess, "run", return_value=result), self.assertRaises(ValueError):
                tryit.run(["seed"], status=2, out=b"Hi\n")

    def test_refusal_must_leave_no_output(self):
        def writes_output(argv, **kwargs):
            Path(argv[argv.index("-o") + 1]).touch()
        with patch.object(tryit, "run", side_effect=writes_output), self.assertRaisesRegex(
                ValueError, "left an output"):
            tryit.check_example("refusal", "compiler", "bad\n", {"error": "131", "line": "1"}, [])

    def test_displayed_hex_in_both_programs(self):
        source = (edition.BOOK / "load.md").read_text()
        variant = (edition.BOOK / "cc-program.md").read_text()
        program = re.search(r"^int main.*$", source, re.M)[0].encode()
        chars, original = re.search(r"```text\n(.*)\n(.*)\n```", source).groups()
        changed = re.search(r"```text\n226\n(.*)\nexit 42\n```", variant)[1]
        self.assertEqual(program[24:27], bytes.fromhex(chars))
        self.assertEqual(bytes.fromhex(original), bytes.fromhex("b8 2a 00 00 00 99 99 8d 65 08 5d c3"))
        tryit.check_pair(bytes(0xcc) + bytes.fromhex(original), bytes(0xcc) + bytes.fromhex(changed))

    def test_byte_puzzle_tracks_both_solutions(self):
        chapter = (edition.BOOK / "cc-program.md").read_text()
        # The checker collects these two results in publication order.
        programs = re.findall(r"^```c example=compiler status=42\n(.*?)^```", chapter, re.M | re.S)
        self.assertEqual(programs, [f"int main(void) {{ return {n}; }}\n" for n in (298, 554)])
        self.assertIn("| Return | 204 | 205 | **206** | 207 | 208 |", chapter)
        for n in (42, 298):
            row = next(line for line in chapter.splitlines() if line.startswith(f"| {n} |"))
            octets = bytes.fromhex(" ".join(re.findall(r"`([0-9a-f]{2})`", row)))
            self.assertEqual(octets, b"\xb8" + n.to_bytes(4, "little"))
        third = b"\xb8" + (554).to_bytes(4, "little")
        self.assertIn(f"`{third.hex(' ')}`", chapter)
        base = bytes(204) + b"\xb8\x2a\0\0\0" + bytes(17)
        changed = base[:204] + third + base[209:]
        tryit.check_pair(base, changed, groups=2)
        for bad in (changed[:-1], changed + b"x", base[:206] + b"\x01" + base[207:]):
            with self.assertRaisesRegex(ValueError, "0xce"):
                tryit.check_pair(base, bad, groups=2)

    def test_only_the_second_byte_of_the_operand_changes(self):
        original = bytes(226)
        variant = bytearray(original)
        variant[0xce] = 1
        tryit.check_pair(original, variant)
        for other in (original, variant[:-1], variant + b"x", bytes([1]) + variant[1:]):
            with self.assertRaisesRegex(ValueError, "0xce"):
                tryit.check_pair(original, other)

    def test_missing_saved_operand(self):
        image = bytearray(0xdc)
        for pos in (0xd2, 0xda):
            image[pos:pos + 2] = bytes.fromhex("52 50")
        tryit.check_trace("cc-expressions.md", image)
        for pos in (0xd2, 0xda):
            changed = image.copy()
            changed[pos] = 0x90
            with self.assertRaisesRegex(ValueError, f"offset {pos:#x}"):
                tryit.check_trace("cc-expressions.md", changed)

    def test_wrapper_call_skips_setup(self):
        image = bytearray(315)
        image[0x90:0x95] = bytes.fromhex("e8 4c 00 00 00")
        image[0xcc:0xd1] = bytes.fromhex("b8 01 00 00 00")
        image[0xe1:0xed] = bytes.fromhex("55 83 ec 08 89 e5 81 ec 00 00 00 00")
        for offset, target in ((0xed, 0xc0), (0xf4, 0x119)):
            distance = target - (offset + 5)
            image[offset] = 0xe8
            image[offset + 1:offset + 5] = distance.to_bytes(4, "little", signed=True)
        tryit.check_trace("tinycc.md", image)
        with self.assertRaisesRegex(ValueError, "315-byte"):
            tryit.check_trace("tinycc.md", image[:-1])
        # Using the old distance would still produce a valid call, but to setup.
        image[0x91] = 0x2b
        with self.assertRaisesRegex(ValueError, "offset 0x90"):
            tryit.check_trace("tinycc.md", image)

    def test_changed_branch_displacement(self):
        image = bytearray(0x110)
        image[0xeb:0xf1] = bytes.fromhex("0f 84 1f 00 00 00")
        tryit.check_trace("cc-branch.md", image)
        image[0xed] += 1
        with self.assertRaisesRegex(ValueError, "offset 0xeb"):
            tryit.check_trace("cc-branch.md", image)


if __name__ == "__main__":
    unittest.main()
