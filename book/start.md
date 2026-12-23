# Two ways to get 42

How do you build a C compiler on a machine that has none?

Start with a **seed**, a program small enough to write by hand.
Our 512-byte boot sector knows eleven Forth operations, called
**words**. One of them is `+`, so the sector can already run
`21 21 +` and get 42. How do we get that answer back to a shell?

We need a **kernel**, the part of the operating system that runs
programs and handles system calls. For the exercises we'll use
Linux and an 854-byte Forth seed that already knows `syscall6`.
Here that word asks Linux to end the program.

```forth example=seed status=42
21 21 + 0 0 0 0 0 1 syscall6
```

The sum becomes the program's **exit status**, the number the
shell gets back. We'll teach Forth enough words to compile C.
Give it this one line and it will produce an executable that
also exits with status 42.

```c
int main(void) { return 42; }
```

Where did the five zeros and the system call go? We'll find the
instructions that do their job, then use the compiler to build
another compiler, TinyCC.

## The whole bootstrap on one page

A **bootstrap** builds each tool with the tools already at hand.
On the **direct boot**, Forth builds its own kernel. As you read
down the table, ask **what can we run now?**

| What runs | What it gives us |
|---|---|
| [Boot sector](tinycc.md#what-starts-the-machine) | The first 512 bytes read Forth text and compile new words into machine code. |
| [Forth definitions](compiler-loop.md) | The remaining words the library needs. We can define `syscall6` now and use it once the kernel runs. |
| [Forth library](library.md) | Words for branches and arrays. Input still comes from memory until the kernel can open files. |
| [Assembler written in Forth](tinycc.md#one-word-on-both-sides-of-the-kernel) | A kernel that can run programs and call back into Forth. |
| [C compiler written in Forth](load.md) | A command runner, the tools to prepare the C sources and the first working TinyCC. |
| [TinyCC](tinycc.md#compare-the-right-files) | Successive builds of TinyCC itself. At `tcc-boot1` we can match a compiler built by another route. |

The **dictionary** pairs each word's name with its code. On the
direct boot it stays in memory. One word we'll follow, `cell[]`,
helps assemble the kernel. After the kernel starts, the C compiler
calls that same word to find the next slot in a table.

The 854-byte seed we run on Linux is a separate program for
32-bit x86 (i386). It supplies all 21 words the library needs.
The direct boot starts with eleven and reads definitions for
the rest from disk. It never loads the 854-byte program.

Both versions of Forth use 64-bit values and the same rules for
calling words. That lets us use the same library and C compiler
source in both. On Linux we can change a word and try it again
without rebooting.

If you can read a short C function, you can follow along. We'll
learn Forth and i386 as we go. You can leave the full source
listings closed.

## Try the first file

Use x86-64 Linux with Git, Bash and coreutils. If you're reading
the offline ZIP, follow `README.txt` inside it to get the matching
book checkout. From the root of that checkout, fetch the sources
for this edition.

```sh
git submodule update --init forth-bootstrap
cd forth-bootstrap
```

<details>
<summary>Try the direct boot now</summary>

With Python 3, GNU binutils for x86 and `qemu-system-x86_64` with
SeaBIOS, you can boot a small example. Allow 4 GiB for the guest.

```sh
python3 boot/build.py --run
```

The kernel runs `/answer.fth` twice. Look for **42** and then
**44** on the console. How can the same file print a different
answer the second time? The last chapter shows
[what survives the first call](tinycc.md#what-survives-a-second-call).

</details>

Stay in `forth-bootstrap/` for the Linux exercises. Fetch the
assembler, which reads **hex0** (pairs of hexadecimal digits with
comments) and writes the bytes they describe.

```sh
git submodule update --init vendor/stage0-posix
git -C vendor/stage0-posix submodule update --init bootstrap-seeds
./seed/build.sh
sha256sum -c tests/pins/seed.sha256
```

Look for `854 bytes` and `seed-forth: OK`. The first reports the size.
The second compares the file's SHA-256 digest with the recorded one.
Even a single wrong byte can leave the size unchanged.

The seed needs i386 execution support. If your kernel lacks it, install
QEMU user mode and prefix `./seed-forth` and the executables it writes
with `qemu-i386`. You won't need a 32-bit C library.

```sh
work=$(mktemp -d)
printf '%s\n' '21 21 + 0 0 0 0 0 1 syscall6' > "$work/answer.fth"
status=0
./seed-forth "$work/answer.fth" || status=$?
printf 'exit %s\n' "$status"
```

Expect `exit 42`. The shell prints that line. The seed itself
writes nothing.

## Read the stack

Forth keeps values on a stack. Each word takes its inputs from the
top, which we write on the right.

| After reading | Stack | What happened |
|---|---|---|
| `21 21` | `21 21` | Each number pushed one value. |
| `+` | `42` | Addition replaced the two values with their sum. |
| `0 0 0 0 0 1` | `42 0 0 0 0 0 1` | We supplied five unused arguments and a call number. |
| `syscall6` | Process exits | Linux i386 system call 1 used the first argument as the exit status. |

Count the six arguments from left to right. The `42` is argument 1.
The zeros fill slots 2 through 6. The `1` on top selects the exit
call. `syscall6` takes all seven values even though exit uses only
the first argument.

Change one `21` to `22`. Predict the status before you run it.

<details>
<summary>Check the sum</summary>

The first argument becomes 43. The shell prints `exit 43`.

</details>

The shell sees only the low eight bits of a normal exit status.
A result of 256 looks like zero. We'll need a stronger test when
we compare compilers.

## What has to stay true?

An **invariant** is a fact we rely on even as the implementation
changes. We'll check three.

- Each Forth stack item keeps all 64 bits on a 32-bit machine.
- When the library replaces a word, calls to its old address still
  have the promised effect on the stack.
- The compiler can leave a jump unfinished while it reads the input.
  The finished jump must land on the intended instruction.

Start with the first invariant. To avoid typing `21` twice, we'll
[copy the value on the stack](seed.md).
