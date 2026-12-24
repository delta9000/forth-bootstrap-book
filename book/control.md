# Branches and the outer interpreter

The library makes a **branch** by returning partway through
a word. The interpreter runs `if,` on the first line below.
The value that decides where to go arrives on the second.
How can that work?

Predict the two letters. Each call to `choose` takes one cell, the
**flag**. A nonzero flag selects 72 (`H`) and zero selects 105 (`i`).
The paths meet at `then,`. The commas belong to the names.
The word `emit` pops a cell and prints its low byte. The word `nl`
pushes a newline.

```forth example=library status=0 output=Hi\n
: choose if, 72 else, 105 then, ;
1 choose emit 0 choose emit nl emit
```

Save this as `choose.fth` and run `python3 boot/lesson.py run choose.fth`.
You should see `Hi` and a newline. Swap the two flags and run it
again. The same definition now prints `iH`.

## Building both paths

On the first line, `if,` **writes a call** to `0branch`. On the
second line, `0branch` **reads the flag** each time `choose` runs.
Each call replaces the flag with one character and leaves the cells
below it alone.

The words `if,`, `else,` and `then,` are immediate. They run while
we define `choose` and build both paths. Each branch needs a place
to go. The first problem is that `if,` hasn't seen the second path yet.

Let B be the address of the first instruction in `choose`. The
library's [own interpreter](#who-reads-the-next-token) has taken
over from the sector, so each number compiles to the same
[18-byte push](library.md#the-bytes-of-half) we saw in `half`.
Follow `here` down the table as the interpreter writes the body.

| Input | Bytes from B | What runs later |
|---|---:|---|
| `if,` | 0–6 | Call `0branch` |
| | 7–14 | Target cell holding B+48, filled by `else,` |
| `72` | 15–32 | Push 72 |
| `else,` | 33–39 | Call `branch` |
| | 40–47 | Target cell holding B+66, filled by `then,` |
| `105` | 48–65 | Push 105 |
| `;` | 66–68 | Return |

The trick is to save **where to write the address**. This is a
**fixup**. The word `if,` reserves eight bytes after its call and
leaves B+7 on the data stack. When `else,` reaches the start of
the second path, it writes B+48 into that cell.

<details>
<summary>Follow both fixups on the data stack</summary>

Compiling `72` leaves B+7 on the stack. Then `else,` writes a call
to `branch` to skip over the second path and reserves another cell
at B+40. Only now does `here` point to the start of the second path,
B+48. So `else,` stores B+48 at B+7 and leaves B+40 on the stack.

Why is there no row for `then,`? Compiling `105` has already
advanced `here` to B+66. The word `then,` stores B+66 at
B+40 without advancing `here`. Both paths now lead to the return.

You can read the first target out of the compiled word. Try
this in `choose.fth`.

```forth example=library status=48
: choose if, 72 else, 105 then, ;
' choose 7 + @ ' choose - die
```

Tick gives us B. Fetch the address at B+7 and subtract B.
The status should be 48. Replace `7` with `40` to check
the other cell. Expect 66.

</details>

## Taking one path

Follow `1 choose` in the table. We've pushed 72 and called `branch`.
Its return address, B+40, points to data. Like
[`execute`](library.md#where-should-execute-return), `branch` can
put a different address on the return stack. Where must it return
to skip the push of 105?

On paper, fill the gap in `: branch ___ ;` with three words.
Your definition should still work if the second path grows longer.

<details>
<summary>Hint about the target cell</summary>

`@` fetches a cell, but it needs the cell's address on the data
stack. Which word gets B+40 there? Which word puts the result
where `ret 4` will take it?

</details>

<details>
<summary>Check your three words</summary>

The library uses `: branch r> @ >r ;`. First `r>` puts B+40 above
72 on the data stack. Then `@` replaces B+40 with B+66, and `>r`
moves B+66 to the return stack. Omitting `@` would send the
processor back to B+40 to run the target cell as code.

</details>

Now trace the first call in `choose`. The return address of
`0branch`, B+7, gives us both possible destinations.

- For `1 choose`, step over the eight-byte cell to B+15. Push 72,
  then use `branch` to skip the other push.
- For `0 choose`, fetch the address stored in the cell. That takes
  us straight to B+48 to push 105.

Both paths return at B+66. What if one path took us back to
the test?

<details>
<summary>How can 0branch pick an address without a branch of its own?</summary>

The difference between B+15 and B+48 is 33 bytes. Start at B+15
and add either 33 or zero.

The word `0=` turns the flag into a **mask**. For a zero flag it
sets all 64 bits. For any other flag it clears them all. The word
`and` works like C's bitwise `&`, so `mask & 33` keeps every bit
of 33 or clears them all.

| Flag | Mask from `0=` | Mask AND 33 | Return to | Push |
|---|---|---|---|---|
| 1 | All zeros | 0 | B+15 | 72 |
| 0 | All ones | 33 | B+48 | 105 |

What if a true result from `0=` were 1, as in a C comparison?
Then `1 & 33` would give 1. We'd return to B+16, one byte into the
instruction at B+15. With all 64 bits set, we land exactly at
B+48, the start of the push of 105.

Why does `0branch` need two copies of B+15? Start with the flag on
the data stack. After `0= r> dup @ swap 8 +` the data stack holds
`mask B+48 B+15`, top on the right. We need B+15
for both the subtraction and the addition, so `dup >r` saves a copy
on the return stack. Then `- and` subtracts B+15 from B+48 and masks
the difference. Finally `r> + >r` adds the result to the saved B+15
and puts the chosen address on the return stack.

</details>

## Add up the prices

What if one path takes us back to the test? Then we can
repeat a calculation. Let's add the first two entries in
[our price table](library.md#read-a-table).
The word `total` takes a count from 0 to 3. Stay in that range
because the table has no bounds check.

We'll need a way to copy a cell that's under another one.
[`over ( a b -- a b a )`](words.md#with-the-library) copies the second
cell from the top. For example, `7 3 over` leaves `7 3 7`.

Save this as `total.fth`. Which price will the loop fetch **first**?

```forth example=library status=15
create prices 6 , 9 , 20 ,
: total
  0 swap
  begin, dup while,
    1- swap over prices cell[] @ + swap
  repeat, drop ;
2 total die
```

Run `python3 boot/lesson.py run total.fth` and check
`echo $?`. The sum alone can't tell you the order.

At compile time `begin,` saves the address where the test will
start. Like `if,`, `while,` leaves a fixup for a branch. The word
`repeat,` writes the jump back to the test and patches the exit
to land on `drop`.

When `total` runs, `0 swap` leaves the sum and the count, with
the count on top. The test consumes a copy made by `dup`.
A zero takes us to `drop`, which removes the original count.
Otherwise the body adds a price and we go back to `dup`.

We need the index twice, once to read a price and once as the
next count. Watch which copy of 1 survives the first pass.

<div class="stack-trace">

| After | Data stack |
|---|---|
| First test | `0` `2` |
| `1-` | `0` **`1`** |
| `swap` | **`1`** `0` |
| `over` | **`1`** `0` `1` |
| `prices cell[] @` | **`1`** `0` `9` |
| `+` | **`1`** `9` |
| `swap` | `9` **`1`** |

</div>

The loop reads **9 first**. Draw the next pass from `9 1`.
Try counts 0 and 3 too. Which one never reads the table?

<details>
<summary>Check the sums and the last test</summary>

The next pass reads index 0 and leaves `15 0`. The test consumes
a copy of the zero. The final `drop` leaves 15 for `die`.
Starting with zero skips the body and gives 0. Starting with
three reads 20, 9 and 6 in that order and gives 35.

</details>

<details>
<summary>Source for branches, loops and early returns</summary>

```forth file=forth/010-lib.fth
\ ===== Control-flow combinators =====
\ Compile-time helpers that emit calls to `branch` and `0branch`, plus
\ inline 8-byte target slots, structured per traditional
\ Forth idiom (begin/until/again/while/repeat/if/else/then).
\
\ branch and 0branch, defined below, work with inline 8-byte target cells:
\ the combinators emit a 7-byte call (call,) to one of them, followed
\ immediately by an 8-byte absolute target address.  The word called takes
\ its own return address (which points at the slot) off the return stack
\ and puts back the address to go on at: the slot's contents for a jump,
\ or the address after the slot to fall through.
\
\ The slot is thus "consumed" — it does NOT remain on the return stack.
\ backward branches simply emit the back-target cell; forward branches
\ reserve a slot, return its address as a fixup, and patch it later.
\
\ slot-layout for a forward branch (e.g. if, ... then,):
\     6A 00             ; push 0
\     E8 xx xx xx xx    ; CALL rel32 -> 0branch
\     <8-byte slot>     ; initially 0, patched by then, to target HERE
\
\ Names end in `,` per Forth-asm convention ("emits code") and to keep them
\ distinct from any plain runtime `if`/`then` words.
\
\ branch ( -- )  jump to the address in the cell that follows the CALL.
\ Called from compiled code, branch finds its own return address on top of
\ the return stack, and that is the cell's address: r> takes it, @ reads
\ the target, >r leaves the target as the address branch returns to.
: branch  r> @ >r ;

\ 0branch ( flag -- )  jump to the cell's target if flag = 0; otherwise go
\ on after the cell.  It has to choose between two return addresses with
\ no branch to choose with, so it does it by arithmetic.  With
\   past = cell + 8        where execution goes on if flag is not 0
\   mask = -1 if flag = 0, else 0        which is what 0= answers
\ the address to return to is  past + (mask and (target - past)).
: 0branch
  0=                    \ mask
  r> dup @              \ mask cell target
  swap 8 +              \ mask target past
  dup >r                \ mask target past     R: past
  - and                 \ mask and (target - past)
  r> + >r ;             \ R: past, or target when flag was 0

\ branch-xt / 0branch-xt — their xts, for the combinators to compile CALLs to.
' branch  constant branch-xt
' 0branch constant 0branch-xt

\ if, ( -- fixup )  At compile time: emit `CALL 0branch` + reserved 8-byte
\ target slot.  Returns the slot's address as a fixup for `then,` or `else,`.
\ Runtime semantics: pops a flag; if flag = 0, jumps to the patched target
\ (the matching `then,`/`else,`'s HERE).  If flag is non-zero, falls through.
: if,
  0branch-xt call,
  here                         \ slot address, returned as fixup
  0 ,                    \ reserve 8 bytes (` ,` emits a cell)
;
immediate

\ then, ( fixup -- )  Patch the fixup slot to current HERE so the matching
\ if,/while,/else, jumps here when its branch is taken.
: then,
  here swap ! ;
immediate

\ else, ( fixup-if -- fixup-else )  Emit unconditional `CALL branch` + slot
\ to leap over the else-arm; patch the if-fixup to land at the start of the
\ else-arm; return the new (else-arm-end) fixup for `then,` to patch.
: else,
  branch-xt call,
  here                         \ start of new (else-end) target slot
  0 ,                    \ reserve 8 bytes
  swap                         \ ( fixup-else fixup-if )
  here swap !                  \ patch fixup-if -> just past unconditional branch
;
immediate

\ begin, ( -- back-target )  Mark the top of a loop; just records HERE.
: begin,  here ;
immediate

\ while, ( back-target -- back-target fixup )  Test flag, exit loop if false.
\ Emits `CALL 0branch` + reserved slot; returns the slot addr as the loop-exit
\ fixup, leaving back-target underneath for repeat,.
: while,
  0branch-xt call,
  here 0 , ;
immediate

\ repeat, ( back-target fixup -- )  Emit unconditional jump back to begin-target;
\ patch the loop-exit fixup to land just past it.
: repeat,
  swap branch-xt call, ,       \ unconditional `CALL branch` + back-target cell
  here swap !                  \ patch loop-exit fixup -> just-past-repeat
;
immediate

\ again, ( back-target -- )  Jump back to begin, unconditionally: a loop
\ that only exit, can leave.
: again,
  branch-xt call, , ;          \ `CALL branch` + back-target cell
immediate

\ exit, ( -- )  Compile a `ret 4`: return from the word being defined, here.
\ Every colon word is x86 code entered by call,, so a ret, anywhere in its body
\ returns to its caller.  Rule: the return stack must be as the word found
\ it, so an exit, between >r and its r> must first r> (or r> drop) what it
\ pushed.  Loops and if, keep nothing on the return stack, so they are safe.
: exit,  ret, ;
immediate

```

</details>

## Who reads the next token?

Why did the interpreter run `if,` on the spot? Look at the choice
inside the library's `interpret` loop.

`found-immediate? state @ 0= or if, execute else, call, then,`

After a successful lookup, the word's code address (xt) is on the
stack. `state @ 0=` tests whether the mode is zero. If the word
is immediate or we're in interpret mode, `execute` runs it now.
Otherwise `call,` writes a call for later.

Suppose we want to write `H` in the definition of `choose`
instead of looking up its character code, 72. Who gets to
read `H` if the loop is compiling calls for later?

<details>
<summary>Source for data addresses, deferred words and literal emission</summary>

```forth file=forth/010-lib.fth
\ ===== Defining-words: allot / create / variable =====
\ These let Forth code build variables and arbitrary data structures
\ in the dictionary. Like constant, create calls
\ the current `:` to tokenize the next input word and build a
\ dictionary header (four-byte link, zero tag, name length, name).
\ It lays down the 21-byte push body and resets STATE to 0.

\ create ( "name" -- )  Define name as a word that pushes the address of
\ the data area immediately following its body.  Caller fills the data
\ area via `,` / `c,` / `allot`.  HERE is at the start of the body when
\ push-body, runs, and the body is 21 bytes, so the data area starts at
\ HERE + 21.
: create  : here 21 + push-body, 0 state ! ;

\ variable ( "name" -- )  Define name as a word that pushes the address of
\ an 8-byte cell, initialized to 0: a create whose data area is one cell.
: variable  create 0 , ;

\ bytes, ( a u -- )  copy u bytes from a to HERE, advancing HERE.
: bytes,
  begin, dup while,
    over c@ c,  1- swap 1+ swap
  repeat,
  2drop ;

\ s, ( "tok" -- )  copy the next token's bytes to HERE: `create name s, text`
\ lays down the string "text" without a terminator or a length.
: s,  token bytes, ;

\ ===== Deferred words: defer / is =====
\ A word can only call words that already exist, but two words that call
\ each other (a statement parser and the if-statement parser inside it)
\ cannot both come first.  defer names a word now and says what it does
\ later: its body calls whatever xt sits in a cell after its code, and is
\ fills that cell once the real word exists.
\
\ A deferred word's body is 35 bytes of code, then the cell:
\   <18 bytes>   push-imm64, of the cell's address   ; edx:eax = &cell
\   <7 bytes>    call, @                             ; edx:eax = the xt
\   <7 bytes>    call, execute                       ; run it
\   C2 04 00     ret 4
\   <8 bytes>    the cell (0 until is fills it)
' @       constant fetch-xt
' execute constant execute-xt
35 constant defer-code-size

\ defer ( "name" -- )  Define name as a word that runs the xt in its cell.
: defer
  : here defer-code-size + push-imm64,           \ TOS = address of the cell
  fetch-xt call,  execute-xt call,  ret,
  0 ,  0 state ! ;

\ is ( xt "name" -- )  Make the deferred word name run xt from now on.
\ ' finds name's code; its cell sits defer-code-size bytes further on.
: is  ' defer-code-size + ! ;

\ ===== The outer interpreter =====
\ The seed's REPL knows words and unsigned decimal numbers only, and
\ compiles a number its own way.  interpret, below, is a second REPL
\ that also reads negative and hex numbers, and compiles a number as the
\ 18-byte push.  The token `interpret` after its definition hands over to it; it
\ never returns. At end of input it checks for an unfinished definition.
\ The library above it is the preamble it needs; the rest of the library,
\ and every file loaded after it, is read by interpret.
\
\ Its dispatch loop extends the sector's lookup rule:
\   read a token                            -> none left: check STATE and exit
\   find it; found, IMMEDIATE or STATE = 0  -> execute
\   found, otherwise                        -> a call to xt at HERE (call,)
\ and then, tried only after find has failed, so 1+ and - stay words:
\   a number: decimal, -decimal or $hex     -> push it, or compile-literal
\   anything else                           -> the token and "?" on stdout,
\                                              exit 2
\ Nothing of the interpreter's sits on either stack while a word runs, so an
\ interpreted >r ... r>, or a value left across tokens, behaves as under the
\ seed's REPL.

\ compile-literal ( n -- )  What a number does in compile state: lay the
\ 18 bytes that push it (push-imm64,).  A bare number, [lit] and [char]
\ all come here, so they lay the same bytes.
defer compile-literal
' push-imm64, is compile-literal

\ [char] ( "tok" -- )  IMMEDIATE, used inside : ... ;  Compile the next
\ token's first byte as a literal, so `[char] ;` compiles what 59 does.
: [char]  char compile-literal ;
immediate

```

</details>

The sector compiles `interpret` and runs it on the next line. That
call never returns. The new loop reads the rest of the library,
then the Forth that builds and starts the kernel. When the kernel
calls back, Forth runs `interpret` again to read the job.

The new loop still tries names first. It also accepts negative
decimal numbers and hex numbers prefixed with `$`.

<details>
<summary>Source for reading, recognizing numbers and dispatching words</summary>

```forth file=forth/010-lib.fth

\ unknown ( a u -- )  Report the token, "?" and a newline in
\ one write to stdout, then exit 2.
: unknown
  >r [char] ? over r@ + c!  nl over r@ + 1+ c!
  1 swap r> 2 + write drop  2 die ;

\ read-token ( -- a u )  the next token, as the seed's token reads it (its
\ address in the token buffer and its length, u = 0 at end of input, \
\ comments skipped, a 256-byte token fatal), and with ( ) comments skipped
\ too: a token that is exactly ( is dropped with everything up to the next
\ ) byte, or to the end of input.  interpret, [lit] and c{ } read through
\ it; the seed's : and the words that read one name or character (' char
\ s,) call token and do not skip ( ).
: paren?  dup 1 = if, over c@ lparen = exit, then, 0 ;        \ ( a u -- a u f )
: skip-to-paren  begin, key dup 0= swap [char] ) = or 0= while, repeat, ;
: read-token
  begin, token paren? while, 2drop skip-to-paren repeat, ;

\ ----- Numbers -----
\ digit ( c -- n )  c's value as a digit, 0..35, or 99 for any other byte.
: digit
  dup digit? if, [char] 0 - exit, then,
  dup alpha-lower? if, 87 - exit, then,
  dup alpha-upper? if, 55 - exit, then,
  drop 99 ;

\ advance ( a u -- a+1 u-1 )  step past the first byte.
: advance  1- swap 1+ swap ;

\ >digits ( a u base -- n true | false )  a non-empty run of digits below
\ base.  The accumulator wraps silently, as the seed's number does.
variable np-base
: >digits
  np-base !
  dup 0= if, 2drop 0 exit, then,
  0 >r
  begin, dup while,
    over c@ digit dup np-base @ < 0= if, r> drop drop 2drop 0 exit, then,
    r> np-base @ * + >r
    advance
  repeat,
  2drop r> true ;

\ number? ( a u -- n true | false )  decimal digits, - and decimal digits, or
\ $ and hex digits (either case).  Nothing else: no 0x, no -$, no 'c'.
: number?
  dup if, over c@ [char] $ = if, advance 16 >digits exit, then, then,
  dup if, over c@ [char] - = if,
    advance 10 >digits dup if, swap 0 swap - swap then, exit,
  then, then,
  10 >digits ;

\ [lit] ( "n" -- n | )  IMMEDIATE.  The next token as an unsigned decimal
\ number: pushed when interpreting, compiled as a literal in a definition.
\ Any other token (-5, $41, dup, the end of input) is fatal, as
\ an unknown word is.  Use [lit] to force a decimal literal even when a
\ word has the same name. Bare numbers go through find first.
: [lit]
  read-token 2dup 10 >digits if, nip nip state @ if, compile-literal then, exit, then,
  unknown ;
immediate

\ found-immediate? ( -- f )  the IMMEDIATE bit of the entry find just hit.
\ find leaves the tag address in LAST_FOUND, the cell after HERE.
: found-immediate?  latest 16 + @ c@ 1 and ;

\ file-key supplies a newline between files, so a definition can continue
\ in the including file. Only the end of the whole input requires STATE = 0.
create missing-semicolon  s, missing bl c, char ; c, nl c,
here missing-semicolon - constant missing-length
: end-input
  state @ if, 1 missing-semicolon missing-length write drop 2 die then,
  bye ;

\ interpret ( -- )  The loop.  execute stays in this word's own body: a word
\ run from a helper that returned would find the helper's return address
\ on top of the return stack, and an interpreted >r or r> would take it.
: interpret
  begin,
    read-token  dup 0= if, end-input then,
    2dup find
    dup if,
      nip nip
      found-immediate? state @ 0= or if, execute else, call, then,
    else,
      drop 2dup number? if,
        nip nip state @ if, compile-literal then,
      else,
        unknown
      then,
    then,
  again, ;
interpret

```

</details>

## Give the compiler a new word

Replace `72` with `glyph, H`. Inside `glyph,` the word `char`
reads the next token and pushes its first byte. Then
`compile-literal` writes the code to push that value later.

Who reads `H` in this first attempt? Save the job as `glyph.fth`
and run `python3 boot/lesson.py run glyph.fth`.

```forth example=library status=2 output=H?\n
: glyph, char compile-literal ;
: choose if, glyph, H else, glyph, i then, ;
1 choose emit 0 choose emit nl emit
```

The job prints `H?` and exits with status 2 before either call to
`choose`. While compiling `choose`, the interpreter treats `glyph,`
as an ordinary word. It writes a call for later, so `char` hasn't
run. The interpreter reads `H` itself and can't find a word by
that name.

The library word `immediate` marks the newest definition so
it runs during compilation. Where on the first line would you
put it to let `glyph,` read `H` first?

<details>
<summary>Hint about the semicolon</summary>

On which side of `;` will the interpreter run `immediate`
instead of compiling a call to it?

</details>

<details>
<summary>Check the fix and follow the first letter</summary>

```forth example=library status=0 output=Hi\n
: glyph, char compile-literal ; immediate
: choose if, glyph, H else, glyph, i then, ;
1 choose emit 0 choose emit nl emit
```

Run the revised job to get `Hi` and a newline. After `;` we're back
in interpret mode, so `immediate` runs and sets bit 0 in the tag of
`glyph,`. When the interpreter meets `glyph,` inside `choose`, that
bit makes it run `glyph,` at once.

Now `char` consumes `H` and pushes 72. Then `compile-literal` writes
the same 18-byte push of 72 at B+15. The interpreter picks up at
`else,`.

</details>

The library calls this word `[char]`. In `choose`, `[char] H`, `72`,
`$48` and `[lit] 72` all compile the same literal. Why keep `[lit]`?
It reads unsigned decimal digits even if a word is named `72`.

## Where the bytes go

`emit` borrows the byte at `here` for output and leaves `HERE` alone.
To put `Hi` in the dictionary, write `c{ 48 69 }`.
The library reads pairs of hexadecimal digits and passes each byte
to `c,`, advancing `HERE`. The C compiler will use the same reader
to write bytes into a new program.

<details>
<summary>Source for output, byte comparison and hexadecimal input</summary>

```forth file=forth/010-lib.fth
\ ===== The rest of the library =====
\ The interpreter needs none of these words, so they come after the
\ hand-over.

\ emit ( c -- )  write the byte c to stdout.  The byte needs an address to
\ be written from; the free byte at HERE serves.
: emit  here c!  1 here 1 write drop ;

\ ----- File syscalls (see the syscall wrappers above) -----
\ open  ( path flags mode -- fd )    SYS_open=5
: open   0 0 0 5 syscall6 ;

\ read  ( fd buf count -- n )        SYS_read=3
: read   0 0 0 3 syscall6 ;

\ close ( fd -- err )                SYS_close=6
\ Pads 5 zero args + syscall #.
: close  0 0 0 0 0 6 syscall6 ;

\ ----- Character classification -----
\ alpha? ( c -- flag )  true if c is alphabetic
: alpha?  dup alpha-lower? swap alpha-upper? or ;

\ space? ( c -- flag )  true if c is ' '|tab|LF|CR
: space?  dup 32 - 0= over 9 - 0= or
          over 10 - 0= or  swap 13 - 0= or ;

\ ----- Comparisons -----
\ <= ( a b -- f )  not (a > b).
: <=  > 0= ;

\ >= ( a b -- f )  not (a < b).
: >=  < 0= ;

\ ----- Stack shuffles -----
\ rot ( a b c -- b c a )  rotate third-from-top to top.
: rot   >r swap r> swap ;

\ ----- Memory update helpers -----
\ +! ( n addr -- )  add n to the cell at addr.
: +!  swap over @ + swap ! ;

\ -! ( n addr -- )  subtract n from the cell at addr.
: -!  swap over @ swap - swap ! ;

\ ----- Control flow -----
\ until, ( back-target -- )  Pop a flag; jump back to begin, while it is 0.
\ A post-test loop: begin, BODY until, runs BODY at least once.
: until,
  0branch-xt call, , ;         \ `CALL 0branch` + back-target cell
immediate

\ ----- HERE -----
\ allot ( n -- )  Bump HERE by n bytes (no initialization).
\ Used after `create` to grow an array, or stand-alone for scratch buffers.
: allot  here-addr @ + here-addr ! ;

\ ===== bytes-eq =====
\ bytes-eq ( a1 a2 u -- f )  -1 if first u bytes at a1 match those at a2; 0 else.
\ Used by symbol-table name comparison and keyword recognition in the C
\ compiler.  Stops at the first mismatch: exit, returns 0 from inside the
\ loop, after r> drop has taken the parked count off the return stack.
: bytes-eq
  begin,
    dup 0 >
  while,
    >r                                           ( a1 a2  R: u )
    over c@ over c@ <> if,                       ( a1 a2 )
      r> drop 2drop 0 exit,                      \ mismatch: answer 0
    then,
    1+ swap 1+ swap                              ( a1+1 a2+1 )
    r> 1-                                        ( a1+1 a2+1 u-1 )
  repeat,
  drop 2drop true ;                              \ all u bytes matched

\ ===== Bytes in hex: c{ ... } =====
\ c{ hh ... }  lay bytes spelt in hex, as objdump and the Intel manual spell
\ them: `c{ 48 89 f8 }` lays what `72 c, 137 c, 248 c,` lays, now when
\ interpreting and as compiled code inside a definition.  A token between
\ the braces is an even number of hex digits, so `4889f8` is the same
\ bytes; \ and ( ) comments may sit between them, so a long string can
\ take one instruction per line.  Any other token, or the end of input
\ before }, is fatal as an unknown word is (the token and "?", exit 2).
\ cc/030-cc-io.fth's x{ is the same reader with cc-emit-byte as the sink.

\ hex-digit ( c -- n )  c's value as a hex digit, or 256 if it is not one.
: hex-digit  digit dup 15 > if, drop 256 then, ;

\ hex-byte ( a -- n )  the byte spelt by the two digits at a; above 255 if
\ either is not a hex digit.
: hex-byte  dup c@ hex-digit 16 *  swap 1+ c@ hex-digit + ;

\ hex-check ( a u -- a u )  fatal unless a u is an even run of hex digits.
: hex-check
  dup 1 and if, unknown then,
  2dup begin, dup while,
    over hex-byte 255 > if, 2drop unknown then,
    advance advance
  repeat, 2drop ;

\ hex-lay ( sink n -- sink )  give byte n to sink: interpreting, now;
\ compiling, as `n sink` would compile (a literal, then a call to sink).
: hex-lay  state @ if, compile-literal dup call, else, over execute then, ;

\ hex-bytes ( sink a u -- sink )  hex-lay each byte the digits spell.
: hex-bytes
  begin, dup while,
    >r dup >r hex-byte hex-lay r> 2 + r> 2 -
  repeat, 2drop ;

\ hex{ ( sink "hh ... }" -- )  read hex tokens up to }, laying each byte.
: hex{
  begin,
    read-token  dup 0= if, unknown then,
    over c@ [char] } = over 1 = and if, 2drop drop exit, then,
    hex-check hex-bytes
  again, ;

' c, constant c,-xt
: c{  c,-xt hex{ ; immediate

```

</details>

## Crossing a file boundary

We'll try a faster `if,` in `choose.fth`. Its definition lives in
another file. How can Forth read that file and then pick up where
it left off in `choose.fth`?

Before the kernel starts, [`key`](reader.md#let-a-word-read-the-next-name)
reads from memory. Can we change where it gets the bytes and
keep `token` as it is?

The library's `file-key` knows how to read a file and return to the
previous one. Defining another `key` would leave the call inside
`token` pointing to its original address. The library uses `native!`
to write a five-byte jump to `file-key` at that address. The
original body has room, and all callers enter at its first byte.

<details>
<summary>Source for redirecting a word and obtaining memory</summary>

```forth file=forth/010-lib.fth
\ ===== Patching a word, memory, input by file name =====
\ Descriptor 0 is the boot disk's command stream.
\ The kernel resumes the library with a file in argument 1.
\     /seed-forth /boot/start.fth [JOB ARG ...]
\ The first job builds kaem. Its source is in /boot/start.fth.
\ Later runs through kaem supply the next job's name
\ as argument 2.
\ Memory comes from brk because the kernel has no mmap.

\ native! ( old new -- )  Make the word whose code is at old run new's code
\ from now on, for every caller already compiled: old's first five bytes
\ become a jump to new.  forth/020-cc-arena.fth uses it for the
\ compiler's arithmetic; it is here because key needs it first.
: native!
  over 5 + -  swap                       \ rel32 first: old may be - itself
  here >r  here-addr !
  c{ e9 } ,4                             \ jmp rel32
  r> here-addr ! ;

\ ----- Memory -----
\ brk ( addr -- break )  SYS_brk=45: move the end of the program's memory
\ to addr and answer where it is now.  0 moves nothing.
: brk  0 0 0 0 0 45 syscall6 ;

\ brk-alloc ( bytes -- addr | 0 )  bytes of zeroed memory above the break,
\ or 0.  The only way to get memory outside the dictionary; there is no
\ word that gives it back.  The break moves up to the next multiple of 4096
\ past the request, and only up: the kernel answers a break below the
\ current one by zeroing all memory above it, every file included.  It
\ also lets the break go anywhere, and from 0x30000000 it keeps this
\ program's arguments and the programs that wait for it, so the break
\ stops at brk-cap.  Linux says no by answering the old break.
671088640 constant brk-cap                       \ 0x28000000
: brk-alloc
  0 brk swap over +                      ( break end )
  2dup > if, 2drop 0 exit, then,         \ the sum wrapped
  4095 + 4096 / 4096 *                   ( break new )
  dup brk-cap > if, 2drop 0 exit, then,
  dup brk <> if, drop 0 then, ;          \ the kernel did not move it

```

</details>

When should we install that jump? The library saves both code
addresses as `key-xt` and `file-key-xt`. Its last word, `start-files`,
checks `argv @` before using them.

- During boot, `boot/primitives.fth` has saved the BIOS drive
  number elsewhere and put zero in the cell for `argv`. The memory
  reader stays in place.
- When the kernel calls back, [`resume`](boot.md#what-survives-a-second-call)
  opens the job named by argument 1 and puts its file number,
  or **descriptor**, in `INPUT`. Now `argv @` points to the argument
  list. `start-files` installs the jump and calls `include-job`.
  There's no argument 2 in our exercise, so we keep reading the job.

Inside the job, `include` takes a path from the next token. It calls
`included` to save the current descriptor and switch to the new
file. At its end, `file-key` closes it, restores the saved
descriptor and supplies a line feed.

Can one file start a definition and another finish it? Yes. The
line feed ends a token. Only the end of the whole input makes the
library check whether we're still compiling. Try leaving off the
`;` in this job.

```forth example=library status=2 hex=6d697373696e67203b0a
: twice dup +
```

Save this as `unfinished.fth`. Run `python3 boot/lesson.py run unfinished.fth`.
The library prints `missing ;` and exits with status 2. The sector itself would simply halt at
the end of the text. In `sector` mode the exercise script checks
`STATE` at that halt and reports the unfinished definition.

<details>
<summary>Source for arguments, nested input and the job</summary>

```forth file=forth/010-lib.fth
\ ----- Input -----
\ input ( -- a )  the input cell, a memory pointer at boot or a file descriptor.
\ argv ( -- a )   the cell holding the address of the kernel's argv[0] slot.
: input  state 32 + ;
: argv   state 40 + ;

\ ptr@ ( a -- addr )  An i386 pointer occupies the low four bytes of
\ the cell read by @.  Use only where all eight bytes are readable,
\ as in the argument block and the dictionary headers walked by fh-index.
: ptr@  @ 4294967295 and ;

\ arg ( i -- zaddr | 0 )  The i-th argument, or 0 at the terminating slot.
: arg  4 * argv @ + ptr@ ;

\ zlen ( zaddr -- u )  length of a NUL-terminated string.
: zlen  dup begin, dup c@ while, 1+ repeat, swap - ;

\ include-fatal ( zaddr -- )  A file that cannot be read: its name, "?" and
\ a newline on stdout, then exit 2, as an unknown word ends.
: include-fatal
  dup zlen 1 rot rot write drop
  [char] ? emit  nl emit  2 die ;

\ included ( zaddr -- )  Read the file named zaddr next.  The descriptor in
\ use waits on the include stack until that file ends (file-key, below).
\ Sixteen files can wait; a seventeenth is fatal, as a file that does not
\ open is.
create include-stack 128 allot                   \ 16 cells
variable include-depth
: included
  include-depth @ 16 = if, include-fatal then,
  dup 0 0 open                           ( zaddr fd )  \ O_RDONLY
  dup 0< if, drop include-fatal then,
  nip
  input @  include-stack include-depth @ 8 * + !
  1 include-depth +!
  input ! ;

\ include ( "name" -- )  Read the file whose name is the next token.  The
\ token buffer has room for the NUL after the longest token.
: include  token over + 0 swap c!  included ;

\ file-key ( -- c )  The seed's key, with the include stack behind it: the
\ next byte of the current file, one read call per byte, so that a file
\ can be switched between any two bytes.  At the end of an included file,
\ close it, go back to the file that included it, and answer a newline:
\ the file's last token, or a \ comment on its last line, must not run on
\ into the includer's next line.  At the end of the first file, answer 0,
\ which is the end of input.
variable key-byte
: file-key
  input @ key-byte 1 read 1 = if, key-byte c@ exit, then,
  include-depth @ 0= if, 0 exit, then,
  input @ close drop
  1 include-depth -!
  include-stack include-depth @ 8 * + @ input !
  nl ;

\ The seed's token reads every byte through key's code, so sending key to
\ file-key is all it takes.
' key constant key-xt
' file-key constant file-key-xt

\ include-job ( -- )  Read the file named by the second argument.
\ With no second argument, keep reading the current file.
: include-job  2 arg dup if, included exit, then, drop ;

\ ARGV is zero while the boot sector reads from memory. A process has
\ an argument vector, so its first file can take over the same reader.
: start-files
  argv @ if, key-xt file-key-xt native! include-job then, ;
start-files
```

</details>

## Check the boundary

In `job.fth`, put `include byte.fth` on one line and `emit` on
the next. Predict the output for two versions of `byte.fth`,
one containing `72` and one containing `72 \ comment`. Neither
has a final newline.

Run `python3 boot/lesson.py run job.fth --include byte.fth`.
The option `--include` puts the file on the guest disk. The
Forth word `include` reads it.

<details>
<summary>Make and run both versions without a final newline</summary>

Run this from `forth-bootstrap/`. The guest sees the main file
as `/job.fth`. Each `--include` file keeps its last path component.
`printf '%s'` adds no newline.

```sh
(
  set -eu
  work=$(mktemp -d)
  printf 'include byte.fth\nemit\n' > "$work/job.fth"
  for body in '72' '72 \ comment'; do
    printf '%s' "$body" > "$work/byte.fth"
    python3 boot/lesson.py run "$work/job.fth" --include "$work/byte.fth" \
      > "$work/out" || {
        status=$?
        cat "$work/out"
        exit "$status"
      }
    od -An -tx1 "$work/out"
  done
)
```

</details>

<details>
<summary>Trace the last read from each file</summary>

Reading the path already [consumed its trailing newline](reader.md#let-a-word-read-the-next-name).
The next byte in the parent file is the `e` of `emit`.

Both jobs print `H` (hex `48`). In the first, the line feed from
`file-key` keeps `72` and `emit` from joining into `72emit`. In the
second, it ends the comment so `emit` survives. The data stack
persists across files.

</details>

In the last test the included file supplied a number and the
parent printed it. The included file can also supply new definitions
of `if,`, `else,` and `then,`. Keep the original two lines of
`choose.fth` handy. We'll [compile the same choice again](arena.md)
and measure how many bytes it takes.
