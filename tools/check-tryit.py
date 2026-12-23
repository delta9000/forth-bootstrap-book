#!/usr/bin/env python3
"""Run tagged Forth and C programs by filename, without evaluating shell listings."""
import argparse
from collections import Counter
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

from edition import LIBRARY, SOURCE, fences, published_files


def examples(blocks):
    for where, info, body in blocks:
        lang, tag, *args = info
        if not tag.startswith("example="):
            continue
        kind = tag[8:]
        if {"seed": "forth", "library": "forth", "compiler": "c"}.get(kind) != lang:
            raise ValueError(f"{where}: unknown example or language {info}")
        metadata = " ".join(args)
        if not (re.fullmatch(r"status=\d+( (output=\S+|hex=(?:[0-9a-fA-F]{2})+))?", metadata)
                or kind == "compiler" and re.fullmatch(r"error=[1-9]\d* line=[1-9]\d*", metadata)):
            raise ValueError(f"{where}: invalid example expectations {metadata}")
        expect = dict(item.split("=", 1) for item in args)
        if not body.strip() or int(expect.get("status", expect.get("error"))) > 255:
            raise ValueError(f"{where}: empty example or invalid status")
        yield where, kind, body, expect


def run(argv, *, status=0, out=b"", err=b""):
    result = subprocess.run(argv, cwd=SOURCE, stdin=subprocess.DEVNULL,
                            capture_output=True, timeout=180)
    got = result.returncode, result.stdout, result.stderr
    if got != (status, out, err):
        raise ValueError(f"expected status/stdout/stderr {(status, out, err)!r}, got {got!r}")


def check_example(where, kind, body, expect, runner):
    image = None
    with tempfile.TemporaryDirectory() as folder:
        job = Path(folder) / ("job.c" if kind == "compiler" else "job.fth")
        job.write_bytes(body.encode())
        command = [*runner, "./seed-forth"]
        if kind != "seed":
            command.append(LIBRARY)
        if kind == "compiler":
            program = Path(folder) / "answer"
            command.extend(["tests/cc/job.fth", program, job])
            if "error" in expect:
                code = int(expect["error"])
                run(command, status=code, err=f"cc: line {expect['line']}: error {code}\n".encode())
                if program.exists():
                    raise ValueError("refused input left an output file")
                return
            run(command)
            image = program.read_bytes()
            check_trace(where.split(":")[0], image)
            command = [*runner, program]
        else:
            command.append(job)
        out = (bytes.fromhex(expect["hex"]) if "hex" in expect
               else expect.get("output", "").replace(r"\n", "\n").encode())
        run(command, status=int(expect["status"]), out=out)
    return image


def check_trace(page, image):
    # Check the instruction windows used in the worked file-offset traces.
    if page in {"load.md", "cc-input.md"}:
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
    elif page == "cc-types.md":
        windows = {0xeb: "0f 84 1f 00 00 00"}
    else:
        return
    for offset, hex_bytes in windows.items():
        expected = bytes.fromhex(hex_bytes)
        if image[offset:offset + len(expected)] != expected:
            raise ValueError(f"expected {hex_bytes} at file offset {offset:#x}")


def check_pair(original, variant):
    # 298 = 42 + 256. The high byte of the low word is invisible to the shell.
    expected = bytearray(original)
    expected[0xce] = 1
    if variant != expected:
        raise ValueError("return 298 must change only the byte at 0xce from 00 to 01")


def required_cases(cases):
    # The trace and refusal chapters must still exercise their real paths
    # if a fence loses its tag or changes mode.
    required = Counter(
        (page + ".md", kind, "status")
        for kind, pages in (
            ("seed", ["start", "seed", "seed", "reader"] + ["compiler-loop"] * 5),
            ("library", ["library", "library", "library", "control", "arena", "arena"]),
            ("compiler", ["load", "cc-input", "cc-types", "cc-expressions", "cc-program", "tinycc"]),
        ) for page in pages
    )
    required["cc-expressions.md", "compiler", "error"] = 1
    seen = Counter((where.split(":")[0], kind, "error" if "error" in expect else "status")
                   for where, kind, _, expect in cases)
    if required - seen:
        raise ValueError(f"missing worked examples: {sorted(required - seen)}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--static", action="store_true")
    args = parser.parse_args()
    runner = [os.environ["I386_RUNNER"]] if os.environ.get("I386_RUNNER") else []
    cases = list(examples(fences(published_files())))
    required_cases(cases)
    if args.static:
        print(f"{len(cases)} example declarations checked, execution NOT RUN (--static)")
        return
    print("Running examples with", runner[0] if runner else "native i386 execution", flush=True)
    images = {}
    for where, kind, body, expect in cases:
        try:
            image = check_example(where, kind, body, expect, runner)
            if image is not None:
                images[where.split(":")[0]] = image
        except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
            sys.exit(f"{where}: {exc}")
        print(f"PASS {where} ({kind})", flush=True)
    check_pair(images["load.md"], images["cc-program.md"])
    print(f"{len(cases)} examples passed, return 42 and return 298 differ only at 0xce")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError) as exc:
        sys.exit(f"examples: {exc}")
