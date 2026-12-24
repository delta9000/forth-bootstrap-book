# Two ways to get 42

Can you spot what the second program leaves out?

```forth example=seed status=42
21 21 + 0 0 0 0 0 1 syscall6
```

```c
int main(void) { return 42; }
```

Run the first line in Forth on Linux and the shell gets 42.
Compile the second line and run the result. The shell gets 42
again. The Forth line makes a **system call**, a request
to the kernel, the part of Linux that runs programs. Where
does the C program make that request?

We'll build the C compiler in Forth and find the missing
instructions in the file it writes. By the last chapter, a
compiler we built will compile `twice(21)` in C. If you can
read a short C function, you can start here. We'll learn Forth
and the processor's instructions as we go.

## Read the stack

Forth calls its operations **words**. Each word takes its inputs
from the top of a stack, which we write on the right. In Forth
the numbers come first. Follow `21 21 +` through the first two
rows. How much of that sum is still there when we reach `syscall6`?

<div class="stack-trace">

| After reading | Stack |
|---|---|
| `21 21` | `21 21` |
| `+` | `42` |
| `0 0 0 0 0 1` | `42 0 0 0 0 0 1` |
| `syscall6` | Process exits |

</div>

The two numbers become their sum. It stays on the stack as
we push six more values. The `1` on top selects the Linux i386 exit call.
The sum and the five zeros below the `1` supply six arguments.
Exit uses just the first one, our sum. The word `syscall6`
takes all seven values.

Change the first `21` to `22`. What number will the shell get?

<details>
<summary>Check your change</summary>

`22 21 +` leaves **43**. The five zeros leave that value in
place as the first argument. The shell gets 43.

</details>

The number the shell gets back is the **exit status**.
The shell sees only the low eight bits of the value we supply.
Could two different sums look the same? Later we'll
[catch that in the act](cc-program.md#one-byte-the-shell-cannot-see).

## One program to start with

How do we build a compiler on a machine that has none?
Start with a **seed**, a program small enough to write by hand.
On a bare machine our 512-byte boot sector starts with eleven
Forth words. For the exercises we'll run a separate 854-byte
seed on Linux. It already knows `syscall6`.

You can trace the examples on paper. To see the result in your
own shell, try the first file. To see where the pieces fit,
[jump to the map](#the-whole-bootstrap-on-one-page).

## Try the first file

Use x86-64 Linux with Git, Bash and coreutils. If you're reading
the offline ZIP, follow `README.txt` inside it to get the matching
book checkout. From the root of that checkout, fetch the sources
for this edition.

```sh
git submodule update --init forth-bootstrap
cd forth-bootstrap
```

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

Try the first line of Forth. These programs run with your
permissions, even under QEMU. Use inputs you trust.

```sh
work=$(mktemp -d)
printf '%s\n' '21 21 + 0 0 0 0 0 1 syscall6' > "$work/answer.fth"
status=0
./seed-forth "$work/answer.fth" || status=$?
printf 'exit %s\n' "$status"
```

Expect `exit 42`. The shell prints that line. The seed itself
writes nothing.

<details>
<summary>Got “Exec format error” and exit 126?</summary>

If the digest matched, your kernel may lack support for 32-bit
x86 (i386) programs. Install QEMU user mode for Linux. In the
same shell, run the file you just made through `qemu-i386`.

```sh
status=0
qemu-i386 ./seed-forth "$work/answer.fth" || status=$?
printf 'exit %s\n' "$status"
```

If you see `exit 42`, keep putting `qemu-i386` before
`./seed-forth` and the executables it writes. You won't need
a 32-bit C library.

</details>

Now change one `21` to `22` in the command that writes
`answer.fth`. Create the file again and run it the same way.
You should see `exit 43`.

## The whole bootstrap on one page

A **bootstrap** builds each tool with the tools already at hand.
On the **direct boot**, Forth builds its own kernel. As you read
down the table, ask **what can we run now?**

| What runs | What it gives us |
|---|---|
| [Boot sector](boot.md#what-starts-the-machine) | The first 512 bytes read Forth text and compile new words into machine code. |
| [Forth definitions](boot.md#extending-the-sector) | The remaining words the library needs. We can define `syscall6` now and use it once the kernel runs. |
| [Forth library](library.md) | Words for branches and arrays. Input still comes from memory until the kernel can open files. |
| [Assembler written in Forth](boot.md#one-word-on-both-sides-of-the-kernel) | A kernel that can run programs and call back into Forth. |
| [C compiler written in Forth](cc-first.md) | A command runner, the tools to prepare the C sources and the first working TinyCC. |
| [TinyCC](tinycc.md#compare-the-right-files) | Successive builds of TinyCC itself. Which file will first match live-bootstrap's build, which starts with a different C compiler? |

A Forth **dictionary** pairs each word's name with its code.
On the direct boot the library stays in that dictionary while
the kernel starts. Later we'll [follow a single word](boot.md#one-word-on-both-sides-of-the-kernel)
from the assembler [into the C compiler](tinycc.md#the-first-job-on-the-full-disk).

Our Linux seed runs on 32-bit x86 (i386). It supplies all 21
words the library needs. The direct boot starts with eleven and
reads definitions for the rest from disk. It never loads the
854-byte program.

Both versions of Forth use 64-bit values and the same rules for
calling words. We can try the same library and compiler on Linux
without rebooting after each change.

<details>
<summary>Try the direct boot now</summary>

With Python 3, GNU binutils for x86 and `qemu-system-x86_64` with
SeaBIOS, you can boot a small example. Allow 4 GiB for the guest.

```sh
python3 boot/build.py --run
```

The kernel runs `/answer.fth` twice. Look for a number after
each call on the console. Did the kernel clear everything
between calls? Follow
[what survives the first call](boot.md#what-survives-a-second-call).

</details>

## What has to stay true?

An **invariant** is a fact we rely on as the implementation
changes. Here are three ways we'll put one to the test.

- If a machine holds 32 bits in a register, how can a
  [stack item keep all 64](seed.md#one-value-in-two-places)?
- When we replace a word, do [calls to its old address](arena.md)
  still have the promised effect on the stack?
- Can the compiler [leave a jump unfinished](cc-branch.md)
  and still land on the right instruction?

We can already add two copies of 21. Next, we'll
[define a word](seed.md) that doubles a number.
