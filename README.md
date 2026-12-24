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
full listings let you reconstruct 31 files, including the entire
Forth source of the C compiler. The pinned checkout supplies the
assembler, kernel and other inputs needed to run them.

For a short visit, [predict what two calls to the same file will print](book/boot.md),
[find the byte the status hides](book/cc-program.md#one-byte-the-status-hides)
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

Use x86-64 Linux with Git, Bash, Python 3.11+,
GNU binutils and QEMU system emulation (`qemu-system-x86_64` with
SeaBIOS). The guest is configured for 4 GiB. The exercises use
software emulation. If you need the book, [clone this edition](book/start.md#try-the-first-file).
From the book root, run the following commands.

```sh
git submodule update --init forth-bootstrap
cd forth-bootstrap
printf '%s\n' ': twice dup + ; 21 twice' | python3 boot/lesson.py sector -
```

Expect `stack 42`. [Try changing the input](book/start.md#try-the-first-file).
The BIOS loads the 512-byte sector. Forth reads your definitions.
Python observes the result through QEMU's debugger. Use trusted
source, as you would for any program you boot.

Every exercise starts a fresh machine. Within the [full TinyCC
boot](book/tinycc.md#reproduce-the-boot), the library stays in memory
through all fifteen Forth jobs. Each job loads the compiler afresh.
The last chapter shows how to fetch the extra inputs and check
the results against live-bootstrap.

## Build the C compiler one step at a time

Start with [14 bytes of instructions](book/cc-first.md#work-backward-from-exit)
and an ELF header. Change the number, add a lexer and build up to
expressions, variables, loops and calls. The ten runnable Forth jobs
reuse parts of the pinned compiler. At `main`, compare your first
complete function with the bootstrap's output, byte for byte.

To resume in a new Bash shell, start in `forth-bootstrap/` with GNU
diffutils and coreutils installed. You can go straight to
[the expression parser](book/cc-expressions.md).

```sh
source ../tools/lesson.sh
printf '%s\n' 'int main(void) { return 50 - 2 * 4; }' | build math
```

Expect `157` and `exit 42`. `build math` extracts that step to the
directory created by `lesson.sh`. `build` without a name uses your own Forth file.
The [first chapter on C](book/cc-first.md#set-up-the-file) shows
the whole helper and [where to resume each step](book/cc-first.md#pick-up-where-you-left-off).
To inspect the job alone from the book root, run `python3 tools/steps.py math`.

## Check the edition

Run from the book root with Python 3.11+, Node.js 22+, Git,
Bash, coreutils and diffutils (for `cmp`). The second command
also needs the exercise tools above.

```sh
./check.sh --static
./check.sh
```

Both check the indexed submodule commit and tracked files, run
regression tests, reconstruct the listings and validate links and
exercise declarations. The full check assembles the sector, checks
instruction comments against machine code and runs **41 examples**
and **ten compiler steps** under QEMU. Allow several minutes. The
[full TinyCC build](book/tinycc.md#reproduce-the-boot) is separate.

For the [Linux seed appendix](book/hex0.md), follow its setup and
use `./check.sh --hex0`. Only this option builds the standalone
seed and runs its ten examples.

- `tools/tangle.sh status` lists the checked files. `tools/tangle.sh
  extract DIR` reconstructs them from the chapters in `book/SUMMARY.md`
  order. Use a fresh destination. The appendix uses named chunks for
  its seed. The [boot sector](book/boot.md#what-can-one-sector-do)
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
  the load list itself, the five jobs and the two compiler drivers.
  The book also reconstructs the boot sector, its primitives,
  the reader, the code that resumes Forth and `boot/answer.fth`,
  the job the demo runs twice.
  A regression test compares the register example
  with the assembler and library definitions in the pinned checkout.
- Each `step=` block adds definitions to the previous job. The
  selected `run=` block supplies its final line. These blocks are
  separate from the 31 reconstructed files. The static check enforces
  step order. The full check runs all ten jobs, checks refusals,
  examines the early instruction bytes and compares six complete
  executables with the output of `boot/lesson.fth`.
- `example=sector` and `example=primitives` check the whole data stack.
  `example=library` runs a job once the kernel can open files.
  For `example=compiler` the checker compiles C, then runs the
  result. The two `example=functions` cases use the teaching job.
  The checker verifies the slot exchanges, calls and stack cleanup.
  It compares status and both output streams. Use `hex=` for
  raw bytes such as the call in `twice`. Refusals must
  report the specified code and line and leave no output file.
  Selected ELF offsets are checked against the worked traces. The
  check compares all 226 bytes in each of the three files from
  [the exit status puzzle](book/cc-program.md#one-byte-the-status-hides).
  Shell instructions and unmarked fragments are for the reader.
- To test an edit before moving the pin, run
  `FORTH_BOOTSTRAP=/path/to/forth-bootstrap ./check.sh`. Update the
  quoted files, dependent traces and examples together. Commit the
  source first, update the book's submodule to that commit, then run the
  checks without the override. Publish the source commit before the book
  so a fresh checkout can retrieve it.

## Render and package

From the book root, use mdBook 0.5.4, Python 3.11+, Git and Node.js 22+.
The packager checks the Forth checkout against the book's pin.

```sh
git submodule update --init forth-bootstrap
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
