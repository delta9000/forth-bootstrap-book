/* Lexical highlighting for the seed's token reader and the library's
 * interpret loop. See seed/SPEC.md §7.3 and forth/010-lib.fth.
 * No source execution, HTML interpolation, network, or external dependency.
 */
(() => {
    "use strict";
    const SPACE = /[\x01-\x20]/;
    const DECIMAL = /^[0-9]+$/;
    const NUMBER = /^(?:-?[0-9]+|\$[0-9a-fA-F]+)$/;
    const SEED = new Set(["dup", "drop", "swap", ">r", "r>", "@", "!", "c@", "c!",
        "+", "nand", "0=", "*", "/", "key", "token", "find", "syscall6", "state"]);
    const CONTROL = new Set(["if,", "else,", "then,", "begin,", "while,",
        "repeat,", "until,", "again,", "exit,", "branch", "0branch"]);
    const DEFINERS = new Set(["constant", "create", "variable", "defer", "code:"]);
    const META = new Set(["[lit]", "[char]", "immediate", "is", "'"]);
    const CORE = new Set(["r@", "emit", "bye", "die", "here", ",", "execute",
        "latest", "over", "-", "1+", "1-", "and", "or", "=", "<>", "0<", "<",
        ">", "<=", ">=", "nip", "rot", "2dup", "2drop", "+!", "-!", "c,", ",4",
        "allot", "char", "s,", "kw,", "include", "bytes,"]);
    const READERS = new Map([["char", "string"], ["s,", "string"], ["kw,", "string"],
        ["token", "string"], ["include", "string"], ["'", "reference"],
        ["is", "reference"], ["cc-binop,", "reference"]]);

    // Each listing starts in interpret mode. Keep track of explicit names
    // within this listing so that e.g. ": 21 9 ; 21" ends with a word.
    function tokenize(source, seed = false) {
        const tokens = [];
        const names = new Set();
        const number = seed ? DECIMAL : NUMBER;
        let inDefinition = false;
        let hexBytes = false;
        let operand = "";
        let remaining = 0;

        function classify(word) {
            if (hexBytes) {
                if (word === "}") {
                    hexBytes = false;
                    return "meta";
                }
                return /^(?:[0-9a-fA-F]{2})+$/.test(word) ? "number" : "";
            }
            if (remaining) {
                remaining--;
                if (operand === "definition") names.add(word);
                if (operand === "number" && !DECIMAL.test(word)) return "";
                return operand;
            }
            if (word === ":" || word === ";") {
                if (word === ":" && !inDefinition) {
                    operand = "definition";
                    remaining = 1;
                }
                inDefinition = word === ":";
                return "meta";
            }
            if (!seed && (word === "c{" || word === "x{")) {
                hexBytes = true;
                return "meta";
            }
            // Immediate readers consume operands even inside definitions.
            if (!seed && (word === "[lit]" || word === "[char]")) {
                operand = word === "[lit]" ? "number" : "string";
                remaining = 1;
            } else if (!inDefinition) {
                if (!seed && DEFINERS.has(word)) {
                    operand = "definition";
                    remaining = 1;
                } else if (word === "token" || (!seed && READERS.has(word))) {
                    operand = READERS.get(word);
                    remaining = word === "cc-binop," ? 2 : 1;
                }
            }
            if (number.test(word)) return names.has(word) ? "reference" : "number";
            if (SEED.has(word)) return "builtin";
            if (seed) return "";
            if (CONTROL.has(word)) return "control";
            if (META.has(word) || DEFINERS.has(word)) return "meta";
            return CORE.has(word) ? "builtin" : "";
        }

        let i = 0;
        while (i < source.length) {
            const start = i;
            let kind = "";
            if (source[i] === "\0") {
                // Binary input is outside the book's text grammar.
                tokens.push({kind, text: source.slice(i)});
                break;
            }
            if (SPACE.test(source[i])) {
                while (i < source.length && SPACE.test(source[i])) i++;
            } else {
                while (i < source.length && !SPACE.test(source[i]) && source[i] !== "\0") i++;
                const word = source.slice(start, i);
                if (word === "\\") {
                    // The delimiter may already be the line feed.
                    const end = source.indexOf("\n", i);
                    i = end < 0 ? source.length : end;
                    kind = "comment";
                } else if (word === "(" && !seed && (!remaining || operand === "number")) {
                    // read-token skips these comments. Raw token operands
                    // (names, [char], tick, etc.) consume "(" as data.
                    const end = source.indexOf(")", i);
                    i = end < 0 ? source.length : end + 1;
                    kind = "comment";
                } else {
                    kind = classify(word);
                }
            }
            tokens.push({kind, text: source.slice(start, i)});
        }
        return tokens;
    }

    function highlight(code) {
        const source = code.textContent;
        const seed = code.classList.contains("example=seed");
        const fragment = code.ownerDocument.createDocumentFragment();
        for (const token of tokenize(source, seed)) {
            if (token.kind) {
                const span = code.ownerDocument.createElement("span");
                span.className = `forth-${token.kind}`;
                span.textContent = token.text;
                fragment.appendChild(span);
            } else {
                fragment.appendChild(code.ownerDocument.createTextNode(token.text));
            }
        }
        // Repeated calls rebuild from text, never from existing highlight HTML.
        code.replaceChildren(fragment);
        code.classList.add("hljs", "forth-highlighted");
    }

    // All fenced listings share keyboard scrolling. Only Forth needs our syntax spans.
    function highlightAll(root) {
        const codes = root.querySelectorAll("pre > code");
        const languages = {"language-forth": "Forth", "language-sh": "Shell",
                           "language-c": "C", "language-hex0": "hex0", "language-text": "Text"};
        const labels = new Map();
        codes.forEach((code, index) => {
            if (code.classList.contains("language-forth")) highlight(code);
            const classes = Array.from(code.classList);
            const source = classes.find(name => name.startsWith("file="));
            const language = classes.find(name => name.startsWith("language-"));
            const name = source ? source.slice(5) : languages[language] || "Code";
            labels.set(code, `${name} listing ${index + 1}, scroll horizontally`);
        });
        // Number listings in document order, even when hidden or too short
        // to scroll. A resize must not change which listing a label names.
        const updateCode = code => {
            if (code.scrollWidth > code.clientWidth) {
                code.setAttribute("tabindex", "0");
                code.setAttribute("role", "region");
                code.setAttribute("aria-label", labels.get(code));
            } else {
                code.removeAttribute("tabindex");
                code.removeAttribute("role");
                code.removeAttribute("aria-label");
            }
        };
        const updateScroll = () => codes.forEach(updateCode);
        updateScroll();
        if (typeof window !== "undefined") {
            window.addEventListener("resize", updateScroll);
            // Closed details have no layout box. Observe the code's own size
            // so revealing it or resizing the sidebar updates keyboard access.
            if (window.ResizeObserver) {
                const observer = new window.ResizeObserver(entries => {
                    entries.forEach(entry => updateCode(entry.target));
                });
                codes.forEach(code => observer.observe(code));
            }
        }
        if (root.fonts) root.fonts.ready.then(updateScroll);
    }
    if (typeof module === "object" && module.exports) {
        module.exports = {tokenize, highlight, highlightAll};
    }
    if (typeof document !== "undefined") highlightAll(document);
})();
