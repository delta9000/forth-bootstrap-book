# A cell on a 32-bit machine

To double the number on top of the stack, we need a second
copy for `+`. The word `dup` makes that copy. Try it in
[the first file](start.md#try-the-first-file). Replace `21 21 +`
with `21 dup +` and watch the **data stack**.

| After | Data stack | What changed |
|---|---|---|
| `21` | `21` | Push one number |
| `dup` | `21 21` | Keep two copies |
| `+` | `42` | Replace both by their sum |

## Give the work a name

Put `dup +` in a word of your own. Save these two lines as
`twice.fth`. The spaces around `:` and `;` matter. Each is a word.

```forth example=sector stack=42
: twice dup + ;
21 twice
```

The colon reads the name `twice`. The words up to the semicolon
say what to do **when we call it**. Run the file on the sector.

```sh
python3 boot/lesson.py sector twice.fth
```

Expect `stack 42`. What if you replace `21 twice` with
`7 twice twice`? Try it. The first call leaves 14 for the next
one to double, giving 28.

**Your turn.** Define `triple` using `twice`. Start with
`14 dup` on paper. How can you double just one copy, then
add the other? Try your new word with `14 triple`.

<details>
<summary>Check the definition and the stack</summary>

```forth example=sector stack=42
: twice dup + ;
: triple dup twice + ;
14 triple
```

Inside `triple`, `dup` gives `14 14`. The call to `twice`
leaves `14 28`. The final `+` gives 42.

</details>

We write the [**stack effect**](words.md) of `twice` as `( n -- 2n )` and
of `dup` as `( a -- a a )`. Inputs go before `--` and outputs after it.
Values farther down stay put. Leave these notes out of programs
for the sector.

The word `swap ( a b -- b a )` exchanges the top two values.
Then `drop ( a -- )` removes the top value. Which number survives
`21 9 swap drop`?

<details>
<summary>Check which number survives</summary>

After `swap` the stack holds `9 21`. The rightmost value goes,
leaving `9`.

</details>

## One value in two places

Could a broken copy still give us 42? Suppose `dup` copies only
the low 32 bits of a 64-bit value and fills the rest with zeros.
All the bits of 21 fit in the low half. To catch that bug we'll
need a number that uses the high half too.

Each stack item is a **cell** of eight bytes, or 64 bits.
The processor keeps the top cell in two **registers**, storage
locations inside the processor. In 32-bit mode each holds four
bytes. `eax` holds the low four and `edx` the high four.
We write the pair as `edx:eax`, high half first.

The next cell down lives in memory. The register `esi` holds its
**address**, the number of its first byte. In assembly, brackets
enclose the address. The low half sits at `[esi]`, the high half at
`[esi+4]`. The bytes run from least to most significant, an order
called **little-endian**.

Trace `21 dup +` again. The halves are decimal and `S` stands for
`esi` just after pushing `21`. Watch what moves when the
registers still say `0:21`.

| After | `edx:eax` | `esi` | Second cell, low then high |
|---|---|---|---|
| `21` | `0:21` | `S` | none |
| `dup` | `0:21` | `S − 8` | `21 0` |
| `+` | `0:42` | `S` | none |

### A test that a half-width copy would fail

The smallest number with a nonzero high half is 2³², or
`4294967296`. Call it `B`. We can make `B` by adding 1 to
`4294967295`. The low half fills with zeros and a 1 carries
into the high half, giving `1:0`.

On paper, change just the `dup` step below. Suppose it saves
`0:0` in memory and keeps `1:0` on top. What would the last
`+` leave? Now run the unmodified program on the sector.

```forth example=sector stack=8589934592
4294967295 1 + dup +
```

<details>
<summary>Compare the two copies</summary>

| After | Full copy | Faulty copy |
|---|---|---|
| `4294967295 1 +` | `1:0` | `1:0` |
| `dup` | `1:0 1:0` | `0:0 1:0` |
| `+` | `2:0` | `1:0` |

Two copies of `B` give **`stack 8589934592`**. Losing the high
half of one copy would give `stack 4294967296`.

</details>

### Where the copy goes

Which instruction saves the high half? In `boot/sector.s` the
code for `dup` has the label `dpush`. Here are its four instructions
from the [sector listing](boot.md#what-can-one-sector-do).
The first column gives the address. Each pair of digits in the
middle is one byte. Both use hexadecimal, or base 16, with `A`
through `F` for 10 through 15. Read `mov destination, source`
as “copy the source into the destination.”

```text
7D4D  83 EE 08  sub esi,8
7D50  89 06     mov [esi],eax
7D52  89 56 04  mov [esi+4],edx
7D55  EB 65     jmp done
```

The stack grows toward lower addresses. Subtracting eight from
`esi` makes room for one cell. The store from `edx` saves the
high half at `[esi+4]`. Back in `21 dup +`, the two stores
put 21 at `S − 8` and 0 at `S − 4`. That's the same value we
still have in `edx:eax` as `0:21`.

The last instruction jumps to `done`, where the processor returns
to the caller. The word `+` adds the two low halves, then adds
the high halves **with the carry**. It reads the sum back from
memory into the registers, advancing `esi` by four bytes each
time. For `21 dup +` that puts `esi` back at `S` with just 42
on the stack.

## Keep a value in memory

The processor just saved a cell in memory and fetched it again.
Can we do that from Forth? The word `state`
gives the address of the first of six cells the sector sets up
at `0x08059000` (`0x` means hexadecimal). The data stack grows
downward from there. In this short sector exercise we can use
a spot 400 bytes **above** that address. Call it `A`.

| Word | Stack effect | What happens in memory |
|---|---|---|
| `!` (store) | `( value addr -- )` | Write all eight bytes at the address |
| `@` (fetch) | `( addr -- value )` | Read all eight bytes there |

Predict the stack after the first line.

```forth example=sector stack=42
21 state 400 + !
state 400 + @ dup +
```

Before `!` the stack holds `21 A`, **address on top**. The store
takes both, leaving the stack empty. The second line computes `A`
again. The fetch replaces it with `21`, so `dup +` gives 42.

Soon we'll want to read the letters of `dup`. Each takes one
byte. Use `@` to fetch the `d` and we get seven more bytes too.
The sector has `c!`, which takes the same inputs as `!` and
stores only the low byte. Can we use it to build the missing
word `c@` to read one?

## Add an instruction one byte at a time

The first two definitions in `boot/primitives.fth` give us a way
to write machine code. A **primitive** is a word we implement
directly in the processor's instructions.

In `: twice dup + ;` the colon reads a name. Then the sector
writes calls to `dup` and `+` for later. We call that **compiling**.
What if we want to supply the instruction bytes ourselves?

The word `state` gives us the address of a cell called `STATE`.
It holds 1 while we compile and 0 while we run words as we read them.

```forth excerpt=boot/primitives.fth lines=3-4
: code: : 0 state ! ;
: c, state 16 + @ c! state 16 + dup @ 1 + swap ! ;
```

The first colon reads the name `code:`. The sector compiles a
call to the second colon, just as it compiled a call to `dup` in
`twice`. When we run `code: c@`, that call reads `c@`, creates its
entry and switches to compiling. Then `0 state !` switches back
to running words as we read them.
Now `c,` can write each instruction byte. The cell at `state 16 +`
holds `HERE`, the address of the next free byte. The first part
of `c,` stores one byte there. The rest adds one to `HERE`.

```forth excerpt=boot/primitives.fth lines=10-13
code: c@
15 c, 182 c, 0 c,          \ movzx eax, byte ptr [eax]
153 c,                     \ cdq
194 c, 4 c, 0 c,           \ ret 4
```

Read the decimal bytes before each `\`. The rest of the line is a
comment. The first instruction replaces the address in `eax` with
the byte it points to, filling the rest of the register with zeros.
The second copies the sign bit of `eax` into every bit of `edx`.
Why is that safe? The largest byte is 255, so that sign bit is
always zero. All 64 bits of our answer are accounted for.

The last instruction, `ret 4`, returns to the caller. It's the
same instruction `dup` reaches at `done`. Why the 4?

## A return address has a high half too

The processor needs to know where to resume after a call. A
`call` instruction puts the address of the following instruction
on a separate **return stack**. The register `esp` points to its
top. This stack grows down from `0x30000`, where the sector
starts building new definitions upward.

We also want to keep data cells on this stack. To give return
addresses the same size, the caller pushes four zero bytes before
calling a Forth word. The `call` adds the four-byte return address,
completing the cell. The word's `ret 4` takes that address and
discards **four more bytes**, the zero high half. So `ret 4`
consumes exactly one cell.

Two more primitives in `boot/primitives.fth` let us save a number
across a call. The word `>r` moves a cell from the data stack to
the return stack. The word `r>` moves one back.

Suppose our word starts with 21 on the data stack, runs `>r r>`
and returns. Let `R` be the address where our
caller resumes. Each inner call saves a temporary address inside
our word, `T` after the call to `>r` and `U` after the call to `r>`.

To resume at `T`, the word `>r` needs `T` on top of the return
stack when it runs `ret 4`. It sets `T` aside in registers,
pushes 21 and puts `T` back. Its `ret 4` takes `T`, leaving
21 on top.

Read each stack with the top on the right. Bold marks the saved
value. A dash means no cells from this trace. Stop when the call
to `r>` saves `U`. How can `r>` reach 21 and still return to `U`?
Sketch both stacks just before its `ret 4`. On screen you can
choose **Step through** and pause at the fifth row.

<div class="stack-trace">

| After | Data stack | Return stack |
|---|---|---|
| Our word starts | **`21`** | `R` |
| The call to `>r` saves `T` | **`21`** | `R` `T` |
| `>r` moves 21 under `T` | — | `R` **`21`** `T` |
| `>r` returns to `T` | — | `R` **`21`** |
| The call to `r>` saves `U` | — | `R` **`21`** `U` |
| Just before `r>` returns | **`21`** | `R` `U` |
| `r>` returns to `U` | **`21`** | `R` |
| Our word returns to `R` | **`21`** | — |

</div>

The word `r>` sets `U` aside, moves 21 to the data stack and puts
`U` back. Its `ret 4` leaves `R` on top. Skip `r>` and our word's
final `ret 4` tries to run code at address 21.

## Try the extended dictionary

The sector starts with eleven words. `boot/primitives.fth` and
`boot/reader.fth` give us all 21 the library needs. Let's use
one of the new words to check our earlier result with 2³².

The word `/` divides the second value by the top one as
unsigned numbers and drops the remainder.
Which two values will be on the stack just before the division?

```forth example=primitives stack=3
4294967295 1 + dup + 4294967296 + 4294967296 /
```

Save this as `copies.fth`. Use `primitives` to put those two
source files ahead of yours on the disk.

```sh
python3 boot/lesson.py primitives copies.fth
```

Just before `/` we have `12884901888 4294967296`. The first
number is three times 2³². The second is 2³². Expect `stack 3`.

We found the first instruction of `dup` at `0x7D4D` by reading
the listing. The sector has to [find it by name](reader.md).
