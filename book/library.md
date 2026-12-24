# Writing a word into the dictionary

**Tick** (`'`) reads a name and finds its code. Its whole body
is `token find`. Its partner, `execute`, runs the word at the
address tick found.

Try them on a word called `half`. The line `21 constant half`
defines it to push 21. Stop just before `execute` on the last
line. What's on the stack?

```forth example=library status=42
: twice dup + ;
21 constant half
' half execute twice die
```

Save this as `half.fth` and run `python3 boot/lesson.py run half.fth`.
The library is already in memory. We define `twice` again because
this job starts with a fresh boot. The word `die` ends the job with the
top cell as its status. Check it with `echo $?`.

<details>
<summary>Trace the last line from the quote to the exit</summary>

Just before `execute`, we have the **address** of `half` on the
stack. Only when `execute` runs `half` do we get 21. Then `twice`
doubles it and `die` supplies the five zeros and the exit call
number for `syscall6`. Expect silence and status **42**.

</details>

An [execution token](reader.md#let-a-word-read-the-next-name)
(`xt`) points to code. The name in the buffer can change and we
can still call the code.

Tick has a two-word body, `: ' token find ;`. Could we replace
`' half` with `token half find`? Think back to the
[two files that read `hello`](compiler-loop.md#what-the-loop-must-leave-alone).
Try this substitution on paper only. Which four bytes will `find`
see in each case?

<details>
<summary>Check the spelling in the buffer</summary>

Either way, `token` leaves `TIB 4`. Inside tick the compiled call
to `find` runs while those four bytes still spell `half`.

At the top level the interpreter reads `find` into that buffer
before it calls `find`. Both names have four letters. Now the
same `TIB 4` makes `find` look up **itself**. Following that
with `execute` would call `find` with its two arguments missing.

</details>

## Where should execute return?

Keep `' half` in the file. At the start of `execute` we have two
addresses.

- The data stack holds `xt`, the address of the first instruction in `half`.
- The return stack holds `R`, where the interpreter resumes to
  read the next word, `twice`.

Work backward. The `ret 4` at the end of `execute` must start
`half`. The `ret 4` at the end of `half` must resume the interpreter.
Each takes one cell. Draw both stacks just before `execute` returns.
What single word fills the gap in `: execute ___ ;`?

<details>
<summary>Hint about the two stacks</summary>

Try leaving the gap empty. The first return takes `R` straight away,
leaving `twice` to double the address of `half`. Which cell should
come off first? Recall how we [saved 21 across a call](seed.md#a-return-address-has-a-high-half-too).

</details>

<details>
<summary>Fill the gap and follow both returns</summary>

We need **`xt` above `R`** on the return stack. That gives us
`: execute >r ;`. As before, the call to `>r` saves a temporary
address `T`. Here `T` points to the `ret 4` at the end of `execute`.

Follow the bold cell, `xt`. The top of each stack is on the right.
A dash means no cells from this trace.

<div class="stack-trace">

| After | Data stack | Return stack |
|---|---|---|
| `execute` starts | **`xt`** | `R` |
| The call to `>r` saves `T` | **`xt`** | `R` `T` |
| `>r` moves `xt` under `T` | — | `R` **`xt`** `T` |
| `>r` returns to `T` | — | `R` **`xt`** |
| `execute` returns to `xt` and starts `half` | — | `R` |
| `half` pushes 21 | `21` | `R` |
| `half` returns to `R` | `21` | — |

</div>

If you follow `interpret` in the source, you'll see one earlier
`execute`. It takes the address of the word you typed (`execute`
itself). That leaves `xt` and `R` where the first row shows them.

</details>

The order of the two returns matters. The first takes the address
of `half`. The second takes the interpreter's address, with 21 now
ready for `twice`. This depends on a successful lookup. Tick gives
zero for a missing name, and `execute` would jump to address zero.

Rewrite the last line of `half.fth` so that `half` runs by name
and `execute` runs `twice`. Before you try it, predict what's on
each stack as `twice` starts.

<details>
<summary>Check the line and both stacks</summary>

Use `half ' twice execute die`. Now `xt` is the code address of
`twice`. At the start of `execute` the data stack holds `21 xt`.
Only `xt` moves above `R`. The return from `execute` takes
`xt`, so `twice` starts with `21` on the data stack and `R` on the
return stack. It doubles 21 and returns to `R`. The interpreter
reads `die`, and the exit status is still 42.

</details>

## Where the next byte goes

How did `constant` put 21 in the body of `half`? The instruction
that loads 21 into `eax` starts with hex `B8`, or 184 in decimal.
Follow that byte into the dictionary.

Think of `HERE` as a C pointer `unsigned char *p` to the first free
dictionary byte. Then `here-addr` gives us `&p` and `here` runs
`here-addr @` to fetch `p`.

The library gives [`c,`](seed.md#add-an-instruction-one-byte-at-a-time)
a shorter definition. Trace `184 c,` through
`: c, here c! here 1 + here-addr ! ;`. As in `*p++ = 184`, we
write a byte and advance the pointer.
Here `c!` writes hex `B8` at `p` and `!` stores `p + 1` in `HERE`.

<details>
<summary>Find the pointer in the shared page</summary>

`STATE`, `LATEST` and `HERE` occupy cells 0, 1 and 2. So
`2 state cell[]` gives the same address as `here-addr`.
The word `cell[]` runs `swap 8 * +` to add eight bytes per
cell to the base address, giving `state 16 +`.

</details>

<details>
<summary>Source for the cursor and the two writers</summary>

```forth file=forth/010-lib.fth
\ forth/010-lib.fth — the library built before the kernel starts.
\ The sector, primitives.fth and reader.fth supply these 21 words.
\   dup drop swap >r r>   @ ! c@ c!   + nand 0= * /
\   key token find   syscall6   state : ;
\ The standalone i386 program described in the appendix supplies
\ the same words before loading this library.
\
\ The processor runs in 32-bit mode. Forth cells are
\ 8 bytes. See forth/CONTRACT.md for this file. The top
\ of the data stack is the register pair edx:eax (eax the low half), esi
\ is the data-stack pointer, and a call pushes a zero before its return
\ address, so that a return address is a cell as well.  The last section
\ gets memory from brk and reads input from files named on the command
\ line.
\
\ Conventions:
\   - Until interpret takes over, the sector reads this file.
\     The sector and the standalone program both understand words,
\     unsigned decimal numbers and \ comments.
\     So there are no ( ) comments, negative or hex numbers above the
\     hand-over.  Characters use char / [char], so no ASCII code needs a
\     comment to explain it.
\   - No seed address is typed in: the sysvar cells are found from the
\     seed's state word, and its words' xts with ' (tick).

\ cell[] ( i arr -- addr )  Address of cell i of an array of 8-byte cells —
\ how every parallel-array table (macros, symbols, ...) is indexed.
: cell[]  swap 8 * + ;

\ ===== Words the seed leaves to the library =====
\ Each of these was machine code in an earlier seed and needs none.

\ The seed's sysvars are consecutive 8-byte cells: STATE, LATEST, HERE,
\ LAST_FOUND, INPUT, ARGV.  state pushes the address of the first; the
\ others follow.  (input and argv are named in the last section.)
\ latest ( -- a )     the cell holding the newest dictionary header's address.
\ here-addr ( -- a )  the cell holding HERE, the first free byte.
: latest     state 8 + ;
: here-addr  state 16 + ;

\ here ( -- addr )  the value of HERE: where the next byte laid down goes.
: here  here-addr @ ;

\ , ( v -- )  store the 8-byte cell v at HERE and advance HERE past it.
: ,  here !  here 8 + here-addr ! ;

\ c, ( b -- )  store low byte of TOS at HERE and advance HERE by 1.
\ This is the workhorse for any code-emission vocabulary built in Forth.
: c,  here c!  here 1 + here-addr ! ;

```

</details>

<details>
<summary>Source for execution, stack operations and subtraction</summary>

```forth file=forth/010-lib.fth
\ execute ( xt -- )  run the word whose code starts at xt.  A colon word
\ is machine code that ends in ret 4, and the return stack is the x86 stack:
\ >r puts xt on it, and this word's own ret 4 then "returns" into xt.  When
\ xt's word returns, it returns to whoever called execute.
: execute  >r ;

\ r@ ( -- n ; R: n -- n )  copy the top of the caller's return stack.
\ Inside r@ the top of the return stack is r@'s own return address, so
\ that comes off first and goes back last.
: r@  r> r> dup >r swap >r ;

\ ' ( "name" -- xt | 0 )  read the next token and look it up.
: '  token find ;

\ ----- bool / bitwise helpers built on nand -----
\ All derived because nand is the only logical primitive in the seed.

\ and ( a b -- a&b ) = ~~(a&b) = nand of nand-of-itself
: and  nand dup nand ;

\ or  ( a b -- a|b ) via De Morgan: ~(~a & ~b)
: or   dup nand swap dup nand nand ;

\ over ( a b -- a b a )  copy second-from-top to top.
\ Standard Forth idiom, missing from our seed primitives.
: over  >r dup r> swap ;

\ - ( a b -- a-b )  subtract via 2's complement (we have + and nand).
\ Used by classifier helpers and the local rel32 CALL encoder below.
: -  dup nand 1 + + ;

\ 1+ ( n -- n+1 )   1- ( n -- n-1 )  Step by one: the commonest arithmetic
\ in the C compiler (pointers, counters, lengths), so it gets a name.
: 1+  1 + ;
: 1-  1 - ;

```

</details>

Four bytes after `B8` tell the processor what to load. The word
`,4` writes them low byte first. So `184 c, 21 ,4` gives us
`B8 15 00 00 00`, one complete instruction.

<details>
<summary>Follow 21 through the four-byte writer</summary>

The opening `dup c,` writes hexadecimal `15` and keeps 21 on the
stack. Dividing by 256 discards the byte just written. The quotient
is zero, so the remaining bytes are `00 00 00`.

</details>

<details>
<summary>Source for system calls, comparisons and the four-byte writer</summary>

```forth file=forth/010-lib.fth
\ ===== Linux syscall wrappers (via syscall6 primitive) =====
\ syscall6 ( a b c d e f n -- eax )  loads a..f into ebx/ecx/edx/esi/edi/ebp
\ and n into eax, runs int 0x80 and answers eax sign-extended to a cell, so
\ a failure is negative.  We pad with zeros for unused argument slots.
\
\ The kernel implements these Linux i386 system calls:
\   exit=1  read=3  write=4  open=5  close=6  brk=45

\ write ( fd buf count -- n )        SYS_write=4
: write  0 0 0 4 syscall6 ;

\ die ( n -- )  Exit with status n via SYS_exit=1.
\ Used by the C compiler's error paths instead of inlining the full syscall.
: die  0 0 0 0 0 1 syscall6 ;

\ bye ( -- )  exit with status 0.
: bye  0 die ;

\ ===== Character classification helpers =====
\ All return -1 if true, 0 if false (Forth boolean convention).
\ Approach: just hard-code the literal byte values and use 0= equality chains.
\ (char / [char] come later, in the section on immediate words, so these
\ few spell their ASCII codes in decimal.)

\ digit? ( c -- flag )  true if c is in '0'..'9' (ASCII 48..57)
\ Approach: compute (c-48)/10.  If c<48 the subtract underflows to a huge
\ unsigned, /10 is huge, 0= is 0.  If c in 48..57, (c-48)/10 = 0, 0= is -1.
\ If c >= 58, (c-48)/10 >= 1, 0= is 0.  ✓
: digit?  48 - 10 / 0= ;

\ alpha-lower? ( c -- flag )  true if c is 'a'..'z' (97..122)
\ Same trick: (c-97)/26 = 0 iff c in 97..122.
: alpha-lower?  97 - 26 / 0= ;

\ alpha-upper? ( c -- flag )  true if c is 'A'..'Z' (65..90)
: alpha-upper?  65 - 26 / 0= ;

\ ===== Comparison operators =====
\ All return -1 (true) / 0 (false), Forth boolean convention.

\ true ( -- -1 )  the canonical true flag, all 64 bits set.  The decimal
\ literal parser is unsigned-only, so -1 cannot be written as a number;
\ `0 0=` manufactures it (0 is zero, so 0= answers -1).
: true  0 0= ;

\ = ( a b -- f )  -1 if a = b, else 0.  Equal iff (a - b) = 0.
: =   - 0= ;

\ <> ( a b -- f )  inverse of =.
: <>  = 0= ;

\ 2^63 ( -- 2^63 )  9223372036854775808 = 0x8000000000000000, the sign bit
\ of a 64-bit signed integer.  The literal round-trips through the seed's
\ number because it accumulates in an unsigned 64-bit register.
: 2^63  9223372036854775808 ;

\ 0< ( n -- f )  -1 if n is signed-negative (bit 63 set), else 0.
\ The seed's `/` divides unsigned values.  A value with
\ bit 63 set, divided by 2^63, yields exactly 1; any non-negative value
\ yields 0.  Then `0= 0=` canonicalises (1 -> -1, 0 -> 0).
: 0<  2^63 / 0= 0= ;

\ < ( a b -- f )  signed less-than: a < b iff (a - b) is negative.
\ Domain: exact only while a - b fits in 64 signed bits, i.e. when a and b
\ are less than 2^63 apart — always so for operands of the same sign, and
\ for every size, count, offset and character the compiler compares.
\ Outside it the subtraction wraps: MAX-INT -1 < answers -1 (true).
: <   - 0< ;

\ > ( a b -- f )  signed greater-than: b < a.  Same domain as <.
: >   swap < ;

\ ===== Stack shuffles =====
\ Standard Forth stack-manipulation words built on the seed primitives
\ swap, dup, drop, >r, r>, plus over (defined above).

\ nip ( a b -- b )  drop second-from-top.
: nip   swap drop ;

\ 2dup ( a b -- a b a b )  duplicate the top pair.
: 2dup  over over ;

\ 2drop ( a b -- )  drop the top pair.
: 2drop drop drop ;

\ ===== 4-byte little-endian writer =====
\ ,4 ( v -- )  emit low 4 bytes of v at HERE in LE order.
\ Used by call, (rel32) and any Forth-level code emitter that needs
\ compact little-endian immediates.
: ,4
  dup c,                       \ byte 0
  256 / dup c,           \ byte 1
  256 / dup c,           \ byte 2
  256 / c, ;             \ byte 3

```

</details>

## The bytes of half

Look at the two colons in `: constant : push-body, 0 state ! ;`.
Which one reads the name `half`?

<details>
<summary>Match each colon with the name it reads</summary>

The first colon reads `constant`. The sector compiles the second
colon as a call, just as it did [inside `code:`](seed.md#add-an-instruction-one-byte-at-a-time).
The final `;` ends `constant`. The second colon won't read a name
until we use `constant`.

</details>

When we run `21 constant half`, the call inside `constant` reads
`half`, writes its header and sets `STATE` to 1. The interpreter
checks the mode on the next token. Until then `constant` keeps
running. First `push-body,` consumes 21 and writes an 18-byte push
and a three-byte return. Then `0 state !` restores interpret mode
in time for `'`.

<details>
<summary>Why does the library need one more byte for a push?</summary>

The [sector's literal](compiler-loop.md#a-name-gets-the-first-chance)
took 17 bytes. Both versions spend ten bytes loading the two
halves of 21. To save the previous top, the sector uses a seven-byte
padded call to `dpush`. The library writes the subtraction and
two stores directly into `half`, using eight bytes.

</details>

Find the five bytes we just wrote in the middle of `half`. Count
from the first byte of the link. Call its address `H`.

| Offsets from `here` before `constant` | Contents |
|---|---|
| 0–3 | Full link to the previous header |
| 4–5 | Zero tag and name length 4 |
| 6–9 | The four bytes of `half` |
| 10–17 | Make room for a cell and save the previous top |
| 18–22 | `B8 15 00 00 00` loads the low half of 21 into `eax` |
| 23–27 | `BA 00 00 00 00` loads the high half into `edx` |
| 28–30 | `C2 04 00` returns |

After `21 constant half`, `latest @` gives `H + 4`, the tag.
Tick reads past the name, so `' half` gives `H + 10`, the code.
And `here` gives `H + 31`, the first free byte.

<details>
<summary>Source for immediate words, constants, calls and characters</summary>

```forth file=forth/010-lib.fth
\ ===== Immediate words =====
\ immediate ( -- )  Make the newest word execute even when compiling.
\ LATEST points to the tag byte.  Set bit 0, preserving the distance to
\ the previous header in the upper seven bits.
: immediate  latest @ dup c@ 1 or swap c! ;

\ ===== the push body: constant (and create / variable, further below) =====
\ constant is defined early so branch-xt/0branch-xt can use it: the
\ control-flow combinators below need the xts of branch/0branch, and
\ hard-coding them as numeric literals would break every time
\ the dictionary layout changes. Resolve them at load
\ time via `'` (tick), captured into a constant.
\
\ A word that pushes one value has a 21-byte runtime body:
\   83 EE 08             sub esi, 8       ; make data-stack room
\   89 06                mov [esi], eax   ; spill old TOS, low half
\   89 56 04             mov [esi+4], edx ; and high half
\   B8 <imm32>           mov eax, V's low half
\   BA <imm32>           mov edx, V's high half: the new TOS
\   C2 04 00             ret 4
\ constant, create and variable all lay it down; they differ only in V
\ and in what follows the ret.

\ ret, ( -- )  emit C2 04 00, `ret 4`: return, and drop the zero the call
\ pushed above the return address (call, below).
: ret,
  194 c, 4 c, 0 c, ;               \ C2 04 00  ret 4

\ push-imm64, ( v -- )  emit the 18 bytes that push v: the body minus ret.
: push-imm64,
  131 c, 238 c, 8 c,               \ 83 EE 08  sub esi, 8
  137 c, 6 c,                      \ 89 06  mov [esi], eax
  137 c, 86 c, 4 c,                \ 89 56 04  mov [esi+4], edx
  184 c, dup ,4                    \ B8  mov eax, imm32  (v's low half)
  256 / 256 / 256 / 256 /          \ shift right 32
  186 c, ,4 ;                      \ BA  mov edx, imm32  (v's high half)

\ push-body, ( v -- )  emit the whole 21-byte body of a word that pushes v.
: push-body,  push-imm64, ret, ;

\ constant ( v "name" -- )  define name as a word that pushes v.
\ `:` parses the name, builds the header and sets STATE=1; we emit the body
\ by hand and set STATE back to 0 (a `;` here would end constant itself).
: constant  : push-body, 0 state ! ;

\ ===== call, and character literals =====

\ call, ( target -- )  Emit a 7-byte call to absolute `target` at HERE:
\ push 0, then CALL rel32.  The zero is the high half of the return cell
\ and the CALL's return address its low half, so r> takes a whole cell;
\ ret, drops the zero again.  rel32 = target - (HERE + 7).  After
\ `232 c,` HERE points at the rel32's first byte and HERE+4 points just
\ past the CALL — so rel32 = target - (HERE_now + 4).
\ Kept here so [char] and the control-flow combinators do not need another
\ assembler layer.
: call,
  106 c, 0 c,            \ 6A 00  push 0
  232 c, here 4 + - ,4 ; \ E8  call rel32  (rel32 = target - (HERE+4))

\ char ( "tok" -- c )  read the next token and push its first byte.
: char  token drop c@ ;

\ Characters char cannot quote, or that would start a comment where a
\ later word quotes them.  The reader never makes a token of whitespace, a
\ token that is exactly \ starts a comment, and the outer interpreter
\ below takes one that is exactly ( as a comment too.
9 constant tab
10 constant nl
32 constant bl
40 constant lparen                    \ (
92 constant backslash

```

</details>

## Check the size

The word `-` subtracts the top value from the one below it. Predict
how the longer name changes the size, then run each job separately.

```forth example=library status=31
here 21 constant half here swap - die
```

```forth example=library status=33
here 21 constant answer here swap - die
```

<details>
<summary>Compare the two changes in HERE</summary>

The two reads of `here` bracket the definition. After `swap`,
subtraction gives the second address minus the first. The status
is 31 for `half` and 33 for `answer`. The extra name bytes shift
the start of the code. Its length stays 21 bytes.

</details>

## Read a table

`half` always pushes 21. What could a word push if we wanted to
choose among three prices?

`create prices` uses the same 21-byte pattern as `constant`.
This time the value it pushes is an address, `P`. Add 21 to
the start of the code and you get `P`, the first free byte
after the return. That's where we can put our first price.

A comma on its own is a word. Each `,` takes a value from the
stack, stores a full cell at `here` and advances `HERE` by eight
bytes.

```forth example=library status=9
create prices  6 ,  9 ,  20 ,
1 prices cell[] @ die
```

The first line puts 6 at `P`, 9 at `P + 8` and 20 at `P + 16`.
The word `cell[] ( index base -- addr )` adds eight times the index
to the base. Index 0 picks the first cell. Which address reaches
`@` on the second line? What value does it fetch?

Save this as `prices.fth` and run `python3 boot/lesson.py run prices.fth`.
Check the status with `echo $?`. Now replace `1` with `3 1-`.
The word `1-` subtracts one. Predict the new address and status
before running the file again.

<details>
<summary>Follow both indexes</summary>

| After | First run | Second run |
|---|---|---|
| Compute the index | `1` | `2` |
| `prices` | `1 P` | `2 P` |
| `cell[]` | `P + 8` | `P + 16` |
| `@` | `9` | `20` |

The exit statuses are **9** and **20**. The last index is 2
because we started at 0. `cell[]` does no bounds checking.

</details>

`prices` gives us the address of the data. What would `' prices`
give us? Tick finds the address of the code that pushes `P`.
Returning to that address starts the word. Could we
[skip part of a word](control.md) by returning to an address
in the middle of it?
