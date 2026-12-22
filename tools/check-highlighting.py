#!/usr/bin/env python3
"""Check the actual mdBook assets/order and every rendered Forth listing.

Executes mdBook's bundled syntax-highlighting section and our additional script
in a minimal DOM harness. Checks byte-for-byte text preservation, repeatability,
non-Forth isolation and source/render coverage. Also executes the real chapter
shortcut handler and rendered reader.js to check keyboard event routing and
native-default preservation. This is not browser/layout or native-scrolling QA.
"""
import argparse
from html.parser import HTMLParser
from edition import published_files
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]


class RenderedCode(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.scripts = []
        self.styles = []
        self.blocks = []
        self.pre = 0
        self.current = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "script" and attrs.get("src"):
            self.scripts.append(attrs["src"])
        if tag == "link" and attrs.get("rel") == "stylesheet":
            self.styles.append(attrs.get("href", ""))
        if tag == "pre":
            self.pre += 1
        if tag == "code" and self.pre:
            self.current = {"classes": attrs.get("class", ""), "text": ""}

    def handle_data(self, text):
        if self.current is not None:
            self.current["text"] += text

    def handle_endtag(self, tag):
        if tag == "code" and self.current is not None:
            self.blocks.append(self.current)
            self.current = None
        if tag == "pre":
            self.pre -= 1


def check(render):
    node = shutil.which("node")
    if not node:
        raise ValueError("Node.js is required to validate syntax highlighting")
    pages = list(published_files())
    listing_count = 0
    blocks = []
    highlighters = set()
    cores = set()
    for page in [p.with_suffix(".html").name for p in pages] + ["index.html", "print.html"]:
        path = render / page
        parser = RenderedCode()
        parser.feed(path.read_text())
        def asset(pattern, items):
            matches = [p for p in items if re.fullmatch(pattern, p)]
            if len(matches) != 1:
                raise ValueError(f"{page}: expected one {pattern}, found {matches}")
            target = matches[0]
            if urlsplit(target).scheme or target.startswith("/") or ".." in Path(target).parts:
                raise ValueError(f"{page}: nonlocal syntax asset {target}")
            if not (render / target).is_file():
                raise ValueError(f"{page}: missing asset {target}")
            return target
        hljs = asset(r"highlight-[a-f0-9]+\.js", parser.scripts)
        core = asset(r"book-[a-f0-9]+\.js", parser.scripts)
        custom = asset(r"theme/forth-highlight-[a-f0-9]+\.js", parser.scripts)
        reader = asset(r"theme/reader-[a-f0-9]+\.js", parser.scripts)
        stylesheet = asset(r"theme/forth-highlight-[a-f0-9]+\.css", parser.styles)
        if not [parser.scripts.index(x) for x in (hljs, core, custom, reader)] == sorted(parser.scripts.index(x) for x in (hljs, core, custom, reader)):
            raise ValueError(f"{page}: highlighting scripts are out of order")
        for actual, original in ((custom, "forth-highlight.js"), (stylesheet, "forth-highlight.css"),
                                 (reader, "reader.js")):
            if (render / actual).read_bytes() != (ROOT / "theme" / original).read_bytes():
                raise ValueError(f"{page}: stale syntax asset {actual}")
        highlighters.add(hljs)
        cores.add(core)
        if page not in ("index.html", "print.html"):
            source = (ROOT / "book" / Path(page).with_suffix(".md")).read_text()
            expected = re.findall(r"^```(forth|hex0|c)\b[^\n]*\n(.*?)^```\s*$", source, re.M | re.S)
            actual = [(cls[9:], block["text"]) for block in parser.blocks
                      for cls in block["classes"].split()
                      if cls in {"language-forth", "language-hex0", "language-c"}]
            if actual != expected:
                raise ValueError(f"{page}: Forth, hex0 or C text/order differs from the source")
            listing_count += len(expected)
        blocks.extend(parser.blocks)
    if len(highlighters) != 1 or len(cores) != 1:
        raise ValueError("render mixes different versions of mdBook assets")
    keyboard = subprocess.run([node, str(ROOT / "tools/tests/reader_keyboard_runner.js")],
        input=json.dumps({"script": str(render / reader),
                          "book": str(render / next(iter(cores)))}),
        capture_output=True, text=True, check=True)
    keyboard_result = json.loads(keyboard.stdout)
    if not keyboard_result["actualMdBook"]:
        raise ValueError("keyboard regression did not execute mdBook chapter navigation")
    # Include deliberate tabs/CRLF, inline Forth and injection-shaped text next
    # to the actual pages, with the bundled highlighter active first.
    probes = [
        {"classes": "language-forth", "text": ': <script>\t[lit] 42\r\n ;\n'},
        {"classes": "language-forth", "text": ': inline ;', "pre": False},
        {"classes": "language-c", "text": 'int main(void) { return 0; }\n'},
        {"classes": "language-sh", "text": 'printf "%s\\n" hello\n'},
    ]
    blocks.extend(probes)
    result = subprocess.run([node, str(ROOT / "tools/tests/forth_highlight_runner.js")],
        input=json.dumps({"script": str(ROOT / "theme/forth-highlight.js"),
                          "bundled": str(render / next(iter(highlighters))),
                          "book": str(render / next(iter(cores))),
                          "blocks": blocks, "summary": True}),
        capture_output=True, text=True, check=True)
    results = json.loads(result.stdout)
    forth = others = spans = 0
    for block, checked in zip(blocks, results["blocks"], strict=True):
        if not checked["textPreserved"] or not checked["idempotent"]:
            raise ValueError("DOM highlighter changed text or produced non-idempotent markup")
        if "language-forth" in block["classes"].split() and block.get("pre", True):
            forth += 1
            spans += checked["spans"]
        else:
            others += 1
            if not checked["unchanged"]:
                raise ValueError("Forth highlighter changed another language or inline code")
    if spans == 0:
        raise ValueError("No syntax spans were produced")
    print(f"highlighting: {listing_count} published Forth, hex0 and C fences match HTML; "
          f"{forth} DOM listings checked including print/index and probes; "
          f"{others} other/inline blocks unchanged; {spans} syntax spans")
    print(f"highlighting: mdBook bundled hljs {results['bundledVersion']}, "
          "local assets/load order, exact copied text and repeat highlighting PASS")
    print(f"reader keyboard: {keyboard_result['cases']} event-routing/default-action cases "
          "PASS against actual mdBook chapter navigation and rendered reader.js")
    print("highlighting: browser pixels, mobile layout, printed pages and screen-reader use NOT CHECKED")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--html", type=Path, default=ROOT / "docs")
    args = parser.parse_args()
    try:
        check(args.html.resolve())
    except (ValueError, OSError, subprocess.CalledProcessError) as error:
        print(f"highlighting: {error}", file=sys.stderr)
        sys.exit(1)
