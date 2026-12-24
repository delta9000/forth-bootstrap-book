# Seed-Forth highlighting

mdBook 0.5.4 bundles highlight.js 10.1.1 without Forth support.
`forth-highlight.js` runs after mdBook's highlighter and applies
syntax colors only to `pre > code.language-forth`. It builds spans with DOM text nodes so that
copied source keeps its original text, including characters such as
`<` and `&`.

## Which reader is active?

mdBook carries a fence's attributes into the code element's classes.
The class `example=seed` selects the seed's vocabulary and unsigned
ASCII decimal numbers. Other Forth listings use the library vocabulary,
including decimal numbers with an optional minus sign and hexadecimal
numbers prefixed by `$`. The scanner recognizes a numeric name defined
earlier in the same listing. In `: 21 9 ; 21`, the final `21` calls a word.

The rules come from `seed/SPEC.md` §7.3, `forth/010-lib.fth` and the
compiler's source readers.

- Bytes 0x01 through 0x20 separate tokens. Names are case-sensitive.
  A standalone `\` starts a comment ending at LF or end of input.
- The library's `read-token` also skips a standalone `(` through the first
  `)` byte. The seed's `token` leaves the parenthesis intact. This matters
  even in library code. For example, `char (` takes the character `(`.
- In interpretation mode, `:`, `constant`, `create`, `variable`, `defer` and
  `code:` introduce names. Tick and `is` read one reference each.
  `cc-binop,` reads two. The scanner marks the single token read by
  `char`, `s,`, `kw,`, `token` or `include` as data.
- Inside a definition, these ordinary readers compile calls. The
  immediate words `[char]` and `[lit]` consume operands in either mode.
  `[char] ;` quotes the semicolon. `[lit]` requires unsigned decimal even
  where a bare `-1` or `$41` would work.
- In `c{ ... }` and `x{ ... }`, each data token consists of one or more
  pairs of hexadecimal digits. The library and C compiler send the
  resulting bytes to different places. Both readers accept comments.

Each listing starts in interpretation mode. An excerpt that starts in
the middle of a definition can therefore miscolor an operand. The
library listings use one vocabulary even in the preamble that the seed
reads before the handover to `interpret`. Highlighting cannot establish
whether a word is available yet, run user-defined readers, track arbitrary
writes to `STATE`, or diagnose invalid input. Binary input with NUL
bytes is outside the scanner's scope. Source reconstruction and execution
are separate checks.

## Presentation and checks

Bold definitions and control words and italic comments retain structure
in monochrome. Light/rust and coal/navy/ayu have separate palettes. Tests
check every foreground against its background at WCAG's 4.5 to 1 threshold
for small text. Print uses dark text on white.
On screen, links in prose and tables are underlined. Every fenced listing
scrolls horizontally within the column even without JavaScript. The
highlighter adds a keyboard tab stop to any overflowing listing and
removes it when the listing fits. Labels use the language or source path
and the listing's position on the page. Print softly wraps long lines.
In `reader.js`, unmodified Left/Right events from any fenced
code listing stop before mdBook's chapter shortcut, leaving the browser's native
scrolling, selection and editing action intact. This applies at scroll boundaries
and after resizing to fit, so an extra arrow press cannot leave the chapter.
Tab, modified keys, and chapter arrows outside listings keep their existing
behavior. None of this inserts characters into copied code.

The collapsed chapter outline follows the opening paragraph and any
examples or answer disclosures immediately attached to it. On pages
without an opening paragraph it precedes the first section.

Run `./check.sh`, `mdbook build`, and
`python3 tools/check-highlighting.py --html docs`. The latter checks actual
script order/assets, source-to-HTML Forth coverage and the bundled highlight.js
setup, then tests DOM preservation and repeat highlighting on the rendered
listings including the print edition. It also executes the rendered mdBook
chapter-navigation handler before the rendered reader script. This reproduces
the original conflict, then checks event propagation, native defaults,
scroll bounds, other languages, modifiers and arrows outside listings.
Layout, printed output and screen-reader behavior need separate review.
