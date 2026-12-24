# An executable in 98 bytes

For `/seed-forth` the kernel knew where to find `enter`. For
`/out` it reads the starting address from the file. Let's make
the program at that address exit with 42.

```c
int main(void) { return 42; }
```

Leave the C on paper for now. We'll write the instructions
ourselves and borrow the bootstrap's file format. Once the
program runs, we'll teach Forth to read the number, then the
whole line.

That's the start of our **compiler**. By the time `main` has a
caller we'll be able to [compare every byte](load.md) with the
compiler that builds TinyCC.

## Set up the file

Use the [same QEMU setup](start.md#try-the-first-file) with
Bash, Python 3.11 or later, coreutils and `cmp` from diffutils.
In `forth-bootstrap/`, run this line once per Bash session.
It saves the path to a fresh directory in `work` and defines
`build`. It runs no compiler.

```sh
source ../tools/lesson.sh
```

When a later exercise says to save C in `"$work/test.c"`,
run `printf '%s\n' "$work/test.c"` in Bash. Paste the printed
path into your editor. Each new session gets a new directory.

Give `build` a step name to try the code from the book.
Each build starts at the boot sector. In that one boot,
Forth writes a program and the guest kernel runs it. We get a
copy of the file in `"$work/out"` to inspect. Use only source
you trust. A later step can take a minute in QEMU.

Can our program run before the compiler knows how to read
even one digit?

```sh
build emit
```

Expect `98` and `exit 42`. The program returned 42. The build
succeeded, so `build` returns zero to Bash. If the compiler
stops with an error, Bash gets the compiler's status instead.

The 42 is still in the compiler itself. Let's work out what
those 98 bytes buy us.

<details>
<summary>Type your own compiler alongside the book</summary>

Keep your work in a file that survives a new shell. The helper
calls it `"$mine"` and sets it to `"$HOME/forth-notes/cc.fth"`.
Create the directory with `mkdir -p "$HOME/forth-notes"`.
If that file is already in use, set `mine` to a different path
each time you start a shell.

Try the named command first. It uses a separate copy from the
book. Then type the definitions into your file and add the run
line. At the next step keep the definitions, remove the previous
run line and add the new blocks.

Only after you add the new run line, repeat the experiment
with `build` **without a name**. For example, replace
`build math` with `build` and keep the same input. Neither
kind of build writes to `"$mine"`.

If you see a word followed by `?`, check its spelling and the
order of your definitions. Forth has to [find a word](reader.md)
before it can compile a call to it.

</details>

<details>
<summary>Inspect the entire Bash helper</summary>

```sh
# Source from forth-bootstrap/ in Bash. No build runs during setup.
work=$(mktemp -d) || return 1
mine="$HOME/forth-notes/cc.fth"

build() (
  set -eu
  : > "$work/out" || exit $?
  job=$mine
  if (( $# )); then
    job="$work/lesson.fth"
    python3 ../tools/steps.py "$1" > "$job" || exit $?
  fi
  python3 boot/lesson.py build "$job" -o "$work/out"
)
```

`python3 ../tools/steps.py emit` prints the definitions and
run line from this chapter. The script copies the marked
blocks in reading order.
It never runs Forth or supplies missing code.

Once `build` starts it clears the previous output. If Bash can't
open the input file, `build` never starts. Check for a fresh
size and exit status before inspecting any bytes.
The parentheses keep `set -eu` inside the function.
`boot/lesson.py build` runs the job in QEMU. It copies a pipe
or file unchanged and takes an empty input if you're at a terminal.
That's why `build emit` won't wait for you to type.

</details>

## Work backward from exit

In [the system call exercise](reader.md#crossing-into-the-kernel)
we gave `syscall6` the status 42 and the call number 1. It puts
the first argument in `ebx` and the call number in `eax`.
Suppose the calculation left 42 in `eax`. We can ask the kernel
to exit in nine bytes.

| Bytes in hex | Instruction | Why here? |
|---|---|---|
| `89 c3` | `mov ebx, eax` | Save the status before we reuse `eax`. |
| `b8 01 00 00 00` | `mov eax, 1` | Select the kernel's exit call. |
| `cd 80` | `int 0x80` | Ask the kernel to perform it. |

How do we put 42 in `eax`? We already have an instruction that puts
a number there. Copy the middle row and change its four-byte
**immediate**, the number stored right in the instruction.
42 is `2a` in hex. With the low byte first we get `b8 2a 00 00 00`.

## Give the instructions a home

Our four instructions take 14 bytes. What does the kernel need
from the other 84?

It needs to know what to load and where to start.
We'll write an **ELF** file, short for Executable and Linkable
Format. In our file, 52 bytes describe the executable and 32
describe the region of memory to load. The first instruction
follows those 84 bytes.

`c,` adds a byte to the Forth dictionary. We want a separate
buffer for the program we're writing. `cc-emit-byte` writes to
`cc-out-buf` and advances `cc-out-pos`, the count of bytes written
so far. `cc-emit-4le` writes the low four bytes of a cell, low
byte first. `x{` uses the [same hex reader as `c{`](control.md#where-the-bytes-go)
with this new destination.

If you're typing along, open the file you chose under
**Type your own compiler** in [the setup](#set-up-the-file).
Copy both Forth blocks and the final run line.
Keep the three `include` lines. They give us the [arena](arena.md),
the buffers and the [ELF header writer](cc-output.md#source-for-the-executable-format-and-instructions).

```forth step=emit
include forth/020-cc-arena.fth
include cc/030-cc-io.fth
include cc/080-cc-elf.fth

: start-file  cc-out-init cc-emit-elf-header ;
: load,  x{ b8 } cc-emit-4le ;
: exit-code,
  x{ 89 c3 }
  x{ b8 } 1 cc-emit-4le
  x{ cd 80 } ;
```

While we define `load,`, `x{ b8 }` compiles the equivalent of
`184 cc-emit-byte`. Only when we run `42 load,` does the opcode
`b8` go into the output. That leaves 42 on the Forth stack for
`cc-emit-4le`. What would go
wrong if we ran `exit-code,` before `load,`? The processor
would reach the system call before it ever saw our 42.

## Fill two blanks

The header writer left two zeros for the file size and the
size in memory. The segment starts at file offset zero, so it
includes the 84 header bytes even though execution skips them.
We need no extra space in memory. Both sizes are **98** bytes
(84 + 5 + 9). Each size occupies four bytes.
`cc-out-patch-4le` takes a value and an offset and overwrites
those four bytes without moving the end of the buffer.

```forth step=emit
create output-name s, /out 0 c,
: send-file
  output-name 577 493 open
  dup 0< if, 121 die then,
  dup cc-out-buf cc-out-pos @ write
  cc-out-pos @ <> if, 122 die then,
  close if, 124 die then, ;
: finish-file
  cc-out-pos @ cc-filesz-offset cc-out-patch-4le
  cc-out-pos @ cc-memsz-offset cc-out-patch-4le
  send-file ;
```

Where should the bytes go? `output-name` gives us the address of
a filename. `s, /out` copies the four characters into the dictionary.
`0 c,` adds a zero byte so the kernel knows where the name ends.

`open` takes the name, flags and mode. We use the same numbers
as the full compiler. The flags 577 request writing (1), creating
(64) and truncating (512). The mode 493 is octal `755`. Our kernel
checks just the create bit and gives us a fresh file.

On success `open` leaves a **file descriptor**, a number that
identifies the open file. Follow that number through three checks.

- `dup 0<` tests a copy of the result from `open`. A negative
  result means failure (exit 121).
- `dup` saves a copy of the descriptor for `close`. After `write`,
  `<>` asks whether the count differs from the 98 we requested
  (exit 122). Once `if,` takes the flag, the descriptor is on top.
- `close` takes that last copy. A nonzero result would exit with 124.

Here the kernel writes all 98 bytes and `close` returns zero.
The full compiler can [retry a short write](load.md#where-does-compilation-end).

Add this last line to run the words we've defined.

```forth run=emit
start-file 42 load, exit-code, finish-file
```

## Try it

If you're typing along, run `build` now. If you're using the
published version, `build emit` already left its 98 bytes in
`"$work/out"`. Each build replaces this one output file.

```sh
od -An -tx1 -j68 -N8 "$work/out"
od -An -tx1 -j84 -N14 "$work/out"
```

`-j` skips that many bytes and `-N` gives the count to read, both
in decimal. Which two copies of a number should appear on the
first line? Where would you look for 42 on the second?

<details>
<summary>Check the two sizes and the instructions</summary>

```text
62 00 00 00 62 00 00 00
b8 2a 00 00 00 89 c3 b8 01 00 00 00 cd 80
```

98 is `62` in hex. The first size starts at offset 68, the
second at 72. The first `b8` is at 84, so 42 sits at offset 85.

</details>

## Pick up where you left off

Back in `forth-bootstrap/`? In Bash run `source ../tools/lesson.sh`.
Open the step below and use that chapter's input.
A named build gets all earlier definitions in one go.
For your own version use `build` with no name, and check
that `"$mine"` points to the file you saved.

<details>
<summary>Find a step and check its first result</summary>

| Step | What to try | Bytes | Exit |
|---|---|---:|---:|
| [`emit`](#set-up-the-file) | Write an executable with no input. | 98 | 42 |
| [`digits`](cc-input.md) | Feed in `42`, then `17`. | 98 | 42, 17 |
| [`literal`](cc-return.md) | Read a whole line of C. | 98 | 42 |
| [`pair`](cc-output.md) | Keep the high half of a number. | 99 | 42 |
| [`math`](cc-expressions.md) | Make multiplication happen first. | 157 | 42 |
| [`main`](cc-statements.md) | Give the function a caller. | 226 | 42 |
| [`locals`](cc-locals.md) | Store 21, then use it twice. | 272 | 42 |
| [`branch`](cc-branch.md) | Skip a block. | 296 | 7 |
| [`loop`](cc-loop.md) | Come back to a test. | 356 | 42 |
| [`functions`](cc-functions.md) | Pass 21 to another function. | 301 | 42 |
| [`functions` again](cc-memory.md) | Read a field from a record. | 442 | 42 |

</details>

For the file comparisons, [rebuild the reference](load.md#rebuild-the-reference)
in the new directory. It takes one command block.

To make this program exit with 17 we'd have to edit `42 load,`.
Can we [read the number from a file](cc-input.md) and leave
the compiler alone?
