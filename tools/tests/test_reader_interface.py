"""Execute focused reader-script contracts; no browser or visual QA is implied."""

import json
from pathlib import Path
import shutil
import subprocess
import unittest


ROOT = Path(__file__).resolve().parents[2]
NODE = shutil.which("node")


@unittest.skipUnless(NODE, "Node.js is needed to execute reader.js")
class ReaderInterfaceTests(unittest.TestCase):
    def test_compiler_stage_captions_stay_outside_the_listing(self):
        result = subprocess.run(
            [NODE, "-e", """
const fs = require("node:fs");
const vm = require("node:vm");
const codes = ["forth run=emit", "forth step=digits", "forth step=digits",
    "forth run=digits", "forth example=seed", "sh run=digits", "forth file=lib.fth"]
    .map(info => ({
        classList: ("language-" + info + " hljs").split(" "),
        textContent: "42",
        parentElement: {before(label) { this.caption = label; }},
        setAttribute(name, value) { this[name] = value; }
    }));
const main = {
    addEventListener() {},
    querySelectorAll(selector) { return selector === "pre > code" ? codes : []; }
};
const document = {
    getElementById() {}, querySelector() { return main; }, createElement() { return {}; }
};
vm.runInNewContext(fs.readFileSync(process.argv[1], "utf8"), {
    document, window: {addEventListener() {}}, location: {hash: ""}
});
process.stdout.write(JSON.stringify(codes));
""", str(ROOT / "theme/reader.js")], text=True, capture_output=True, check=True,
        )
        codes = json.loads(result.stdout)
        labels = [code["parentElement"].get("caption", {}) for code in codes]
        self.assertEqual([label.get("textContent") for label in labels], [
            "Run emit · First run line",
            "Add to digits · Keep these definitions",
            "Add to digits · Keep these definitions",
            "Run digits · Replace the previous run line",
            None, None, "Source · lib.fth",
        ])
        self.assertEqual(len({label["id"] for label in labels[:4]}), 4)
        for code, label in zip(codes, labels):
            self.assertEqual(code["textContent"], "42")
            self.assertEqual(code.get("aria-describedby"), label.get("id"))

    def test_listing_arrows_keep_native_defaults_and_stay_local(self):
        result = subprocess.run(
            [NODE, str(ROOT / "tools/tests/reader_keyboard_runner.js")],
            input=json.dumps({"script": str(ROOT / "theme/reader.js")}),
            text=True, capture_output=True, check=True,
        )
        checked = json.loads(result.stdout)
        self.assertGreater(checked["cases"], 100)
        self.assertFalse(checked["actualMdBook"])

    def search_description(self, description, *, field=True, header=True):
        """Supply only the search DOM; the manuscript enhancement exits early."""
        fixture = {
            "description": description,
            "field": field,
            "header": header,
            "script": str(ROOT / "theme/reader.js"),
        }
        result = subprocess.run(
            [NODE, "-e", """
const fs = require("node:fs");
const vm = require("node:vm");
const fixture = JSON.parse(fs.readFileSync(0, "utf8"));
const field = {
    attrs: {"aria-describedby": fixture.description},
    writes: 0,
    getAttribute(name) { return this.attrs[name] ?? null; },
    setAttribute(name, value) { this.attrs[name] = value; this.writes++; }
};
const header = {id: "mdbook-searchresults-header"};
const document = {
    getElementById(id) {
        if (id === "mdbook-searchbar") return fixture.field ? field : null;
        if (id === header.id) return fixture.header ? header : null;
        return null;
    },
    querySelector() { return null; }
};
vm.runInNewContext(fs.readFileSync(fixture.script, "utf8"), {document});
process.stdout.write(JSON.stringify({
    description: field.attrs["aria-describedby"], writes: field.writes
}));
"""], input=json.dumps(fixture), text=True, capture_output=True, check=True,
        )
        return json.loads(result.stdout)

    def test_pinned_template_description_resolves_to_the_results_header(self):
        self.assertEqual(self.search_description("searchresults-header"), {
            "description": "mdbook-searchresults-header", "writes": 1,
        })

    def test_newer_or_custom_template_descriptions_are_preserved(self):
        for description in ("mdbook-searchresults-header", "custom-help", None):
            with self.subTest(description=description):
                self.assertEqual(self.search_description(description), {
                    "description": description, "writes": 0,
                })

    def test_missing_search_controls_do_not_create_a_dangling_reference(self):
        for field, header in ((False, True), (True, False), (False, False)):
            with self.subTest(field=field, header=header):
                self.assertEqual(self.search_description(
                    "searchresults-header", field=field, header=header), {
                    "description": "searchresults-header", "writes": 0,
                })


if __name__ == "__main__":
    unittest.main()
