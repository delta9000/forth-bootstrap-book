# Forth bootstrap

[Start reading](book/start.md) · [Map of the bootstrap](book/start.md#the-whole-bootstrap-on-one-page) ·
[Forth word reference](book/words.md) ·
[Build the C compiler](book/cc-first.md) ·
[Follow 42 through the compiler](book/load.md#follow-42-from-text-to-exit-status) ·
[Compare the two builds](book/tinycc.md#compare-the-right-files) · [Contents](book/SUMMARY.md)

How can you build a C compiler when you have none? Start with the
eleven Forth words that fit in a boot sector. One of them, `+`, can
already add 21 to itself. We'll [find that same addition](book/boot.md#one-word-on-both-sides-of-the-kernel)
inside the assembler that builds a kernel and the compiler that
builds TinyCC. Then we'll use TinyCC to compile `twice(21)` in C.

If you can read a short C function, you can follow the main text with
the full listings closed. Try each prediction before opening its answer.
The short Forth excerpts show the decisions behind the examples. The
full listings let you reconstruct the files that made them.

For a short visit, [predict what two calls to the same file will print](book/boot.md),
[find the byte the shell misses](book/cc-program.md#one-byte-the-shell-cannot-see)
or [follow the call to `main` inside TinyCC](book/tinycc.md).
Each question has a check you can do on paper.

In the HTML book, choose **Step through** to predict the next move
on the [first stack](book/start.md#read-the-stack) and the [return stack](book/seed.md#a-return-address-has-a-high-half-too),
work out [where `execute` returns](book/library.md#where-should-execute-return),
[add up prices](book/control.md#add-up-the-prices), track
[which bytes the compiler reads and writes](book/cc-statements.md#who-consumes-the-semicolon)
and [trace an argument swap](book/cc-functions.md#which-slots-trade-places).
The complete tables also work on paper and with JavaScript disabled.

This edition follows the exact [forth-bootstrap](forth-bootstrap)
commit recorded by the submodule. The
[previous edition](https://github.com/delta9000/forth-bootstrap-book/tree/cf362a1fb49f7d119d10e33abe91a1469d00ff18)
keeps its own x86-64 sources, labs and route through GCC to Linux.

## Get the files for the first example

Start in this repository on Linux x86-64 with Bash, Git and coreutils.
The host assembler runs on x86-64. Its output runs on 32-bit x86
(i386), either directly or through `qemu-i386`. These are the only
nested checkouts the book tests need.

```sh
git submodule update --init forth-bootstrap
git -C forth-bootstrap submodule update --init vendor/stage0-posix
git -C forth-bootstrap/vendor/stage0-posix submodule update --init bootstrap-seeds
```

Open [Two ways to get 42](book/start.md#try-the-first-file) to run
the first program with the 854-byte Linux seed. The [direct boot](book/boot.md#what-starts-the-machine)
uses the same library and compiler without loading that seed.
The last chapter shows how to boot from Forth or from builder-hex0.
Both use the Forth compiler to build TinyCC. We compare the results
with live-bootstrap's published digests.

## Build the C compiler one step at a time

Start with [14 bytes of instructions](book/cc-first.md#work-backward-from-exit)
and an ELF header. Change the number, add a lexer and build up to
expressions, variables, loops and calls. The ten runnable Forth jobs
reuse parts of the pinned compiler. At `main`, compare your first
complete function with the bootstrap's output, byte for byte.

To resume in a new Bash shell, start in `forth-bootstrap/` with the
seed built, GNU diffutils and Python 3.11+ installed. You can go straight to
[the expression parser](book/cc-expressions.md).

```sh
source ../tools/lesson.sh
# For QEMU, run this line too
# runner=(qemu-i386)
printf '%s\n' 'int main(void) { return 50 - 2 * 4; }' | build math
```

Expect `157` and `exit 42`. `build math` extracts that step to the
directory created by `lesson.sh`. `build` without a name uses your own Forth file.
The [first chapter on C](book/cc-first.md#set-up-the-file) shows
the whole helper and [where to resume each step](book/cc-first.md#pick-up-where-you-left-off).
To inspect the job alone from the book root, run `python3 tools/steps.py math`.

## Check the edition

Use Python 3.11+, Node.js 22+, GNU binutils and the tools above.
Run from the book root.

```sh
./check.sh --static
./check.sh
```

By default the checkout must match the indexed submodule commit, with
no changes to tracked files. The static check runs regression tests,
reconstructs source, checks local links and validates example
declarations. The full check also assembles the seed, verifies its
SHA-256 pin, checks instruction comments against machine code in the
seed, library and compiler, and runs every marked example. If the kernel
lacks IA32 support, use `I386_RUNNER=qemu-i386 ./check.sh` with QEMU
user mode. This can take several minutes. Neither check builds TinyCC,
replays live-bootstrap or boots a kernel.

- `tools/tangle.sh status` lists the checked files. `tools/tangle.sh
  extract DIR` reconstructs them from the chapters in `book/SUMMARY.md`
  order. Use a fresh destination. The seed uses named chunks so it can be
  taught out of file order. The [boot sector](book/boot.md#what-can-one-sector-do)
  has separate columns for linked bytes and assembly source. Extraction
  writes both `boot/sector.bin` and `boot/sector.s`. The static check
  validates the addresses, signature and digest. The full check also
  reassembles the listing and compares every row. To regenerate it, run
  `python3 tools/sector.py forth-bootstrap`. Other source files concatenate
  their `file=` listings. Even comments and line endings must match.
  A short `excerpt=` block must repeat the exact lines named in its
  caption. For example, `lines=355-368` includes both endpoints,
  counting from one. Excerpts contribute no bytes to the file.
- `forth/layers.fth` supplies the compiler inventory. The check also
  accounts for every numbered source in `seed/`, `forth/` and `cc/`,
  the load list itself, the three compiler jobs and their two drivers.
  The book also reconstructs the boot sector, its primitives,
  the reader, the code that resumes Forth and the two-call demo.
  A regression test compares the register example
  with the assembler and library definitions in the pinned checkout.
- Each `step=` block adds definitions to the previous job. The
  selected `run=` block supplies its final line. These blocks are
  separate from the 29 reconstructed files. The static check enforces
  step order. The full check runs all ten jobs, checks refusals,
  examines the early instruction bytes and compares six complete
  executables with the output of `tests/cc/job.fth`.
- A fence marked `example=seed` or `example=library` runs as a named
  file. For `example=compiler` the checker compiles C, then runs the
  result. The two `example=functions` cases use the teaching job.
  The checker verifies the slot exchanges, calls and stack cleanup.
  It compares status and both output streams. Use `hex=` for
  raw bytes such as the call in `twice`. Refusals must
  report the specified code and line and leave no output file.
  Selected ELF offsets are checked against the worked traces. The
  check compares all 226 bytes in each of the three files from
  [the exit status puzzle](book/cc-program.md#one-byte-the-shell-cannot-see).
  Shell instructions and unmarked fragments are for the reader.
- To test an edit before moving the pin, run
  `FORTH_BOOTSTRAP=/path/to/forth-bootstrap ./check.sh`. Update the
  quoted files, dependent traces and examples together. Commit the
  source first, update the book's submodule to that commit, then run the
  checks without the override. Publish the source commit before the book
  so a fresh checkout can retrieve it.

## Render and package

Use mdBook 0.5.4, as in the Pages workflow.

```sh
mdbook build
python3 tools/check-links.py --html docs
python3 tools/check-highlighting.py --html docs
python3 tools/package-book.py
```

Extract `dist/forth-bootstrap-book.zip` and open
`forth-bootstrap-book/index.html` offline. The manifest records the
book revision, source pin and file hashes. The [theme notes](theme/README.md)
explain highlighting, copying and keyboard access.

Text is [CC BY 4.0](LICENSE-CC-BY-4.0). Code and quoted sources are
[MIT](LICENSE).
