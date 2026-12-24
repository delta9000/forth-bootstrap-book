# Faster words and bounded storage

The branches in [`choose`](control.md) take 30 of its 69 bytes.
The C compiler uses `if,` hundreds of times. Can we shorten the
branches and still test the whole cell?

The first compiler file gives us a new `if,`. Try `$100000000`, hex for
2³², as the first flag. Both flags have zero in `eax`. Predict
the two letters if the new test sees only those low 32 bits.

```forth example=library status=0 output=Hi\n
include forth/020-cc-arena.fth
: choose if, 72 else, 105 then, ;
$100000000 choose emit 0 choose emit nl emit
```

Save this as `choose.fth` and run `python3 boot/lesson.py run choose.fth`.
The script recognizes the `include` line and puts this compiler
file on the disk for us.

We get **`Hi`** and a newline. A test of `eax` alone would print
`ii`. The difference is in `edx`, the high half of the cell.
It holds 1 for the first call and 0 for the second.

What did loading the new words change? Replace the last line with
`here ' choose - die`. Tick gives the start of the body and `here`
its end. Run the job again and check the status with `echo $?`.
Then remove the `include` line and repeat.

With the new words the status is 60. Without them it's 69.
**The new `choose` saves nine bytes.** Both versions still need
two 18-byte pushes and a three-byte return. That leaves 21 bytes
for the new branches, down from 30.

<details>
<summary>How did the reader get back to choose.fth?</summary>

