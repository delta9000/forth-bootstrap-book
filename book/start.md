# Two ways to get 42

```forth example=sector stack=42
21 21 +
```

```c
int main(void) { return 42; }
```

Both programs give us 42. A PC can boot into a Forth that
reads and runs the first one. That Forth fits in **one
512-byte sector**. How do we get from there to running the
second program?

We'll use Forth to build a kernel, the part of an operating
system that runs programs. Then we'll write a C compiler in
the same Forth. Somewhere in the file that compiler writes,
we should find instructions that **tell the kernel the answer**.
Where does the call to the kernel come from?

If you can read the C function above, you can start here.
We'll learn Forth and the processor's instructions as we go.

## Read the stack

Forth calls its operations **words**. The word `+` takes two
numbers from the top of a **stack** and puts back their sum.
We write the top on the right. The numbers come first, so
both are waiting when we reach `+`. Leave spaces between
the parts. Forth reads `21 +` as a number and a word, but
`21+` as one name it doesn't know.

<div class="stack-trace">

| After reading | Stack |
|---|---|
| First `21` | `21` |
| Second `21` | `21 21` |
| `+` | `42` |

</div>

Now slip a `7` in front of the first `21`. What will `+` do
with three numbers on the stack?

<details>
<summary>Check which two it takes</summary>

`7 21 21` becomes **`7 42`**. The `7` is still there. Add
one more `+` and you'll get `49`.

</details>

## Try the first file

We'll boot a virtual PC in QEMU. Use x86-64 Linux with Git,
Python 3.11 or later, GNU binutils and `qemu-system-x86_64`
with SeaBIOS. Allow 4 GiB of memory for the guest. You can also
follow the stack on paper and [see where we're going](#the-whole-bootstrap-on-one-page).

If you're reading online and need the files, clone this edition.

```sh
git clone --branch optimize/seed https://github.com/delta9000/forth-bootstrap-book.git
cd forth-bootstrap-book
```

Already have the book? Start in its root directory. For the
offline edition, follow `README.txt` to get the matching revision.
Then fetch the exact Forth sources recorded by that revision.

```sh
git submodule update --init forth-bootstrap
cd forth-bootstrap
```

Stay in `forth-bootstrap/` for the exercises. These commands
create or replace `answer.fth`, then run it.

```sh
printf '%s\n' '21 21 +' > answer.fth
python3 boot/lesson.py sector answer.fth
```

Look for **`stack 42`**. Where did that line come from? The
Forth has no print word yet.

1. The script uses GNU `as` and `ld` to build the sector from
   `boot/sector.s`. It puts the sector and your text on a disk image.
2. Inside QEMU the PC's firmware, the BIOS, loads the sector.
   The sector reads the text and runs the Forth.
3. At the end of input QEMU pauses just before the processor
   executes `hlt`, the halt instruction. The script reads the
   stack through QEMU's debugger and prints it.

Try the extra `7` without making a file. The dash tells the script
to take the program from standard input.

```sh
printf '%s\n' '7 21 21 +' | python3 boot/lesson.py sector -
```

Expect `stack 7 42`. Each invocation boots afresh. Use trusted
source and supply every input a word needs. The sector has no
stack bounds checks.

## The whole bootstrap on one page

A **bootstrap** builds each tool with the tools already at hand.
Our starting program, the **seed**, is the boot sector. Its
**dictionary** pairs eleven Forth names with their instructions.
One of those words, `:`, lets us add more. As you read down the
table, ask **what can we run now?**

| What runs | What it gives us |
|---|---|
| [Boot sector](boot.md#what-starts-the-machine) | New Forth words compiled into machine code. |
| [Forth definitions](boot.md#extending-the-sector) | The remaining words the library needs, including a way to read the next name. |
| [Forth library](library.md) | Branches, arrays and a new loop for reading Forth. |
| [Assembler written in Forth](boot.md#one-word-on-both-sides-of-the-kernel) | A kernel that runs programs and calls back into Forth. |
| [C compiler written in Forth](cc-first.md) | A command runner, the tools to prepare the C sources and the first working TinyCC. |
| [TinyCC](tinycc.md#compare-the-right-files) | Successive builds of TinyCC itself. We and live-bootstrap start with different C compilers. At which stage do we first build identical copies of TinyCC? |

On a full boot the library stays in the dictionary while the
kernel starts. We'll [follow one word](boot.md#one-word-on-both-sides-of-the-kernel)
from the assembler [into the C compiler](tinycc.md#the-first-job-on-the-full-disk).
The exercises stop at different points along that same path.

## What has to stay true?

An **invariant** is a fact we rely on as the implementation
changes. Here are three ways we'll put one to the test.

- If a machine holds 32 bits in a register, how can a
  [stack item keep all 64](seed.md#one-value-in-two-places)?
- When we replace a word, do [calls to its old address](arena.md)
  still have the promised effect on the stack?
- Can the compiler [leave a jump unfinished](cc-branch.md)
  and still land on the right instruction?

We could type `21` twice because we knew the number. Suppose
another word leaves its answer on the stack. How can we
[double whatever it gave us](seed.md)?
