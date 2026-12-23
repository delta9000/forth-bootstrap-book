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

At each step ask two questions. **What can we read?** At first,
nothing. Eventually we'll read a file with several functions.
**What can we write?** Even the first step writes a complete
Linux executable. We'll be able to run it after every change.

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

## Set up the file

Work in `forth-bootstrap/` with the [seed built](start.md#try-the-first-file).
Keep this Bash shell open. Each program we build will replace
the previous one in a fresh working directory.

```sh
work=$(mktemp -d)
```

Type the next two Forth blocks into `"$work/cc.fth"`, or use the
[extraction command below](#try-it) to copy them. The three
includes give us the [arena](arena.md), the input and output
buffers, and the [ELF header writer](cc-output.md#source-for-the-executable-format-and-instructions).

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

Each step **keeps the definitions and replaces the run line**.

- **By hand**, remove the previous run line from `"$work/cc.fth"`,
  append the new definitions, then add the new run line.
  Skip every `steps.py` command below. Each one overwrites the file.
- **From the chapters**, use Python 3.11 or later to copy a complete
  step. The script joins the marked blocks in reading order. It
  never runs Forth or supplies any missing code.

Here's how to get a fresh copy of the first step.

```sh
python3 ../tools/steps.py emit > "$work/cc.fth"
```

For QEMU, use `runner=(qemu-i386)` instead of `runner=()` in
the first line below. Bash expands an empty array to no arguments.

```sh
runner=()
build() (
  set -eu
  "${runner[@]}" ./seed-forth forth/010-lib.fth \
    "$work/cc.fth" > "$work/out" || exit $?
  wc -c < "$work/out"
  chmod +x "$work/out"
  status=0
  "${runner[@]}" "$work/out" || status=$?
  printf 'exit %s\n' "$status"
)
build
```

Expect `98` and `exit 42`. The first line counts the bytes that
Forth wrote. The second reports what happened when we ran them.
The parentheses keep `set -e` inside `build`. A failed compiler
stops the build, while `||` lets us collect the program's nonzero
status.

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
Changing `42` to `17` in the run line should change only `2a` to `11`.

</details>

## Pick up where you left off

If you start a new shell, repeat [the setup](#set-up-the-file)
and [the first build](#try-it). Extract any step by changing
`emit` in the Python command. Each file stands on its own
with the includes in this checkout.

| Step | What to try |
|---|---|
| [`digits`](cc-input.md) | Change the number without editing Forth. |
| [`literal`](cc-return.md) | Feed the compiler a whole line of C. |
| [`pair`](cc-output.md) | Keep the high half of a number. |
| [`math`](cc-expressions.md) | Make multiplication happen first. |
| [`main`](cc-statements.md) | Match the bootstrap's executable byte for byte. |
| [`locals`](cc-locals.md) | Store 21, then use it twice. |
| [`branch`](cc-branch.md) | Skip a block. |
| [`loop`](cc-loop.md) | Come back to a test. |
| [`functions`](cc-functions.md) | Pass 21 to another function. |

The small jobs are experiments on the inputs shown here. They share
code with the bootstrap, including its trusted-input assumptions.
Run them only on source you trust. Under QEMU, loading the later
layers can take a minute even for one line of C.

Let's [move the 42 out of the compiler](cc-input.md).
