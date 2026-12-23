# Two ways to get 42

How do you build a C compiler on a machine that has none?

Start with a **seed** small enough to write by hand. Ours is an
854-byte program for i386, the 32-bit x86 architecture. That count
includes the executable headers. The seed knows 21 Forth operations,
called **words**. Here's a complete file it can run.

```forth example=seed status=42
21 21 + 0 0 0 0 0 1 syscall6
```

This program adds 21 to itself and exits with status 42. By the
end of the book the same seed will run a C compiler written in Forth.
Give that compiler one line of C and it will produce an executable
that also exits with status 42.

```c
int main(void) { return 42; }
```

Where did the five zeros and the system call go? We'll find the
instructions that do their job, then use the compiler to build
another compiler, TinyCC.

## The whole bootstrap on one page

A **bootstrap** builds each tool with the tools already at hand.
The table follows the default boot. Read from the top and ask
at each step, **what can we run now?**

| What runs | What it gives us |
|---|---|
| [Boot sector](tinycc.md#what-starts-the-machine) | These 512 bytes assemble the rest of the builder-hex0 kernel from hexadecimal text. |
| Kernel assembler | The 854-byte Forth seed. |
| [Forth seed](compiler-loop.md) | Machine code for new Forth words. Each new word can help define the next. |
| [Forth library](library.md) | Words that read files, choose between instructions and reserve memory. |
| [C compiler written in Forth](load.md) | A command runner, the tools to prepare the C sources and the first working TinyCC. |
| [TinyCC](tinycc.md#compare-the-right-files) | Successive builds of TinyCC itself. At `tcc-boot1` we can match a compiler built by another route. |

Could the boot sector itself run Forth? [It can](tinycc.md#what-starts-the-machine).
That changes the first two rows. We get the same 854-byte seed.

We'll start in the middle, with Linux running the seed. The last
chapter puts the pieces together in one boot. If you can read a
short C function, you can follow along. We'll learn Forth and i386
as we go. You can leave the full source listings closed.

## Try the first file

Use x86-64 Linux with Git, Bash and coreutils. If you're reading
the offline ZIP, follow `README.txt` inside it to get the matching
book checkout. From the root of that checkout, fetch the pinned
sources and the assembler for the exercises.

```sh
git submodule update --init forth-bootstrap
cd forth-bootstrap
git submodule update --init vendor/stage0-posix
git -C vendor/stage0-posix submodule update --init bootstrap-seeds
```

Stay in `forth-bootstrap/` for the exercises. The assembler reads
**hex0**, pairs of hexadecimal digits with comments, and writes the
bytes they describe.

```sh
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

The zeros matter to `syscall6`. It always takes six arguments followed
by a call number, even when the kernel uses only one argument.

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
