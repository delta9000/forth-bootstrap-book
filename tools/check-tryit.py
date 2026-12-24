#!/usr/bin/env python3
"""Run tagged Forth and C programs by filename, without evaluating shell listings."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from typing import NamedTuple

from steps import programs
from edition import SOURCE, fences, published_files


def examples(blocks):
    for where, info, body in blocks:
        lang, tag, *args = info
        if not tag.startswith("example="):
            continue
        kind = tag[8:]
        if kind in {"sector", "primitives"}:
            if (lang != "forth" or not body.strip() or len(args) != 1
                    or not re.fullmatch(r"stack=\d+(,\d+)*", args[0])):
                raise ValueError(f"{where}: expected the stack after a Forth exercise")
            yield where, kind, body, {"stack": args[0][6:]}
            continue
        if {"seed": "forth", "library": "forth", "compiler": "c", "functions": "c"}.get(kind) != lang:
            raise ValueError(f"{where}: unknown example or language {info}")
        metadata = " ".join(args)
        if kind == "compiler":
            pattern = r"status=\d+|error=[1-9]\d* line=[1-9]\d*"
        elif kind == "functions":
            pattern = r"status=\d+"
        else:
            pattern = r"status=\d+( (output=\S+|hex=(?:[0-9a-fA-F]{2})+))?"
        if not re.fullmatch(pattern, metadata):
            raise ValueError(f"{where}: invalid example expectations {metadata}")
        expect = dict(item.split("=", 1) for item in args)
        if not body.strip() or int(expect.get("status", expect.get("error"))) > 255:
            raise ValueError(f"{where}: empty example or invalid status")
        yield where, kind, body, expect


def run(argv, *, status=0, out=b"", err=b"", image=None):
    result = subprocess.run(argv, cwd=SOURCE, stdin=subprocess.DEVNULL,
                            capture_output=True, timeout=180)
    if image is not None and image.exists():
        out = f"{image.stat().st_size}\n".encode() + out
    got = result.returncode, result.stdout, result.stderr
    if got != (status, out, err):
        raise ValueError(f"expected status/stdout/stderr {(status, out, err)!r}, got {got!r}")


class Refusal(NamedTuple):
    code: int
    stderr: bytes


def diagnostic(expect):
    code = int(expect["error"])
    return Refusal(code, f"cc: line {expect['line']}: error {code}\n".encode())


def check_example(where, kind, body, expect, runner):
    with tempfile.TemporaryDirectory() as folder:
        job = Path(folder) / ("job.c" if kind == "compiler" else "job.fth")
        job.write_bytes(body.encode())
        if kind in ("sector", "primitives"):
            cells = expect["stack"].replace(",", " ")
            run([*runner, kind, job], out=f"stack {cells}\n".encode())
            return
        if kind == "compiler":
            program = Path(folder) / "answer"
            command = [*runner, "cc", job, "-o", program]
            if "error" in expect:
                refusal = diagnostic(expect)
                run(command, status=refusal.code, err=refusal.stderr)
                if program.exists():
                    raise ValueError("refused input left an output file")
                return
            run([*command, "--run"], image=program, out=f"exit {expect['status']}\n".encode())
            image = program.read_bytes()
            check_trace(where.split(":")[0], image)
            return image
        out = (bytes.fromhex(expect["hex"]) if "hex" in expect
               else expect.get("output", "").replace(r"\n", "\n").encode())
        command = [*runner, "./seed-forth" if kind == "seed" else "run", job]
        run(command, status=int(expect["status"]), out=out)


def check_trace(page, image):
    # Check the instruction windows used in the worked file-offset traces.
    if page in {"load.md", "cc-prep.md"}:
        if len(image) != 226:
            raise ValueError(f"expected the 226-byte return-42 program, got {len(image)}")
        windows = {24: "54 80 04 08", 68: "e2 00 00 00 e2 00 00 00",
                   0x7e: "e8 5e 00 00 00", 0x90: "e8 2b 00 00 00",
                   0x95: "89 c3 b8 01 00 00 00 cd 80",
                   0xc0: "55 83 ec 08 89 e5 81 ec 00 00 00 00",
                   0xcc: "b8 2a 00 00 00 99 99 8d 65 08 5d c3",
                   0xd8: "31 c0 31 d2 8d 65 08 5d c3", 0xe1: "c3"}
    elif page == "cc-expressions.md":
        # Save 50, then 2, before loading the next operand in 50 - 2 * 4.
        windows = {0xd2: "52 50", 0xda: "52 50"}
    elif page == "tinycc.md":
        if len(image) != 315:
            raise ValueError(f"expected the 315-byte wrapper, got {len(image)}")
        # The entry call skips setup (33 bytes) and lands on the wrapper.
        windows = {0x90: "e8 4c 00 00 00", 0xcc: "b8 01 00 00 00",
                   0xe1: "55 83 ec 08 89 e5 81 ec 00 00 00 00",
                   # The wrapper calls setup behind it and app ahead of it.
                   0xed: "e8 ce ff ff ff", 0xf4: "e8 20 00 00 00"}
    elif page == "cc-locals.md":
        windows = {0xc8: "10 00 00 00", 0xcc: "8d 45 f8", 0xdb: "89 01",
                   0xdd: "8d 45 f8 31 d2 8b 00", 0xe7: "8d 45 f8 31 d2 8b 00"}
    elif page == "cc-loop.md":
        windows = {0xdd: "8d 45 f8", 0x10c: "0f 84 3a 00 00 00",
                   0x145: "89 01 e9 91 ff ff ff"}
    elif page == "cc-functions.md":
        windows = {0x90: "e8 69 00 00 00", 0xcc: "8d 45 10 31 d2 8b 00 99",
                   0xd6: "8d 45 10 31 d2 8b 00 99", 0xea: "01 c8 11 da",
                   0x10a: "b8 15 00 00 00 99 52 50 e8 a9 ff ff ff 81 c4 08 00 00 00"}
    elif page == "cc-memory.md":
        windows = {0x148: "b8 01 00 00 00 99 c1 e0 03 99",
                   0x16f: "05 00 00 00 00 83 d2 00 0f be 00 99",
                   0x186: "05 04 00 00 00 83 d2 00 8b 00 99"}
    elif page == "cc-branch.md":
        windows = {0xeb: "0f 84 1f 00 00 00"}
    else:
        return
    for offset, hex_bytes in windows.items():
        expected = bytes.fromhex(hex_bytes)
        if image[offset:offset + len(expected)] != expected:
            raise ValueError(f"expected {hex_bytes} at file offset {offset:#x}")


def check_pair(original, variant, groups=1):
    # Each additional group of 256 adds one to the second byte of the immediate.
    expected = bytearray(original)
    expected[0xce] = groups
    if variant != expected:
        raise ValueError(f"return {42 + 256 * groups} must change only the byte at 0xce to {groups:02x}")


def required_cases(cases):
    # The trace and refusal chapters must still exercise their real paths
    # if a fence loses its tag or changes mode.
    required = Counter(
        (page + ".md", kind, "status")
        for kind, pages in (
            ("seed", ["hex0"] * 10),
            ("sector", ["start"] + ["seed"] * 4 + ["reader"] + ["compiler-loop"] * 2),
            ("primitives", ["seed", "reader"]),
            ("library", ["reader"] + ["compiler-loop"] * 2 + ["library"] * 4 + ["control"] * 5 + ["arena"] * 3),
            ("functions", ["cc-functions"] * 2),
            ("compiler", ["load", "cc-prep", "cc-expressions", "cc-program", "cc-program", "cc-locals",
                          "cc-branch", "cc-loop", "cc-functions", "cc-memory", "tinycc"]),
        ) for page in pages
    )
    required["cc-expressions.md", "compiler", "error"] = 1
    seen = Counter((where.split(":")[0], kind, "error" if "error" in expect else "status")
                   for where, kind, _, expect in cases)
    if required != seen:
        raise ValueError(f"missing worked examples: {sorted(required - seen)}, "
                         f"unexpected examples: {sorted(seen - required)}")


def check_step(job, source, runner, expected: int | Refusal):
    """Feed the published Forth job C on stdin. Only a successful job may emit an ELF."""
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "stage.fth"
        path.write_bytes(job.encode())
        program = Path(folder) / "program"
        compiled = subprocess.run([*runner, "build", path, "-o", program], input=source,
                                  cwd=SOURCE, capture_output=True, timeout=180)
        if isinstance(expected, Refusal):
            got = compiled.returncode, compiled.stdout, compiled.stderr
            if program.exists() or got != (expected.code, b"", expected.stderr):
                raise ValueError(f"expected refusal {expected!r} without an image, got "
                                 f"{got[0]}, {got[1][:32]!r}, {got[2][:128]!r}")
            return
        image = program.read_bytes() if program.exists() else b""
        report = f"{len(image)}\nexit {expected}\n".encode()
        if (compiled.returncode or compiled.stderr or compiled.stdout != report
                or not image.startswith(b"\x7fELF")):
            raise ValueError(f"compiler failed ({compiled.returncode}): "
                             f"{compiled.stderr[:128]!r}, {compiled.stdout[:128]!r}, "
                             f"output starts {image[:32]!r}")
        return image


def check_exchange(image, count):
    """The gap examples exchange the two outer slots immediately before the call."""
    first, args = {2: (0x10a, (49, 7)), 3: (0x140, (61, 7, 5))}[count]
    last = (count - 1) * 8
    expected = bytearray()
    for n in args:
        # Load a positive int, sign-extend and push its high half first.
        expected.extend(b"\xb8" + n.to_bytes(4, "little") + b"\x99\x52\x50")
    # cc-native-swap-halves loads eax and ecx, then stores in reverse order.
    for half in (0, 4):
        for opcode, slot in (("8b 84", 0), ("8b 8c", last), ("89 8c", 0), ("89 84", last)):
            expected.extend(bytes.fromhex(opcode + " 24"))  # [esp + displacement]
            expected.extend((slot + half).to_bytes(4, "little"))
    after_call = first + len(expected) + 5
    expected.extend(b"\xe8" + (0xc0 - after_call).to_bytes(4, "little", signed=True))
    expected.extend(b"\x81\xc4" + (count * 8).to_bytes(4, "little"))
    if image[first:first + len(expected)] != expected:
        raise ValueError(f"gap with {count} arguments: check pushes, swap of 0 and {last}, call and cleanup")


def check_steps(jobs, examples, images, runner, pool):
    """Cross-check independently compiled files and the intermediate instruction streams."""
    cases = {where.split(":")[0]: (body.encode(), int(expect["status"]))
             for where, kind, body, expect in examples if kind == "compiler" and "status" in expect}
    literal, _ = cases["load.md"]
    # The decimal loop and the C lexer give different meanings to a leading zero.
    loads = [
        ("digits", b"17", 17), ("digits", b"298", 298), ("digits", b"010", 10),
        ("literal", b"int main(void) { return 010; }\n", 8),
    ]
    invalid = Refusal(1, b"")
    trials = [
        ("emit", b"", 42), ("digits", b"42", 42),
        ("digits", b"", invalid), ("digits", b"42;", invalid),
        ("literal", literal, 42), ("literal", b"int main(void) { return 42 }", invalid),
        ("literal", literal + b"7", invalid), ("pair", literal, 42),
        ("math", *cases["cc-expressions.md"]),
    ]
    trials.extend((step, source, value & 255) for step, source, value in loads)
    trials.extend(("math", body.encode(), diagnostic(expect))
                  for _, kind, body, expect in examples if kind == "compiler" and "error" in expect)
    # Starting with main we must match the *whole* bootstrap output.
    matches = [("main", "load.md"), ("locals", "cc-locals.md"),
               ("branch", "cc-branch.md"), ("loop", "cc-loop.md"),
               ("functions", "cc-functions.md"), ("functions", "cc-memory.md")]
    trials.extend((step, *cases[page]) for step, page in matches)
    # The two gap programs use the teaching job. Check how the compiler
    # passes the arguments as well as the result of the subtraction.
    gaps = [(body.encode(), int(expect["status"]))
            for _, kind, body, expect in examples if kind == "functions"]
    trials.extend(("functions", source, status) for source, status in gaps)
    if {step for step, _, _ in trials} != jobs.keys():
        raise ValueError("missing compiler step checks")
    results = {}
    work = [pool.submit(check_step, jobs[name], source, runner, expected)
            for name, source, expected in trials]
    for (name, source, _), future in zip(trials, work):
        try:
            results[name, source] = future.result()
        except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
            raise ValueError(f"{name} on {source[:60]!r}: {exc}") from exc
    first = results["emit", b""]
    if (len(first) != 98 or first[68:76] != (98).to_bytes(4, "little") * 2 or
            first[84:] != bytes.fromhex("b8 2a 00 00 00 89 c3 b8 01 00 00 00 cd 80") or
            not first == results["digits", b"42"] == results["literal", literal]):
        raise ValueError("expected three identical 98-byte programs")
    for step, source, value in loads:
        if results[step, source] != first[:85] + value.to_bytes(4, "little") + first[89:]:
            raise ValueError(f"{step} on {source!r} must load {value} at offset 85")
    for step, page, size in (("pair", "load.md", 6), ("math", "cc-expressions.md", 64)):
        length = 84 + size + 9
        header = first[:68] + length.to_bytes(4, "little") * 2 + first[76:84]
        expected = header + images[page][0xcc:0xcc + size] + first[-9:]
        if results[step, cases[page][0]] != expected:
            raise ValueError(f"{step}: instruction stream or header differs from the worked example")
    for step, page in matches:
        if results[step, cases[page][0]] != images[page]:
            raise ValueError(f"{step}: different executable from boot/lesson.fth for {page}")
    for count, (source, _) in enumerate(gaps, start=2):
        check_exchange(results["functions", source], count)
    print(f"{len(jobs)} compiler steps passed, {len(trials)} runs, {len(matches)} whole-file matches")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--static", action="store_true")
    mode.add_argument("--hex0", action="store_true")
    args = parser.parse_args()
    blocks = list(fences(published_files()))
    jobs = programs(blocks)
    cases = list(examples(blocks))
    required_cases(cases)
    if args.static:
        print(f"{len(cases)} example declarations and {len(jobs)} compiler steps checked, execution NOT RUN (--static)")
        return
    if args.hex0:
        runner = [os.environ["I386_RUNNER"]] if os.environ.get("I386_RUNNER") else []
        appendix = [case for case in cases if case[1] == "seed"]
        for case in appendix:
            check_example(*case, runner)
        print(f"{len(appendix)} Linux seed examples passed")
        return
    cases = [case for case in cases if case[1] != "seed"]
    runner = [sys.executable, "boot/lesson.py"]
    print("Running exercises in QEMU from boot/sector.s", flush=True)
    images = {}
    variants = []
    with ThreadPoolExecutor(max_workers=min(3, os.cpu_count() or 1)) as pool:
        # Named lesson inputs run through check_steps, not the full driver.
        direct = [case for case in cases if case[1] != "functions"]
        work = [pool.submit(check_example, *case, runner) for case in direct]
        for (where, kind, _, _), future in zip(direct, work):
            try:
                image = future.result()
            except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
                sys.exit(f"{where}: {exc}")
            if image is not None:
                page = where.split(":")[0]
                if page == "cc-program.md":
                    variants.append(image)
                else:
                    images[page] = image
            print(f"PASS {where} ({kind})", flush=True)
        for groups, variant in enumerate(variants, start=1):
            check_pair(images["load.md"], variant, groups)
        if images["cc-prep.md"] != images["load.md"]:
            raise ValueError("the expanded macro changed the executable")
        check_steps(jobs, cases, images, runner, pool)
    print(f"{len(cases)} examples passed, return 42, 298 and 554 differ only at 0xce")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError) as exc:
        sys.exit(f"examples: {exc}")
