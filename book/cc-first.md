# An executable in 98 bytes

What would you put in a file to make Linux report 42?

```c
int main(void) { return 42; }
```

Suppose we already know what that line means. We can leave
the C text on paper and write the instructions that give us
the answer. Once the file runs, we'll teach Forth to read
the number, then the whole line.

We'll build one **compiler** a few words at a time. First we'll
borrow the bootstrap's file format and write the instructions
ourselves. By the time `main` has a caller we'll be able to
[compare every byte](load.md) with the compiler that builds TinyCC.

## Set up the file

Use Bash and GNU `cmp` (from diffutils) in `forth-bootstrap/`
with the [Linux seed built](start.md#try-the-first-file).
Run this line once per shell. It saves the path to a fresh
directory in `work` and defines `build`. It reads no input and runs no compiler.

```sh
source ../tools/lesson.sh
```

If you need QEMU, follow that line with `runner=(qemu-i386)`.
The examples share the bootstrap's trusted-input assumptions.
Use source you trust. Under QEMU a later step can take a minute.

To try a published step, give `build` its name. This uses
Python 3.11 or later. Can our program run before the compiler
knows how to read even one digit?

```sh
build emit
```

Expect `98` and `exit 42`. Forth has written a whole executable.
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

If a word is missing, the seed can stop with status 2.
Its [message](reader.md#crossing-into-the-kernel) goes to
standard output. Check `od -c "$work/out"` for the name and
a question mark.

</details>

<details>
<summary>Inspect the entire Bash helper</summary>

```sh
# Source from forth-bootstrap/ in Bash. No build runs during setup.
work=$(mktemp -d) || return 1
runner=()
mine="$HOME/forth-notes/cc.fth"

build() (
  set -eu
  : > "$work/out" || exit $?
  job=$mine
  if (( $# )); then
    job="$work/lesson.fth"
    python3 ../tools/steps.py "$1" > "$job" || exit $?
  fi
  "${runner[@]}" ./seed-forth forth/010-lib.fth \
    "$job" > "$work/out" || exit $?
  if ! printf '\177ELF' | cmp -s -n 4 - "$work/out"; then
    echo "Expected an ELF file in $work/out" >&2
    exit 1
  fi
  wc -c < "$work/out"
  chmod +x "$work/out" || exit $?
  status=0
  "${runner[@]}" "$work/out" || status=$?
  printf 'exit %s\n' "$status"
)
```

`python3 ../tools/steps.py emit` prints the definitions and
run line from this chapter. It needs Python 3.11 or later.
The script copies the marked blocks in reading order.
It never runs Forth or supplies missing code.

`build` clears the previous output before it extracts any code.
A compiler failure stops the build. On success `cmp` checks the
first four bytes for the ELF signature, then we count the bytes
and run the file. A signature alone can't tell us the file is safe.

The program itself can return a nonzero status. The last `||`
saves that status for `printf`. The parentheses keep `set -eu`
inside the function.

</details>

## Work backward from exit

In the [first exercise](start.md#read-the-stack) we gave
`syscall6` the status 42 and the call number 1. We can do
the same job in nine bytes if someone leaves 42 in `eax` for us.

| Bytes in hex | Instruction | Why here? |
|---|---|---|
| `89 c3` | `mov ebx, eax` | Save the status before we reuse `eax`. |
| `b8 01 00 00 00` | `mov eax, 1` | Select the i386 Linux exit call. |
| `cd 80` | `int 0x80` | Ask the kernel to perform it. |

How do we put 42 in `eax`? We already have an instruction that puts
a number there. Copy the middle row and change its four-byte
**immediate**, the number stored right in the instruction.
42 is `2a` in hex. With the low byte first we get `b8 2a 00 00 00`.

## Give the instructions a home

Linux needs to know what to load and where to start. The
[Linux seed](seed.md) is itself an **ELF** file. We'll use
the same format. In our file, 52 bytes describe the executable
and 32 describe the region of memory to load. The first
instruction follows those 84 bytes.

`c,` adds a byte to the Forth dictionary. We want a separate
buffer for the program we're writing. `cc-emit-byte` writes to
`cc-out-buf` and advances `cc-out-pos`, the count of bytes written
so far. `cc-emit-4le` writes the low four bytes of a cell, low
byte first. `x{` uses the [same hex reader as `c{`](control.md#where-the-bytes-go)
with this new destination.

The three includes below give us the [arena](arena.md), the
input and output buffers, and the [ELF header writer](cc-output.md#source-for-the-executable-format-and-instructions).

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

In `42 load,`, `x{ b8 }` writes the opcode and leaves 42 on
the Forth stack for `cc-emit-4le`. What would go
wrong if we ran `exit-code,` before `load,`? The processor
would reach the system call before it ever saw our 42.

## Fill two blanks

The header writer left two zeros for the file size and the
size in memory. We have no extra data, so both should be
84 + 5 + 9 = **98**. Each size occupies four bytes.
`cc-out-patch-4le` takes a value and an offset and overwrites
those four bytes without moving the end of the buffer.

```forth step=emit
: send-file
  1 cc-out-buf cc-out-pos @ write
  cc-out-pos @ <> if, 122 die then, ;
: finish-file
  cc-out-pos @ cc-filesz-offset cc-out-patch-4le
  cc-out-pos @ cc-memsz-offset cc-out-patch-4le
  send-file ;
```

`send-file` writes the buffer to standard output, descriptor 1.
If the write returns anything other than the full count, we stop
with status 122. The full compiler can [retry a short write](load.md#where-does-compilation-end).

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

Back in `forth-bootstrap/` with the seed built? In Bash run
`source ../tools/lesson.sh`. Add `runner=(qemu-i386)` if you
use QEMU. Open the step below and use that chapter's input.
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

We can run a program now. Next we'll
[move the 42 out of the compiler](cc-input.md).
