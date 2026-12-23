"""Read the published chapters in order. Only tagged listings supply source or tests."""
import argparse
from collections import defaultdict
import difflib
import os
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
BOOK = ROOT / "book"
SOURCE = Path(os.environ.get("FORTH_BOOTSTRAP", ROOT / "forth-bootstrap")).resolve()
SEED = "seed/000-seed.hex0"
LIBRARY = "forth/010-lib.fth"
LAYERS = "forth/layers.fth"
BOOT = ("boot/resume.fth", "boot/answer.fth")
JOBS = ("tests/cc/job.fth", "tinycc/tool-compile.fth",
        "tinycc/jobs/build-kaem.fth", "tinycc/jobs/tcc-first.fth", "tinycc/tcc-compile.fth")


def published_files(book=BOOK):
    pages = re.findall(r"\]\(([^)]+)\)", (book / "SUMMARY.md").read_text())
    if not pages or len(set(pages)) != len(pages):
        raise ValueError("SUMMARY.md must list each published chapter once")
    for name in pages:
        if not re.fullmatch(r"[\w-]+\.md", name) or not (book / name).is_file():
            raise ValueError(f"missing or invalid chapter {name}")
        yield book / name


def fences(pages):
    for page in pages:
        # Keep the line endings. Even a CRLF substitution in a listing is drift.
        lines = iter(enumerate(page.read_bytes().decode().splitlines(keepends=True), 1))
        for number, line in lines:
            if not line.startswith("```"):
                continue
            where = f"{page.name}:{number}"
            info = line[3:].split()
            body = []
            for _, row in lines:
                if row.rstrip() == "```":
                    break
                body.append(row)
            else:
                raise ValueError(f"{where}: unclosed fence")
            if len(info) > 1:
                yield where, info, "".join(body)


def tangle(blocks):
    files = defaultdict(list)
    chunks = {}
    excerpts = []
    for where, info, body in blocks:
        language, tag, *rest = info
        key, _, name = tag.partition("=")
        if key == "example":
            continue
        if key == "excerpt" and language == "forth" and name.endswith(".fth"):
            span = re.fullmatch(r"lines=([1-9]\d*)-([1-9]\d*)", " ".join(rest))
            if not span:
                raise ValueError(f"{where}: excerpt needs a line range")
            first, last = map(int, span.groups())
            excerpts.append((where, name, first, last, body))
            continue
        if rest or not name or key not in ("chunk", "file"):
            raise ValueError(f"{where}: unexpected fence metadata {info}")
        if key == "chunk":
            if language != "hex0" or name in chunks:
                raise ValueError(f"{where}: invalid or repeated seed chunk {name}")
            chunks[name] = body
        else:
            if name != SEED and not re.fullmatch(r"(?:[\w-]+/)+[\w-]+\.fth", name):
                raise ValueError(f"{where}: invalid source path {name}")
            if language != ("hex0" if name == SEED else "forth"):
                raise ValueError(f"{where}: wrong language for {name}")
            files[name].append(body)
    result = {path: "".join(parts) for path, parts in files.items()}
    if SEED not in result:
        raise ValueError(f"missing file={SEED}")
    def expand(match):
        name = match[1]
        if name not in chunks:
            raise ValueError(f"missing or repeated chunk reference {name}")
        return chunks.pop(name)
    result[SEED] = re.sub(r"^<<([\w.-]+)>>\n", expand, result[SEED], flags=re.M)
    if chunks:
        raise ValueError(f"unused seed chunks: {sorted(chunks)}")
    # Teaching excerpts repeat whole lines. They cannot supply missing source.
    for where, name, first, last, body in excerpts:
        lines = result.get(name, "").splitlines(keepends=True)
        if not body.strip() or last > len(lines) or body != "".join(lines[first - 1:last]):
            raise ValueError(f"{where}: excerpt must match {name} lines {first}-{last}")
    return {name: text.encode() for name, text in result.items()}


def inventory(source):
    # The disk writer reads these same include lines. A new numbered file
    # cannot silently escape coverage by being left out of the load list.
    layers = []
    for line in (source / LAYERS).read_text().splitlines():
        if line.strip() and not line.startswith("\\"):
            if not line.startswith("include "):
                raise ValueError(f"{LAYERS}: expected an include, got {line!r}")
            layers.append(line[8:])
    numbered = sorted(p.relative_to(source).as_posix()
                      for folder in ("seed", "forth", "cc")
                      for p in (source / folder).glob("[0-9]*")
                      if p.suffix in (".fth", ".hex0"))
    if sorted([SEED, LIBRARY, *layers]) != numbered or layers != sorted(
            layers, key=lambda path: Path(path).name):
        raise ValueError(f"{LAYERS} must include all numbered layers once in numeric order")
    return [SEED, LIBRARY, *layers, LAYERS, *JOBS, *BOOT]


def verify(files, source, status=False):
    required = inventory(source)
    if files.keys() != set(required):
        raise ValueError(f"missing listings {sorted(set(required) - files.keys())}, "
                         f"unexpected listings {sorted(files.keys() - set(required))}")
    wrong = []
    for name in required:
        actual = files[name]
        expected = (source / name).read_bytes()
        if actual != expected:
            wrong.append(name)
            diff = difflib.unified_diff(expected.decode().splitlines(keepends=True),
                                        actual.decode().splitlines(keepends=True),
                                        name, "book/" + name)
            sys.stderr.writelines(list(diff)[:32])
        elif status:
            print(f"{name:36} {len(actual):6} bytes")
    if wrong:
        raise ValueError(f"source mismatch: {', '.join(wrong)}")
    print(f"tangle: {len(files)} files byte-identical, including the compiler load list")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    actions.add_parser("extract").add_argument("out", type=Path)
    actions.add_parser("verify").add_argument("--strict", action="store_true",
                                             help="compatibility flag, verification is always strict")
    actions.add_parser("status")
    args = parser.parse_args()
    files = tangle(fences(published_files()))
    if args.action == "extract":
        for name, body in files.items():
            dest = args.out / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(body)
    else:
        verify(files, SOURCE, args.action == "status")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError) as exc:
        sys.exit(f"tangle: {exc}")
