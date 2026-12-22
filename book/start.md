# Two ways to get 42

What would it take to build a C compiler on a machine that has none?
Start with a program small enough to read a byte at a time. Teach it
to define new operations. Use those operations to write a compiler.
Then ask the compiler to build one that other people have built,
and compare the results.

Our first program, the **seed**, is a 1,020-byte i386 executable,
including its headers. It speaks a small dialect of Forth. Here is
a complete file it can read.

```forth example=seed status=42
21 21 + 0 0 0 0 0 1 syscall6
```

Later the same seed will load a C compiler written in Forth. Give the
compiler this file and it will write a second program.

```c
int main(void) { return 42; }
```

Both programs tell their caller **42**. The first one spells out how to
leave a process. The second leaves that job to code the compiler writes.
We will find the instructions that do it.

## Try the first file

You need a shell, Git, Bash, coreutils and an x86-64 Linux machine
that can run 32-bit i386 executables. The seed needs no installed
32-bit C library. Start at the root of the book checkout. These
commands get the exact source and the small assembler used in the host
exercises.

```sh
git submodule update --init forth-bootstrap
cd forth-bootstrap
git submodule update --init vendor/stage0-posix
git -C vendor/stage0-posix submodule update --init bootstrap-seeds
```

Stay in `forth-bootstrap/` for the exercises. Here and throughout,
paths such as `seed/SPEC.md` start in this directory. The host assembler
reads **hex0**, pairs of hexadecimal digits with comments, and writes
the bytes they describe.

```sh
./seed/build.sh
sha256sum -c tests/pins/seed.sha256
```

The build reports `1020 bytes`. The second command should print
`seed-forth: OK`. It compares the assembled file with the recorded
digest. Even a one-byte change can leave the size alone.

```sh
work=$(mktemp -d)
printf '%s\n' '21 21 + 0 0 0 0 0 1 syscall6' > "$work/answer.fth"
status=0
./seed-forth "$work/answer.fth" || status=$?
printf 'exit %s\n' "$status"
```

Expect `exit 42`. The shell prints this line. The seed writes nothing.
It opens the file named on the command line. If the shell reports
`Exec format error`, check the kernel's IA32 support. With QEMU user mode
installed you can also run `qemu-i386 ./seed-forth "$work/answer.fth"`
and capture its status the same way. Keep using that prefix on both
the seed and the programs it writes. This runs individual examples
under emulation. The final boot has its own requirements.

## Read the stack

Forth keeps its working values on a stack. Put the most recent value
on the right. A name for an operation is a **word**. Apply each word
to the values already there.

| After reading | Stack | Why |
|---|---|---|
| `21 21` | `21 21` | Each number adds one value. |
| `+` | `42` | Addition takes two values and leaves their sum. |
| `0 0 0 0 0 1` | `42 0 0 0 0 0 1` | Supply five unused arguments and a call number. |
| `syscall6` | Process exits | System call 1 on Linux i386 takes the first argument as the exit status. |

Why are there five zeros for an operation with one argument? The word
`syscall6` has a fixed interface. It takes six arguments followed by a
call number. Removing a zero would make it take a value from below
the part of the stack we prepared.

Try changing one `21` to `22`. Predict the status before running it.

<details>
<summary>Check the prediction</summary>

Addition leaves 43. The five zeros and the call number stay in place,
so the shell reports `exit 43`. On Linux the shell gets only the low
eight bits of a normal exit status. A result of 299 would look the
same. We will need stronger checks than an exit status.

</details>

## What has to stay true?

An **invariant** is a fact that must still hold at a particular point,
even if we change how we get there. We will follow three through the book.

- [The seed](seed.md) must preserve a whole Forth value across a word
  call. Each value occupies 64 bits on a 32-bit processor.
- [The library](library.md) can change how a word runs. Code that
  already calls the old address must still get the promised stack effect.
- [The compiler](load.md) can leave a branch destination blank while
  parsing. Every branch that runs must reach the right instruction in
  the finished file.

The [last chapter](tinycc.md) uses a different kind of evidence.
It follows two build paths to the first point where their output
files must agree. If you already know Forth, you can start with the
compiler and come back to the word definitions as needed. Expand a
source listing when you want the exact bytes behind a step.
