# Forth word reference

Read each stack with the **top at the right**.
`a b -- b a` means the word swaps the top two cells.
Everything below them stays put. Each cell holds eight bytes.

## The Linux seed

<div class="word-reference">

| Word | Stack effect | Try it on paper |
|---|---|---|
| `dup` | `a -- a a` | `7 dup` leaves `7 7`. |
| `swap` | `a b -- b a` | `7 3 swap` leaves `3 7`. |
| `drop` | `a --` | `7 3 drop` leaves `7`. |
| `+` | `a b -- sum` | `7 3 +` leaves `10`. |
| `*` | `a b -- product` | `7 3 *` leaves `21`. |
| `/` | `a b -- quotient` | Unsigned. `7 3 /` leaves `2`. |
| `0=` | `a -- flag` | `0 0=` sets every bit. Any other input gives zero. |
| `!` | `value addr --` | `7 A !` stores 7 at address A. |
| `@` | `addr -- value` | `A @` fetches that cell. |
| `>r` | `a --` | Save a cell on the return stack. |
| `r>` | `-- a` | Bring it back. |

</div>

Here A stands for a valid address. [Within a word](seed.md#a-return-address-has-a-high-half-too),
balance `>r` with `r>` before returning unless you mean to change
where the return goes.

## With the library

Run a library file with `./seed-forth forth/010-lib.fth job.fth`.
If you [use QEMU](start.md#try-the-first-file), put `qemu-i386` first.

<div class="word-reference">

| Word | Stack effect | Try it on paper |
|---|---|---|
| `over` | `a b -- a b a` | `7 3 over` leaves `7 3 7`. |
| `2drop` | `a b --` | `7 3 1 2drop` leaves `7`. |
| `1-` | `n -- n-1` | `3 1-` leaves `2`. |
| `1+` | `n -- n+1` | `3 1+` leaves `4`. |
| `-` | `a b -- a-b` | `7 3 -` leaves `4`. |
| `>` | `a b -- flag` | `7 3 >` gives a true flag. |
| `,` | `a --` | Store one cell at `here` and advance eight bytes. |
| `cell[]` | `index base -- addr` | `2 1000 cell[]` leaves `1016`. |
| `die` | `status --` | `7 die` exits with status 7. |

</div>

## Read a definition

- [`: twice dup + ;`](seed.md#give-the-work-a-name) defines `twice`.
  `7 twice` leaves 14.
- [`create prices 6 , 9 ,`](library.md#read-a-table) puts two cells
  in the dictionary. `1 prices cell[] @` fetches 9.
- [`if, … else, … then,`](control.md#building-both-paths) compiles
  a choice. At run time the test takes a flag. Nonzero selects
  the first path, zero the second.
- [`begin, … while, … repeat,`](control.md#add-up-the-prices) compiles
  a loop. The part before `while,` produces a flag. The test consumes
  it. Zero leaves the loop. Otherwise the body runs and we test again.
- [`' twice execute`](library.md#where-should-execute-return) looks up
  `twice` and runs it. With 7 on the stack it leaves 14.

Spaces matter. In `if,` the comma belongs to the name. In `6 ,`
the comma is a word on its own.