The call to `key` inside `token` still goes to its original address. The
[jump there](control.md#crossing-a-file-boundary) runs `file-key`,
which restores the parent file and supplies a line feed.

</details>

<details>
<summary>Source for native arithmetic and redirects</summary>

```forth file=forth/020-cc-arena.fth
\ forth/020-cc-arena.fth — the compiler's ground floor on the i386
\ seed: the lexer's state block, how the compiler fails (cc-die,
\ cc-check-cap), and a bump allocator for variable-size data (struct
\ descriptors, call/goto fixup lists, switch-case lists — anything that
\ doesn't fit a fixed slot in a parallel array).  Most compiler state lives
\ in fixed-size buffers (parallel arrays declared with `create NAME N
\ allot`); this arena handles the rest.
\
\ forth/CONTRACT.md specifies this file.  Its machine code is i386
\ instructions on cells that are register pairs.  native!, which puts
\ that code in place of the library's definitions, is in
\ forth/010-lib.fth, which needs it first.  key is not buffered here:
\ the library reads files by name, one byte a call.  And * and / stay
\ calls to the seed's words, which do the 64-bit work in 32-bit steps.
\
\ Depends on forth/010-lib.fth: constant, variable, create, allot, s,,
\ char, if,/then,, begin,/until,, swap, dup, over, nip, drop, >r, r>,
\ +, -, /, *, >, !, @, ptr@, c!, c,, write, die, native!, brk-alloc.

\ ----- The compiler's arithmetic in machine code -----
\ 010-lib.fth builds - from nand and +, and the sign test 0< from the
\ unsigned / (a 64-bit divide per comparison).  The compiler runs them
\ hundreds of millions of times, so here they become x86 code with the
\ same answers: < is still (a - b)'s sign bit, wrapping as before.  Each
\ native word gets a fresh header (code:), and native! turns the first
\ definition into a jump to it, so every word compiled earlier, in
\ 010-lib.fth too, runs the new code.  TOS is in edx:eax, eax the low half,
\ and the data stack grows down from esi, as in the seed's +: [esi] and
\ [esi+4] are the halves of the second item.  ebx, ecx, edi and ebp are
\ free.  Every sum and difference carries from the low half into the high.
: code:  : 0 state ! ;                   \ header only; c, lays the body
variable code-start
: push-tos,                              \ what dup lays: room, then TOS under it
  c{ 83 ee 08 }                                             \ sub esi, 8
  c{ 89 06 }                                                \ mov [esi], eax
  c{ 89 56 04 } ;                                           \ mov [esi+4], edx
: pop-tos,                               \ what drop lays: the second item is TOS
  c{ 8b 06 }                                                \ mov eax, [esi]
  c{ 8b 56 04 }                                             \ mov edx, [esi+4]
  c{ 83 c6 08 } ;                                           \ add esi, 8
: pop-sub,                               \ ebx:ecx = a - b; both leave the stack
  c{ 8b 0e }                                                \ mov ecx, [esi]
  c{ 8b 5e 04 }                                             \ mov ebx, [esi+4]
  c{ 29 c1 }                                                \ sub ecx, eax
  c{ 19 d3 }                                                \ sbb ebx, edx
  c{ 83 c6 08 } ;                                           \ add esi, 8
: pop-xor,                               \ TOS = a xor b: 0 when they are equal
  c{ 33 06 }                                                \ xor eax, [esi]
  c{ 33 56 04 }                                             \ xor edx, [esi+4]
  c{ 83 c6 08 } ;                                           \ add esi, 8
: 0=,                                    \ TOS = -1 if it was 0, else 0
  c{ 09 d0 }                                                \ or eax, edx
  c{ 83 f8 01 }                                             \ cmp eax, 1
  c{ 19 c0 }                                                \ sbb eax, eax
  c{ 89 c2 } ;                                              \ mov edx, eax
: sign-ebx,                              \ TOS = ebx's sign bit, 64 times
  c{ c1 fb 1f }                                             \ sar ebx, 31
  c{ 89 d8 }                                                \ mov eax, ebx
  c{ 89 da } ;                                              \ mov edx, ebx
: sign-edx,                              \ TOS = its own sign bit, 64 times
  c{ c1 fa 1f }                                             \ sar edx, 31
  c{ 89 d0 } ;                                              \ mov eax, edx
: not,                                   \ TOS = its complement
  c{ f7 d0 }                                                \ not eax
  c{ f7 d2 } ;                                              \ not edx
: -,                                     \ ( a b -- a-b )
  pop-sub,
  c{ 89 c8 }                                                \ mov eax, ecx
  c{ 89 da } ;                                              \ mov edx, ebx
: 1+,
  c{ 83 c0 01 }                                             \ add eax, 1
  c{ 83 d2 00 } ;                                           \ adc edx, 0
: 1-,
  c{ 83 e8 01 }                                             \ sub eax, 1
  c{ 83 da 00 } ;                                           \ sbb edx, 0
' - code: -  here code-start !            \ ( a b -- a-b )
  -, ret,
  code-start @ native!
' 0< code: 0<  here code-start !          \ ( n -- f )
  sign-edx, ret,
  code-start @ native!
' < code: <  here code-start !            \ ( a b -- f )  sign of a - b
  pop-sub, sign-ebx, ret,
  code-start @ native!
' = code: =  here code-start !            \ ( a b -- f )  a xor b = 0
  pop-xor, 0=, ret,
  code-start @ native!
' 1+ code: 1+  here code-start !
  1+, ret,
  code-start @ native!
' 1- code: 1-  here code-start !
  1-, ret,
  code-start @ native!

```

</details>

## Keeping a decision alive

The old branches each took a seven-byte call and an eight-byte
target cell. The new `if,` writes a ten-byte test and a six-byte
conditional jump directly into `choose`. That's one byte longer.
The saving comes from `else,`, where a five-byte jump replaces
the other 15 bytes.

The test starts with `or eax, edx`. It keeps every bit set in
either half. The processor's **zero flag** is now set exactly when
the whole Forth cell was zero.

Before the jump, we must pop that cell. Loading the next cell into
`eax` and `edx` preserves the zero flag. We still need to advance
`esi` by eight. An `add` would set the flag according to the sum.
With a nonzero stack address, what would the second call print?

<details>
<summary>Check the second letter and the instruction that protects it</summary>

We'd get another `H`. To preserve the test, `flag-test,` uses
`lea esi, [esi+8]`. It computes the new address without changing
the zero flag.

</details>

For a zero input, `0branch` used to read an address, the start
of `choose` plus 48. The new jump ends at byte 16 and goes forward
23 bytes to byte 39. **Both land on the instruction that starts
pushing 105.**

<details>
<summary>Check the two jump distances in the 60-byte body</summary>

We still need a [fixup](control.md#building-both-paths). This time
`if,` leaves the address of a four-byte field in the jump. Once we
know the destination, we store the distance from the **end of that
field** to the destination. Count bytes from the start of the body.

| Bytes | Effect |
|---|---|
| 0–9 | Test and consume the flag |
| 10–15 | Jump if zero. Bytes 12–15 hold 39 − 16 = 23 |
| 16–33 | Push 72 |
| 34–38 | Jump unconditionally. Bytes 35–38 hold 57 − 39 = 18 |
| 39–56 | Push 105 |
| 57–59 | Return |

Try the [same measurement](control.md#building-both-paths)
with the new `choose`. This time we want the four bytes at
offset 12. `ptr@` fetches a cell and keeps its low four bytes.

```forth example=library status=23
include forth/020-cc-arena.fth
: choose if, 72 else, 105 then, ;
' choose 12 + ptr@ die
```

The status is 23. Why didn't we subtract the start of `choose`?
The field already holds a distance. Change `12` to `35` and
you should get 18.

</details>

**Your turn.** Restore the `include` line in `choose.fth`. Replace both
remaining lines with a definition of `select ( a b flag -- result )`
and a test. Give `select` the same rule as C's `flag ? a : b`. Keep
`a` for any nonzero flag and `b` for zero.
Run `7 21 35 0 select + die`, then change `0` to `$100000000`.
What does the `7` test?

*Hint.* Once `if,` consumes the flag, which choice is on top?

<details>
<summary>Check both paths through select</summary>

```forth example=library status=42
include forth/020-cc-arena.fth
: select if, drop else, swap drop then, ;
7 21 35 0 select + die
```

With zero, `swap drop` removes 21, leaving `7 35` for `+`. Expect
status 42. With `$100000000`, `drop` removes 35, leaving `7 21` for
status 28. The extra 7 tests the cell below the arguments. Only
its low byte shows up in the exit status.

</details>

<details>
<summary>Source for direct jumps and relative fixups</summary>

```forth file=forth/020-cc-arena.fth
\ ----- A light optimizing compile -----
\ The seed compiles every word as a CALL, and 010-lib.fth's branches are
\ CALLs to branch or 0branch, which take their own return address off the
\ return stack and put another back, so the processor mispredicts the
\ return each time.  From here on the control-flow words lay test and jump
\ instructions, and the commonest primitives are copied in place of the
\ CALL.  (Literals are an inline push already: 010-lib.fth's
\ compile-literal.)  Each new word acts only while compiling (state @); run from
\ the interpreter it does what the old one did.  Words already compiled,
\ 010-lib.fth's included, keep their CALLs.
\ Branches: if, while, and until, pop the flag and jz rel32; else, repeat,
\ and again, jmp rel32.  A forward fixup is the address of the rel32 field.
: rel32!  ( target fixup -- )
  dup 4 + rot swap -  swap
  here >r  here-addr ! ,4  r> here-addr ! ;
: flag-test,                             \ pop the flag; ZF = it was 0
  c{ 09 d0 }                                                \ or eax, edx
  c{ 8b 06 }                                                \ mov eax, [esi]
  c{ 8b 56 04 }                                             \ mov edx, [esi+4]
  c{ 8d 76 08 } ;                                           \ lea esi, [esi+8]  (an add would change ZF)
: jz-fwd,    flag-test,
  c{ 0f 84 } here 0 ,4 ;                                    \ jz rel32
: jmp-fwd,
  c{ e9 } here 0 ,4 ;                                       \ jmp rel32
: jz-back,   flag-test,
  c{ 0f 84 } here 4 + - ,4 ;                                \ jz rel32
: jmp-back,
  c{ e9 } here 4 + - ,4 ;                                   \ jmp rel32
: if,      jz-fwd, ;                        immediate
: then,    here swap rel32! ;               immediate
: else,    jmp-fwd, swap here swap rel32! ; immediate
: begin,   here ;                           immediate
: while,   jz-fwd, ;                        immediate
: repeat,  swap jmp-back, here swap rel32! ; immediate
: until,   jz-back, ;                       immediate
: again,   jmp-back, ;                      immediate
```

</details>

## Which definition is in use?

The order of the lines matters. The new `if,` takes effect when
we define `choose`. Loading it afterward would leave the old calls
to `0branch` and `branch` in place.

Likewise, if we define `: twice dup + ;` after the `include`, a new
immediate `dup` writes the copy instructions directly into `twice`.
This is **inlining**. In interpret mode it runs the old `dup` using
an xt saved before the new definition.

<details>
<summary>Source for inlining and the two stacks</summary>

```forth file=forth/020-cc-arena.fth
\ Inline primitives have the same stack effects as the seed words.
\ Without a call, >r and r> have no return address of their own.
\ A word can see its own name while it is being defined, so the new @ must
\ not read state with @: compiling? was compiled with the seed's.
: compiling?  state @ ;
' dup constant seed-dup     : dup   compiling? if, push-tos, else, seed-dup execute then, ; immediate
' drop constant seed-drop   : drop  compiling? if, pop-tos, else, seed-drop execute then, ; immediate
' swap constant seed-swap
: swap  compiling? if,
    c{ 87 06 }                                              \ xchg eax, [esi]
    c{ 87 56 04 }                                           \ xchg edx, [esi+4]
  else, seed-swap execute then, ; immediate
: over,
  push-tos,
  c{ 8b 46 08 }                                             \ mov eax, [esi+8]
  c{ 8b 56 0c } ;                                           \ mov edx, [esi+12]
' over constant seed-over
: over  compiling? if, over, else, seed-over execute then, ; immediate
' @ constant seed-fetch
: @  compiling? if,
    c{ 8b 50 04 }                                           \ mov edx, [eax+4]  (first: eax is the address)
    c{ 8b 00 }                                              \ mov eax, [eax]
  else, seed-fetch execute then, ; immediate
' c@ constant seed-cfetch
: c@  compiling? if,
    c{ 0f b6 00 }                                           \ movzx eax, byte [eax]
    c{ 31 d2 }                                              \ xor edx, edx
  else, seed-cfetch execute then, ; immediate
: drop-2,                                \ the third item becomes TOS
  c{ 8b 46 08 }                                             \ mov eax, [esi+8]
  c{ 8b 56 0c }                                             \ mov edx, [esi+12]
  c{ 83 c6 10 } ;                                           \ add esi, 16
' ! constant seed-store
: !  compiling? if,
    c{ 8b 0e }                                              \ mov ecx, [esi]
    c{ 89 08 }                                              \ mov [eax], ecx
    c{ 8b 4e 04 }                                           \ mov ecx, [esi+4]
    c{ 89 48 04 }                                           \ mov [eax+4], ecx
    drop-2,
  else, seed-store execute then, ; immediate
' c! constant seed-cstore
: c!  compiling? if,
    c{ 8b 0e }                                              \ mov ecx, [esi]
    c{ 88 08 }                                              \ mov [eax], cl
    drop-2,
  else, seed-cstore execute then, ; immediate
' + constant seed-plus
: +  compiling? if,
    c{ 03 06 }                                              \ add eax, [esi]
    c{ 13 56 04 }                                           \ adc edx, [esi+4]
    c{ 83 c6 08 }                                           \ add esi, 8
  else, seed-plus execute then, ; immediate
' - constant native-minus
: -  compiling? if, -, else, native-minus execute then, ; immediate
' 1+ constant native-1+
: 1+  compiling? if, 1+, else, native-1+ execute then, ; immediate
' 1- constant native-1-
: 1-  compiling? if, 1-, else, native-1- execute then, ; immediate
\ The return stack is the x86 stack and holds cells too, the low half
\ nearest esp, so inline >r, r> and r@ are two pushes, two pops and two
\ loads from [esp].  Interpreted, they must not add a call frame of their
\ own, so they end in a jump to the word they replace (jmp-xt,): the
\ seed's >r and r>, the library's r@.
: jmp-xt,  ( xt -- )
  c{ e9 } here 4 + - ,4 ;                                   \ jmp rel32
' >r constant seed->r
' r> constant seed-r>
' r@ constant seed-r@
: jmp-seed->r,  seed->r jmp-xt, ; immediate
: jmp-seed-r>,  seed-r> jmp-xt, ; immediate
: jmp-seed-r@,  seed-r@ jmp-xt, ; immediate
: >r  compiling? if,
    c{ 52 }                                                 \ push edx
    c{ 50 }                                                 \ push eax
    pop-tos, exit, then, jmp-seed->r, ; immediate
: r>  compiling? if, push-tos,
    c{ 58 }                                                 \ pop eax
    c{ 5a }                                                 \ pop edx
    exit, then, jmp-seed-r>, ; immediate
: r@  compiling? if, push-tos,
    c{ 8b 04 24 }                                           \ mov eax, [esp]
    c{ 8b 54 24 04 }                                        \ mov edx, [esp+4]
    exit, then, jmp-seed-r@, ; immediate

```

</details>

<details>
<summary>Source for logic, comparisons, the saved over and new defining words</summary>

```forth file=forth/020-cc-arena.fth
\ More primitives copied in: 0=, nand, and, or.  * and / are not: they
\ stay calls to the seed's words.
' 0= constant seed-0=
: 0=  compiling? if, 0=, else, seed-0= execute then, ; immediate
: and,
  c{ 23 06 }                                                \ and eax, [esi]
  c{ 23 56 04 }                                             \ and edx, [esi+4]
  c{ 83 c6 08 } ;                                           \ add esi, 8
: or,
  c{ 0b 06 }                                                \ or eax, [esi]
  c{ 0b 56 04 }                                             \ or edx, [esi+4]
  c{ 83 c6 08 } ;                                           \ add esi, 8
' nand constant seed-nand
: nand  compiling? if, and, not, else, seed-nand execute then, ; immediate
' and code: and  here code-start !  and, ret,  code-start @ native!
' and constant native-and
: and  compiling? if, and, else, native-and execute then, ; immediate
' or code: or  here code-start !  or, ret,  code-start @ native!
' or constant native-or
: or  compiling? if, or, else, native-or execute then, ; immediate
\ 010-lib.fth's character tests subtract and divide; as x86 they are an
\ unsigned compare of the whole cell.  After the subtraction, cmp borrows
\ when the low half is below count, and the sbb after it borrows again
\ only when the high half is 0: carry is then set exactly when the cell is
\ below count.
: in-range,  ( low count -- )
  c{ 83 e8 } swap c,                                        \ sub eax, imm8  (low)
  c{ 83 da 00 }                                             \ sbb edx, 0
  c{ 83 f8 } c,                                             \ cmp eax, imm8  (count)
  c{ 83 da 00 }                                             \ sbb edx, 0
  c{ 19 c0 }                                                \ sbb eax, eax
  c{ 89 c2 }                                                \ mov edx, eax
  ret, ;
' digit? code: digit?  here code-start !  48 10 in-range,  code-start @ native!
' alpha-lower? code: alpha-lower?  here code-start !  97 26 in-range,  code-start @ native!
' alpha-upper? code: alpha-upper?  here code-start !  65 26 in-range,  code-start @ native!
\ The rest of 010-lib.fth's hot words, compiled again from the same text
\ so the copies above take effect, and the old bodies sent to the new ones.
\ over's old body is seed-over: ' over would find the immediate over above.
seed-over code: over  here code-start !
  over, ret,  code-start @ native!
' over constant native-over
: over  compiling? if, over, else, native-over execute then, ; immediate
' alpha? : alpha?  dup alpha-lower? swap alpha-upper? or ;  ' alpha? native!
' space? : space?  dup 32 - 0= over 9 - 0= or
          over 10 - 0= or  swap 13 - 0= or ;  ' space? native!
' true : true  0 0= ;  ' true native!
' <> : <>  = 0= ;  ' <> native!
' > : >   swap < ;  ' > native!
' <= : <=  > 0= ;  ' <= native!
' >= : >=  < 0= ;  ' >= native!
' nip : nip   swap drop ;  ' nip native!
' rot : rot   >r swap r> swap ;  ' rot native!
' 2dup : 2dup  over over ;  ' 2dup native!
' 2drop : 2drop drop drop ;  ' 2drop native!
' +! : +!  swap over @ + swap ! ;  ' +! native!
' -! : -!  swap over @ swap - swap ! ;  ' -! native!
' bytes-eq : bytes-eq
  begin,
    dup 0 >
  while,
    >r
    over c@ over c@ <> if,
      r> drop 2drop 0 exit,
    then,
    1+ swap 1+ swap
    r> 1-
  repeat,
  drop 2drop true ;  ' bytes-eq native!

\ Comparisons copied in place (same answers as 010-lib.fth's).
' = constant native-=
: =   compiling? if, pop-xor, 0=, else, native-= execute then, ; immediate
' <> constant forth-<>
: <>  compiling? if, pop-xor,
    c{ 09 d0 }                                              \ or eax, edx
    c{ f7 d8 }                                              \ neg eax  (carry unless it was 0)
    c{ 19 c0 }                                              \ sbb eax, eax
    c{ 89 c2 }                                              \ mov edx, eax
  else, forth-<> execute then, ; immediate
' < constant native-<
: <   compiling? if, pop-sub, sign-ebx, else, native-< execute then, ; immediate
' >= constant forth->=
: >=  compiling? if, pop-sub, sign-ebx, not, else, forth->= execute then, ; immediate
: pop-rsub,                              \ TOS = b - a
  c{ 2b 06 }                                                \ sub eax, [esi]
  c{ 1b 56 04 }                                             \ sbb edx, [esi+4]
  c{ 83 c6 08 } ;                                           \ add esi, 8
' > constant forth->
: >   compiling? if, pop-rsub, sign-edx, else, forth-> execute then, ; immediate
' <= constant forth-<=
: <=  compiling? if, pop-rsub, sign-edx, not, else, forth-<= execute then, ; immediate
' 0< constant native-0<
: 0<  compiling? if, sign-edx, else, native-0< execute then, ; immediate
\ Constants and variables: a word made by constant, create or variable from
\ here on is immediate.  Compiling, it lays an inline push of its value
\ rather than a CALL; interpreted, it pushes the value as before.  Its body
\ is the 18-byte push, a 7-byte call to push-or-compile, then ret (28 bytes).
: push-or-compile  ( v -- v | )  compiling? if, push-imm64, then, ;
' push-or-compile constant poc-xt
: constant  : push-imm64, poc-xt call, ret, 0 state ! immediate ;
: create  : here 28 + push-imm64, poc-xt call, ret, 0 state ! immediate ;
: variable  create 0 , ;

```

</details>

As the compiler grows, `find` has more names to search for each
token. We can give it a faster search. But [tick](library.md)
already calls the old address. Save that address before
the `include`, then read the first byte there afterward. Will it
be the same byte?

Save this as `letter.fth` and run `python3 boot/lesson.py run letter.fth`.
Each `' letter` runs the same tick. Which definition of `letter`
should it find each time? Use `echo $?` to read the status.
Then remove the `include` line and run the file again.

```forth example=library status=233 output=Hi
' find constant old-find
: letter 72 ;
' letter execute emit
include forth/020-cc-arena.fth
: letter 105 ;
' letter execute emit
old-find c@ die
```

<details>
<summary>Compare the first byte in both runs</summary>

Expect `Hi`. The last line reads the first byte at the saved
address. The status is 233 (hex `E9`), the first byte of the
jump. Without the `include` line the output stays `Hi` but the
status becomes 189 (hex `BD`), the first byte of `mov ebp, 0x8059000`
in [`boot/reader.fth`](boot.md#extending-the-sector).

</details>

Tick finds the newest definition of `letter` in both runs. Only
the exit status reveals that the code at the old address changed.
The line `' find ' fh-find native!` overwrites the first
five bytes of `find` with a jump to `fh-find`. Even an old call
now uses a hash table to narrow the search.

The new search must still return the code address of the newest
exact match and leave its [header](reader.md#follow-the-links) in
`LAST_FOUND`. An old header for `dup` would hide the immediate bit.

<details>
<summary>How does the hash table pick up words already in memory?</summary>

To index those words, `fh-prev` follows the same links as `find`.
Divide the tag by two, dropping the remainder. For a nonzero
distance, subtract it from the header address. For zero, `ptr@`
reads the full link four bytes before the tag. It uses `@` to
fetch eight bytes and masks off the four extra bytes starting at
the tag.

Suppose you define `: lex ;` and then compile `: twice dup + ;`.
Both `lex` and `dup` land in bucket 3022. Both have three letters.
`fh-index` inserts older headers first, so the search sees `lex`
before either `dup`. It compares the letters, skips `lex` and
stops at the newer `dup`. That's the one marked immediate.

</details>

<details>
<summary>Source for dictionary lookup by name</summary>

```forth file=forth/020-cc-arena.fth
\ The seed's find walks every header from LATEST, and about a third of each
\ run went there while the compiler's own source was read.  fh-find answers
\ the same (the newest entry of that name, its header left in LAST_FOUND)
\ from a hash table it brings up to date first: headers are only ever added
\ at LATEST, so the ones newer than the last indexed are new.  Nodes
\ { next, header } live in 2 MiB above the break, after 4096 buckets.
variable fh-buckets
variable fh-pool
variable fh-pos
variable fh-latest
variable fh-a
variable fh-u
2097152 brk-alloc
dup fh-buckets !  32768 + fh-pool !
: fh-hash  ( a u -- bucket )
  5381 >r
  begin, dup while,
    over c@ r> 33 * + >r
    1- swap 1+ swap
  repeat, 2drop
  r> 4095 and ;
\ Each header starts with a tag followed by a length byte, the name and code.
\ Bits 1..7 give the distance back to the previous header.  A zero distance
\ selects the four-byte pointer before the tag, zero for the oldest word.
: fh-prev  ( header -- previous | 0 )
  dup c@ 2 / dup if, - exit, then,
  drop 4 - ptr@ ;
: fh-insert  ( header -- )
  dup 2 + over 1+ c@ fh-hash 8 * fh-buckets @ +
  fh-pool @ fh-pos @ +
  over @ over !
  rot over 8 + !
  swap !
  16 fh-pos +! ;
: fh-index  ( header -- )  \ every header newer than fh-latest, oldest first
  dup fh-latest @ = over 0= or if, drop exit, then,
  dup fh-prev fh-index fh-insert ;
: fh-find  ( c-addr u -- xt | 0 )
  fh-u ! fh-a !
  latest @ fh-latest @ <> if, latest @ fh-index  latest @ fh-latest ! then,
  fh-a @ fh-u @ fh-hash 8 * fh-buckets @ + @
  begin, dup while,
    dup 8 + @
    dup 1+ c@ fh-u @ = if,
      dup 2 + fh-a @ fh-u @ bytes-eq if,
        nip dup latest 16 + !                          \ LAST_FOUND
        2 + fh-u @ + exit,
      then,
    then,
    drop @
  repeat, ;
' find ' fh-find native!

```

</details>

## Reserving space for the compiler

In `choose` we kept a fixup on the stack until `else,` ran.
Now suppose a C file declares `int app(void);` and calls `app()`
twice before defining it. The compiler knows the name and return
type. It has no address for the body yet.

For each call the compiler writes `E8 00 00 00 00`. It must
remember **both places to patch**. The word `cc-add-fixup-to-list`
keeps two cells per call. One holds the file offset of the four
bytes after `E8`. The other links to the previous entry for `app`.
Where does the list start? The cell for `app` found by
`cc-sym-call-fixups` points to the newest entry. After two
calls we can follow it to the second entry, then the first,
then zero. At the definition the compiler fills in both
distances and clears that cell. The calls go to the same
place, but each starts from a different address.

<details>
<summary>Source for lexer state and capacity checks</summary>

```forth file=forth/020-cc-arena.fth
\ ----- The lexer's state: one block -----
\ Everything the source reader (030) and the lexer (050) change as they move
\ through the program lives in this one 8-cell block, so a parser that wants
\ to look ahead can copy the block away and later copy it back
\ (cc-lex-mark / cc-lex-reset, 050).  Each name below is the address of its
\ cell, used exactly like a variable.  The block comes first because cc-die
\ reports the current line from it.
64 constant cc-lex-state-size
create cc-lex-state  cc-lex-state-size allot
cc-lex-state             constant cc-src-pos     \ reader: offset of the next byte
cc-lex-state 8 +  constant cc-src-line           \ reader: 1-based line number
cc-lex-state 16 +  constant tok-kind             \ lexer: tk-* of the current token
cc-lex-state 24 +  constant tok-num              \ lexer: number / char / punct code
cc-lex-state 32 +  constant tok-str-addr         \ lexer: identifier or string bytes
cc-lex-state 40 +  constant tok-str-len          \ lexer: ... and their length
cc-lex-state 48 +  constant tok-kw-id            \ lexer: kw-* when tok-kind = tk-kw
cc-lex-state 56 +  constant cc-tok-pending       \ lexer: -1 = current token put back

\ ----- Failing: cc-die -----
\ cc-err-write ( a u -- )  Write u bytes at a to stderr (fd 2).
: cc-err-write  >r >r 2 r> r> write drop ;

\ cc-err-dec ( u -- )  Write u in decimal to stderr.  Digits come out lowest
\ first, so they fill cc-err-digits from its end backwards.
create cc-err-digits  20 allot                   \ 2^64 has 20 digits
: cc-err-dec
  cc-err-digits 20 +                       ( u p )
  begin,
    1-  over 10 / 10 * >r  over r> - ( u p digit )
    [char] 0 +  over c!                          ( u p )
    swap 10 / swap                         ( u/10 p )
    over 0=
  until,
  nip  cc-err-digits 20 + over -  cc-err-write ;

create cc-die-where  s, cc: bl c, s, line bl c,       \ "cc: line "  9 bytes
create cc-die-what   char : c, bl c, s, error bl c,   \ ": error "   8 bytes
create cc-die-end    nl c,                            \ "\n"         1 byte

\ cc-die ( code -- )  Every compiler failure ends here: write
\ "cc: line N: error CODE" to stderr and exit with status CODE.  N is the
\ reader's line in the preprocessed source, where #include'd files are
\ already spliced in. See the die fixtures in tests/cc/gates/.
: cc-die
  cc-die-where 9 cc-err-write
  cc-src-line @ cc-err-dec
  cc-die-what 8 cc-err-write
  dup cc-err-dec
  cc-die-end 1 cc-err-write
  die ;

\ cc-check-cap ( n cap code -- )  Die with code unless n <= cap.  n is how
\ full a buffer or table will be once the write about to happen is done.
: cc-check-cap
  >r > if, r> cc-die then,
  r> drop ;

```

</details>

The list lives in an **arena**, a region of working memory with a
pointer to the next free byte. When we load `forth/020-cc-arena.fth`,
`cc-arena-cap allot` reserves 32,768 bytes in the dictionary for
the whole arena.

Each list entry needs 16 bytes. For each request, `cc-alloc` checks
that the **proposed** total fits, advances the pointer and returns
its old value as the entry's address. In a fresh arena the two entries
start at offsets 0 and 16. If the second entry would cross the limit,
the compiler stops before writing it.

<details>
<summary>Source for the arena and allocation</summary>

```forth file=forth/020-cc-arena.fth
\ ----- Storage -----
\ The buffer lives in the dictionary alongside the cc-arena-base header (it's
\ what `create` builds: a header + data area; allot extends the data area).
\ Sized to fit within the seed's mapped segment with room for the compiler
\ dictionary, struct descriptors, labels, and string overflow.
32768 constant cc-arena-cap
create cc-arena-base  cc-arena-cap allot
variable cc-arena-ptr
\ Initialize the bump pointer to the base of the buffer.
cc-arena-base cc-arena-ptr !
variable cc-arena-start
variable cc-arena-limit
cc-arena-base cc-arena-start !
cc-arena-cap cc-arena-limit !
\ Opt-in workspace for larger translation units; the seed itself is unchanged.
: cc-arena-map ( bytes -- )
  dup cc-arena-limit !
  brk-alloc
  dup 0= if, 10 cc-die then,
  dup cc-arena-start ! cc-arena-ptr ! ;

\ ----- cc-alloc -----
\ cc-alloc ( n -- addr )  Bump n bytes (rounded up to an 8-byte boundary)
\ off the arena and return the start address of the allocation.  On exhaustion
\ the compiler dies with code 10.
\
\ Stack trace:
\   ( n )
\   align up to 8:  (n+7)/8*8
\   ( n' )
\   cc-arena-ptr @ swap over +     ( old-top new-top )
\   dup cc-arena-start @ -         ( old-top new-top used )
\   cc-arena-limit @ 10 cc-check-cap  ( old-top new-top )
\   cc-arena-ptr !                 ( old-top )
: cc-alloc                                       ( n -- addr )
  7 + 8 / 8 *                                    \ align up to 8 bytes
  cc-arena-ptr @ swap over +                     ( old-top new-top )
  dup cc-arena-start @ -  cc-arena-limit @ 10 cc-check-cap
  cc-arena-ptr ! ;                               ( -- old-top )
```

</details>

## Check the last allocation

On paper, give the arena a 40-byte limit. The two entries used
32. For small, nonnegative requests, `cc-alloc` rounds the size
up to a multiple of eight with `7 + 8 / 8 *`. Can we get 8 bytes,
then one more byte? What changes if we ask for all 9 at once?

<details>
<summary>Compare the proposed totals with the limit</summary>

Eight bytes fit exactly at offset 32. The next byte rounds up to
eight more, which would bring the total to 48. The compiler exits
with code 10. A single request for 9 rounds up to 16, so it fails
immediately. In that case even the first eight bytes stay unused.

</details>

Once both calls are patched, we can forget the list. Before
starting the next job the kernel clears the memory that held
the list and `fh-find`. But the jump to `fh-find` sits in the
library.

Where would that jump take us if the kernel
[called the same library again](boot.md)?
