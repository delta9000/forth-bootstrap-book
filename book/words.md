# Forth word reference

Read each stack with the **top at the right**.
`a b -- b a` means the word swaps the top two cells.
Everything below them stays put. Each cell holds eight bytes.

## In the boot sector

Use `python3 boot/lesson.py sector job.fth` from
[`forth-bootstrap/`](start.md#try-the-first-file) to see the
final stack. For the memory examples in these first two
sections, use [`state 400 +`](seed.md#keep-a-value-in-memory)
where you see `A`. For example, `7 state 400 + ! state 400 + @`
leaves 7.

<div class="word-reference">

| Word | Stack effect | Try it on paper |
|---|---|---|
| `dup` | `a -- a a` | `7 dup` leaves `7 7`. |
| `swap` | `a b -- b a` | `7 3 swap` leaves `3 7`. |
| `drop` | `a --` | `7 3 drop` leaves `7`. |
| `+` | `a b -- sum` | `7 3 +` leaves `10`. |
| `nand` | `a b -- result` | Invert each bit of the bitwise AND. `0 0 nand` sets all bits. |
| `!` | `value addr --` | `7 A !` stores 7 at address A. |
| `@` | `addr -- value` | `A @` fetches that cell. |
| `c!` | `value addr --` | `257 A c!` writes one byte with value 1. |
| `state` | `-- addr` | `state @` reads the mode, 0 for interpret and 1 for compile. |
| `:` | `--` | Read a name and start compiling a word. |
| `;` | `--` | Write a return and resume interpretation. |

</div>

## After the first two files

Use `python3 boot/lesson.py primitives job.fth`. The sector
reads `boot/primitives.fth` and `boot/reader.fth` first.

<div class="word-reference">

| Word | Stack effect | Try it on paper |
|---|---|---|
| `*` | `a b -- product` | `7 3 *` leaves `21`. |
| `/` | `a b -- quotient` | Unsigned. `7 3 /` leaves `2`. |
| `0=` | `a -- flag` | `0 0=` sets every bit. Any other input gives zero. |
| `c@` | `addr -- byte` | `A c@` reads a single byte. |
| `>r` | `a --` | Save a cell on the return stack. |
| `r>` | `-- a` | Bring it back. |
| `key` | `-- byte` | Read the next byte or zero at the end. |
| `token` | `-- addr length` | `token dup` leaves the buffer address and 3. |
| `find` | `addr length -- xt` | Return a code address, or zero for a miss. |

</div>

[Within a word](seed.md#a-return-address-has-a-high-half-too),
balance `>r` with `r>` before returning unless you mean to change
where the return goes. The word `syscall6` is also defined now.
Wait until the kernel runs before calling it.

## With the library

Use `python3 boot/lesson.py run job.fth` to boot through the
kernel and run a job. Check its status with `echo $?`. This time
we need `die` to see the result. The job `: twice dup + ; 7 twice`
ends with status 0. Add `die` at the end and we get 14.
[`syscall6`](reader.md#crossing-into-the-kernel) takes six
arguments followed by the call number.

<div class="word-reference">

| Word | Stack effect | Try it on paper |
|---|---|---|
| `over` | `a b -- a b a` | `7 3 over` leaves `7 3 7`. |
| `2drop` | `a b --` | `7 3 1 2drop` leaves `7`. |
| `1-` | `n -- n-1` | `3 1-` leaves `2`. |
| `1+` | `n -- n+1` | `3 1+` leaves `4`. |
| `-` | `a b -- a-b` | `7 3 -` leaves `4`. |
| `0<` | `n -- flag` | `0 1 - 0<` is true. The subtraction set the sign bit. |
| `<>` | `a b -- flag` | `98 98 <>` is false. The counts are equal. |
| `>` | `a b -- flag` | `7 3 >` is true. Use signed values less than 2⁶³ apart. |
| `ptr@` | `addr -- u` | Read eight bytes like `@` and keep the low four. |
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
- `: twice dup + ; 7` [`' twice execute`](library.md#where-should-execute-return)
  defines `twice`, looks it up and runs it on 7, leaving 14.
  Define it in the same job. A failed lookup gives zero,
  which is unsafe to pass to `execute`.

Spaces matter. In `if,` the comma belongs to the name. In `6 ,`
the comma is a word on its own.
