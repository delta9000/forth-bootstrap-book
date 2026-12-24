# Give main a caller

If `main` returns 42 to a caller, who asks the kernel to exit?

After the [Bash setup](cc-first.md#set-up-the-file), try the
version with a caller.

```sh
printf '%s\n' 'int main(void) { return 42; }' | build main
```

Expect **226 bytes** and `exit 42`. Keep `"$work/out"` for the
byte check below.

Our nine exit bytes now belong to a small **entry routine**.
Its `call` saves the address of the next instruction on the C
program's stack. The result travels separately, in `eax`.

```text
entry    call main        ← save the address of the next instruction
         exit with eax    ← resume here
main     compute 42
         return           ← take the saved address
```

## Turn the result into a return

A call saves an address. How does `main` get back to it?
Look for `cc-emit-epilogue` in the two words below.

If you're typing along, remove the final `simple` from your
`math` step and keep the definitions.

<details>
<summary>What the six includes supply</summary>

Layer 110 gives us the bookkeeping for functions, 112 and 115
read statements and declarations, and 117 through 119 supply
entry, initialization and system calls. We'll use their
instruction writers with our own parser first.

</details>

```forth step=main
include cc/110-cc-decl.fth
include cc/112-cc-stmt.fth
include cc/115-cc-native.fth
include cc/117-cc-native-program.fth
include cc/118-cc-native-init.fth
include cc/119-cc-runtime.fth

: return,
  result,
  ty-int 0 ty-make cc-emit-convert-edx:eax
  cc-emit-epilogue ;
: main,
  open-main
  cc-here-vaddr cc-main-vaddr !
  0 cc-emit-prologue
  return,
  close-main
  cc-emit-zero-edx:eax cc-emit-epilogue ;
```

`result,` still handles `return`, the expression and `;`.
`return,` converts that result to the type declared by
`int main`, then emits an **epilogue**, the instructions
that restore the caller's stack and return.

During compilation `main,` saves the start address of `main` in
`cc-main-vaddr` so we can fill in the call. When the program
runs, the processor saves a different address so it can get back.

The **prologue** sets up the stack. Zero says we need no space
for local variables yet. The last line emits a fallback return
of zero. Our explicit return will skip it.

## Put the caller first

When we write the call, we don't yet know where `main` will
start. Leave a blank for the distance. Which word can fill it
once `main,` has saved the address?

```forth step=main
defer program
' main, is program
: compile-file
  read-source cc-globals-init start-file
  cc-native-entry cc-native-runtime
  program
  cc-ni-finish cc-patch-call-main
  cc-finalize-globals cc-finalize-elf send-file ;
```

`cc-globals-init` prepares storage for objects outside functions.
`cc-native-entry` writes the caller. `cc-native-runtime` adds
a helper for system calls. Both come before `program`, whose
action we set to `main,`. After it runs, `cc-ni-finish` finishes
the routine that initializes objects and `cc-patch-call-main`
fills in the call.

<details>
<summary>Why change how we finish the ELF file?</summary>

A program can need more memory than the bytes in the file.
The bootstrap can reserve extra zeroed space. The entry code
needs the address just past that space. `cc-finalize-elf`
patches that address as well as the two lengths in the header.
Our 98-byte program had no instruction to patch for this purpose.

There are no global objects here, so `cc-finalize-globals`
has no data to append.

</details>

Add the run line.

```forth run=main
compile-file
```

If you're typing along, repeat the opening command with plain
`build` in place of `build main`. Expect 226 bytes and `exit 42`.

The load in `main` starts at offset 204, or `0xcc`. We used
one `99` to fill the high half of the register pair. How many
copies do you expect in the twelve bytes starting here?

```sh
od -An -tx1 -j204 -N12 "$work/out"
```

```text
b8 2a 00 00 00 99 99 8d 65 08 5d c3
```

There are **two** copies of `99`. If you stop here, start
with that pair when you come back. The next table will tell
us where the load ends and the return begins.

## Who consumes the semicolon?

In `build main`, our `result,` checks the semicolon before
`return,` emits the return. Now follow the same input through
the bootstrap's parser. It also has to handle a bare `return;`
in a `void` function. After `cc-parse-stmt` reads `return`,
`cc-parse-return` looks ahead for an expression.

<details>
<summary>Read the two paths through cc-parse-return</summary>

Each `[char] ;` supplies the character code 59 for a C
semicolon. The final `;` ends the Forth definition.

```forth excerpt=cc/110-cc-decl.fth lines=355-368
: cc-parse-return
  cc-next-token-keep
  tok-kind @ tk-punct = tok-num @ [char] ; = and if,
    cc-emit-zero-edx:eax                          \ no value returned
    cc-switch-depth @ cc-emit-switch-unwind
    cc-emit-epilogue
  else,
    cc-putback-token
    cc-parse-expr
    cc-native-return-type @ cc-emit-convert-edx:eax
    cc-switch-depth @ cc-emit-switch-unwind
    cc-emit-epilogue
    [char] ; cc-expect-punct-c
  then, ;
```

</details>

For a bare `return;`, the parser takes the semicolon right
away. In our program it reads `42`, so it gives that token
back to the expression parser.

Each row shows the state after one action on
`int main(void) { return 42; }`.
**Input** gives the decimal offset of the next byte to read.
**Output** gives the hex offset of the next byte to write.
Both count from zero. Which two actions change only the pending
token?

<div class="cursor-trace">

| Action | Input | Pending | Output |
|---|---:|---|---:|
| Read `return` | 23 | none | `0xcc` |
| Inspect `42` | 26 | none | `0xcc` |
| Give `42` back | 26 | `42` | `0xcc` |
| Compile the expression | 27 | `;` | `0xd2` |
| Convert and emit the return | 27 | `;` | `0xd8` |
| Take `;` | 27 | none | `0xd8` |

</div>

Giving `42` back sets the pending flag. Taking the saved `;`
clears it. Both positions stay put in each case.

Look at the two rows with `;` pending. The expression parser
read the semicolon while looking for an operator. That moved
the input position to 27. The return parser writes six more
bytes, then calls `cc-expect-punct-c` to take the saved token.
If the lexer started afresh at byte 27, it would skip a space
and find `}`. The test for a semicolon would fail.

## Why the sign extension runs twice

The first `99`, at `0xd1`, comes from the
[short load](cc-output.md#when-does-the-short-load-work).
The value 42 fits in 32 signed bits, so the compiler
can load `eax` and use `cdq` to fill in `edx`.

At `0xd2`, the expression is complete. The second `99` belongs
to the return. In the full parser, `cc-native-return-type @`
fetches the type declared for `main`.
That's a four-byte `int`, so `cc-emit-convert-edx:eax` asks
`cc-emit-extend-eax` to extend the low four bytes. The type is
signed, so the word writes `cdq` again. It does this even when
the expression already has the declared type.

What will the second `cdq` change? Both instructions copy the same
sign bit into every bit of `edx`, so the pair stays `00000000:0000002a`.

There's no enclosing `switch`, so `cc-emit-switch-unwind` writes
nothing. The last five bytes form the epilogue.

| Offset | Bytes | What the processor will do |
|---|---|---|
| `0xcc` | `b8 2a 00 00 00 99` | Load 42 and extend its sign into `edx`. |
| `0xd2` | `99` | Extend the sign again for the declared return type. |
| `0xd3` | `8d 65 08` | Restore the stack pointer. |
| `0xd6` | `5d` | Recover the caller's frame pointer. |
| `0xd7` | `c3` | Return to the caller. |

The byte `c3` tells the processor to take the saved return address.
The caller can now use 42 in `eax` as the exit status.

<details>
<summary>Why skip eight bytes when main has no locals?</summary>

Each call gets its own stretch of stack, its **frame**.
While the function runs, `esp` moves with each push and pop.
The **frame pointer** `ebp` gives us a fixed point to measure from.

The entry routine pushes `argv`, a pointer to the argument list,
then `argc`, the count. Each gets an eight-byte slot. `main(void)`
ignores both. Just before the call, `esp` points to `argc`.
The `call` pushes a four-byte return address. The **prologue**
saves the caller's frame pointer with `push ebp`, then leaves
eight bytes unused with `sub esp, 8`. The next instruction, `mov ebp, esp`,
sets the new frame pointer at the low end of that gap.

| Start address | Bytes | Contents |
|---|---:|---|
| `ebp + 16` | 8 | First argument, ignored by `main(void)` |
| `ebp + 12` | 4 | Return address |
| `ebp + 8` | 4 | Caller's saved `ebp` |
| `ebp` | 8 | Unused space |
| `ebp - 8` | 8 | First eight-byte local slot, if needed |

The compiler numbers local slots starting at 0. The first
parameter gets slot −3. Read the table from the bottom up in
eight-byte steps. The gap fills slot −1 and the two saved values
share slot −2. That puts the first argument exactly in slot −3.

At `0xd3`, `lea esp, [ebp+8]` skips any locals and the gap.
`pop ebp` restores the caller's frame pointer and advances `esp`
four bytes to the return address. Then `ret` takes that address
off the stack and resumes the caller with 42 still in `eax`.

</details>

Our compiler checked `;` before writing the return. The full
compiler wrote the return first. Did that difference change a
single byte? Keep `"$work/out"` so we can [compare the files](load.md).

## Source for statements and return

<details>
<summary>cc/110-cc-decl.fth · Declaration helpers and return</summary>

<details>
<summary>Token checks and final patches · lines 1–157</summary>

```forth file=cc/110-cc-decl.fth
\ 110-cc-decl.fth — what every declaration parser shares.
\
\ Qualifiers, storage classes and the other pieces of a type, type names
\ and casts, the `return` statement, and the words that end a program.
\ The rest of the parser follows in load order: statements in
\ 112-cc-stmt.fth, declarations in 115-cc-native.fth, functions and the
\ program in 117-cc-native-program.fth.
\
\ Depends on 010-lib.fth, 030-cc-io.fth, 050-cc-lex.fth, 060-cc-types.fth, 070-cc-sym.fth,
\ 080-cc-elf.fth, 090-cc-emit.fth, 100-cc-expr.fth.

\ ===========================================================================
\ Bookkeeping
\ ===========================================================================

defer cc-parse-type-name
defer cc-native-decl-fwd
\ A function's frame is sized after its body and patched into the prologue.
variable cc-native-return-type
131072 constant cc-native-frame-limit              \ slots in one function's frame

variable cc-main-vaddr                            \ vaddr where main starts
variable cc-call-main-patch                       \ file-offset of rel32 to patch
variable cc-fn-local-count                        \ # locals in current function

\ A function's locals share one frame of 8-byte slots, sized when its body
\ ends (a slot is never reused).  cc-fn-add-slots ( n -- ) claims the next
\ n; the one that would pass cc-native-frame-limit dies with code 162.
: cc-fn-add-slots
  dup cc-fn-local-count @ +
  cc-native-frame-limit
  162 cc-check-cap
  cc-fn-local-count +! ;

\ ===========================================================================
\ Token-expectation helpers
\ ===========================================================================

\ Each error path dies through cc-die with its own code, so a failure names
\ its site.

\ cc-expect-kw-id ( kw-id -- )  Consume one token; abort if not the given kw.
: cc-expect-kw-id
  cc-next-token-keep
  tok-kind @ tk-kw <> if,
    drop
    140 cc-die
  then,
  tok-kw-id @ <> if,
    141 cc-die
  then, ;

\ cc-expect-punct-c ( char -- )  Consume one token; abort if not that punct.
: cc-expect-punct-c
  cc-next-token-keep
  tok-kind @ tk-punct <> if,
    drop
    142 cc-die
  then,
  tok-num @ <> if,
    143 cc-die
  then, ;

\ cc-expect-ident ( -- )  Consume one token; abort if not tk-ident.
: cc-expect-ident
  cc-next-token-keep
  tok-kind @ tk-ident <> if,
    144 cc-die
  then, ;

\ ===========================================================================
\ The end of a program
\ ===========================================================================
\ What cc-native-program (117-cc-native-program.fth) and the drivers need
\ once the last function is compiled.

\ Pre-baked literal "main" for cc-is-main? — laid out as 4 raw bytes (no length
\ prefix here, because cc-is-main? only consumes 4 bytes).
create cc-main-name-bytes  s, main

\ cc-is-main? ( name-addr name-len -- f )  -1 if (addr, len) names "main".
: cc-is-main?                                     ( addr len -- f )
  dup 4 = if,
    drop                                          ( addr )
    cc-main-name-bytes swap 4 bytes-eq
  else,
    drop drop 0
  then, ;

\ cc-finalize-globals ( -- )  After the entire program has been parsed and
\ all functions emitted, append cc-globals-buf to cc-out-buf, place the bss
\ after it, and patch every recorded fixup to point at the now-known global
\ vaddrs.
\
\ cc-globals-base-vaddr is set to cc-base-vaddr + (cc-out-pos at the moment
\ globals are appended).  The bss starts at the next 8-aligned vaddr (the
\ file is padded with zeros to reach it), and cc-bss-size tells
\ cc-finalize-elf how much memory it adds.  Then each fixup's imm32
\ placeholder is overwritten with the slot's vaddr: cc-globals-base-vaddr
\ + slot for a data slot, cc-bss-base-vaddr + (slot - cc-bss-flag) for a
\ bss one.
: cc-finalize-globals
  cc-here-vaddr cc-globals-base-vaddr !
  \ Append cc-globals-pos bytes from cc-globals-buf to cc-out-buf.
  0
  begin, dup cc-globals-pos @ < while,
    dup cc-globals-buf + c@ cc-emit-byte
    1+
  repeat, drop
  \ Align the bss, if there is one.
  cc-bss-pos @ if,
    begin, cc-out-pos @ 7 and while, 0 cc-emit-byte repeat,
  then,
  cc-here-vaddr cc-bss-base-vaddr !
  cc-bss-pos @ cc-bss-size !
  \ Patch each fixup.  i walks 0..cc-gfixup-count-1.
  0
  begin, dup cc-gfixup-count @ < while,
    dup cc-gfixup-slot     cell[] @                \ slot
    dup cc-bss-flag < if,
      cc-globals-base-vaddr @ +                     \ vaddr = base + slot
    else,
      cc-bss-flag - cc-bss-base-vaddr @ +           \ vaddr = bss base + offset
    then,
    over cc-gfixup-out-pos cell[] @                \ patch-offset
    cc-out-patch-address
    1+
  repeat, drop ;

\ cc-patch-call-main ( -- )  Compute and store the call's rel32.
\ rel32 = main_vaddr - vaddr_of_next_instr
\       = main_vaddr - (cc-base-vaddr + cc-call-main-patch + 4)
: cc-patch-call-main
  cc-main-vaddr @
  cc-base-vaddr cc-call-main-patch @ + 4 + -
  cc-call-main-patch @
  cc-out-patch-4le ;

\ cc-check-fns-defined ( -- )  After the whole program: a function that was
\ called or used as a value but never defined still has pending call or
\ address fixups — each would run a rel32 of 0 (falling through to the next
\ instruction) or load address 0.  Die 206 instead.  Then die 207 if there
\ is no main for the entry stub to call.
: cc-check-fns-defined
  0                                               ( id )
  begin, dup cc-sym-count @ < while,
    dup cc-sym-kind-of sk-func = if,
      dup cc-sym-call-fixups @  over cc-sym-addr-fixups @  or if,
        dup cc-sym-name-addr cell[] @ over cc-sym-name-len cell[] @ cc-err-write
        cc-die-end 1 cc-err-write
        206 cc-die
      then,
    then,
    1+
  repeat, drop
  cc-main-vaddr @ 0= if, 207 cc-die then, ;

```

</details>

<details>
<summary>Type names, casts and cc-parse-return · lines 158–372</summary>

```forth file=cc/110-cc-decl.fth
\ ===========================================================================
\ Statement parsing
\ ===========================================================================

\ cc-qualifier? ( -- f )  True if the current token is a type qualifier
\ (const / volatile / restrict).  They change nothing in this subset, so
\ every place that reads a type skips them.
: cc-qualifier?
  tok-kind @ tk-kw =
    tok-kw-id @ kw-const    =
    tok-kw-id @ kw-volatile = or
    tok-kw-id @ kw-restrict = or
  and ;

\ cc-qualifier-bit ( -- bit )  The current qualifier's bit in a qualifier
\ set: const 1, volatile 2, restrict 4.  The compiler records sets, not
\ a yes/no flag, so `const` and `volatile` rows stay distinct types.
: cc-qualifier-bit
  tok-kw-id @ kw-const = if, 1 exit, then,
  tok-kw-id @ kw-volatile = if, 2 exit, then,
  4 ;

\ cc-skip-qualifiers ( -- )  Read past any qualifiers; the first token that
\ isn't one is left pending.
defer cc-qual-note                                \ 115: cc-native-qual-note
variable cc-prefix-qualified
variable cc-type-name-qualified

: cc-skip-qualifiers
  begin,
    cc-next-token-keep cc-qualifier?
  while, cc-qual-note
  repeat,
  cc-putback-token ;

\ cc-count-stars ( -- depth )  After consuming a base type (e.g. 'int'), peek
\ zero or more '*' tokens and return the resulting pointer depth.  A
\ qualifier may follow each '*' (`char * const msg`).  Leaves the first
\ other token pending for the caller.
: cc-count-stars                                  ( -- depth )
  0
  begin,
    cc-next-token-keep
    tok-kind @ tk-punct = tok-num @ [char] * = and
  while,
    1+ cc-skip-qualifiers
  repeat,
  cc-putback-token ;

\ Skip storage-class specifiers (static / extern / auto / register) and
\ type qualifiers (const / volatile / restrict).  Reads tokens via
\ cc-next-token-keep; whenever one of these keywords is seen, it's consumed
\ and the loop continues.  When a non-qualifier is encountered it is put back
\ so the caller sees it as the next token.
\
\ Only `static` matters: cc-decl-static records whether it was seen, and a
\ local declared static gets file-scope storage instead of a frame slot
\ (cc-parse-local-declarator).  The rest are no-ops.
variable cc-decl-static
variable cc-decl-extern

: cc-skip-storage-quals
  0 cc-prefix-qualified !
  0 cc-decl-static ! 0 cc-decl-extern !
  begin,
    cc-next-token-keep
    cc-qualifier? if,
      cc-qualifier-bit cc-prefix-qualified @ or cc-prefix-qualified !
    then,
    kw-static cc-tok-kw? if, true cc-decl-static ! then,
    kw-extern cc-tok-kw? if, true cc-decl-extern ! then,
    tok-kind @ tk-kw =
      tok-kw-id @ kw-static    =
      tok-kw-id @ kw-extern    = or
      tok-kw-id @ kw-auto      = or
      tok-kw-id @ kw-register  = or
      tok-kw-id @ kw-inline    = or
      tok-kw-id @ kw-const     = or
      tok-kw-id @ kw-volatile  = or
      tok-kw-id @ kw-restrict  = or
    and
  while,
    \ already consumed; just loop
  repeat,
  cc-putback-token ;

\ ===========================================================================
\ Pieces of a type: a struct tag, a function pointer's parameters, a keyword
\ ===========================================================================

\ cc-skip-fnptr-params ( -- )  Skip everything from the current position
\ through the matching ')'.  Uses paren-depth counter starting at 1
\ (the opening '(' has just been consumed).  Tokens are consumed one at
\ a time via cc-next-token-keep so cc-tok-pending is left clear at exit.
: cc-skip-fnptr-params
  1
  begin,
    dup 0 >
  while,
    cc-next-token-keep
    tok-kind @ tk-eof = if, 184 cc-die then,
    tok-kind @ tk-punct = if,
      tok-num @ lparen = if, 1+ then,
      tok-num @ [char] ) = if, 1- then,
    then,
  repeat,
  drop ;

\ cc-tok-is-basic-type-kw? ( -- f )  -1 iff current token is a basic-type
\ keyword that introduces a local declaration: int / char / void / long /
\ short / unsigned / signed.  All are treated as 8-byte slot in codegen.
: cc-tok-is-basic-type-kw?
  tok-kind @ tk-kw =
    tok-kw-id @ kw-int      =
    tok-kw-id @ kw-char     = or
    tok-kw-id @ kw-void     = or
    tok-kw-id @ kw-long     = or
    tok-kw-id @ kw-short    = or
    tok-kw-id @ kw-unsigned = or
    tok-kw-id @ kw-signed   = or
  and ;

\ ===========================================================================
\ Type names and casts
\ ===========================================================================
\ A cast `( TYPE ) operand` names a type without declaring anything:
\ qualifiers, a base (a type keyword or several, struct TAG, enum TAG, or
\ a typedef-name), then '*'s.  Its value is the operand's; only the type
\ the parser tracks changes, so `*(char*)p` loads one byte and
\ `((struct T*)p)->f` finds the field.  A (char) cast keeps the low byte.

variable cc-cast-desc                              \ struct TAG's descriptor, or 0

\ cc-try-cast ( -- f )  The current token is '('.  If a type name follows,
\ compile the whole cast — type, ')', then the operand, a unary
\ expression — and answer true.  Otherwise answer false with the token
\ after the '(' put back, for cc-parse-paren.
: cc-try-cast
  cc-next-token-keep
  cc-type-start? 0= if,
    cc-putback-token 0 exit,
  then,
  cc-parse-type-name >r                            ( ; R: ty )
  [char] ) cc-expect-punct-c
  cc-type-name-qualified @ >r
  cc-cast-desc @ >r                                ( ; R: ty qualification desc )
  cc-parse-unary
  cc-emit-materialize
  r> r> r> swap >r                                 ( desc ty ; R: qualification )
  over cc-cast-desc !                              \ the operand may hold casts
  dup cc-emit-convert-edx:eax
  cc-mark-not-lvalue
  cc-last-expr-type !
  cc-last-struct-desc !
  r> cc-last-expr-qualified !
  true ;

' cc-try-cast is cc-try-cast-fwd

\ ===========================================================================
\ Switch-scrutinee unwind
\ ===========================================================================
\ cc-parse-switch (112-cc-stmt.fth) saves edi:esi on the stack before
\ putting the switch expression's value in that pair. The end label
\ restores the saved pair. A jump that bypasses the end label has to
\ account for the saved eight bytes. A break targeting the end label
\ gets the normal restore.
\
\ cc-switch-depth counts the switches open at this point in the source.
\ cc-loop-switch-depth records the depth at the innermost loop.
\
\ A return pops one saved edi:esi pair for each open switch.
\ A continue restores only the pairs saved since the loop began.
\ A goto uses cc-native-goto-adjust in 112. Compare the switch depth
\ at the jump with the depth at the label. Pop one pair for each level
\ up, push one for each level down, and do nothing at equal depths.
\ For example, a jump from depth 3 to depth 1 needs two pops.
\ Forward jumps get this adjustment at the end of the function.
variable cc-switch-depth
variable cc-loop-switch-depth

\ cc-emit-switch-unwind ( n -- )  Emit n `pop edi:esi` instructions.
: cc-emit-switch-unwind                           ( n -- )
  begin,
    dup 0 >
  while,
    cc-emit-pop-edi:esi
    1-
  repeat,
  drop ;

\ cc-parse-return ( -- )  The parser has consumed the return keyword.
\ A bare return consumes the semicolon and emits code to zero edx:eax.
\ Otherwise put the token back, parse the expression and emit the
\ conversion to the declared return type. Both paths restore all saved
\ switch registers before the epilogue. Only the expression path still
\ needs to consume the semicolon.
: cc-parse-return
  cc-next-token-keep
  tok-kind @ tk-punct = tok-num @ [char] ; = and if,
    cc-emit-zero-edx:eax                          \ no value returned
    cc-switch-depth @ cc-emit-switch-unwind
    cc-emit-epilogue
  else,
    cc-putback-token
    cc-parse-expr
    cc-native-return-type @ cc-emit-convert-edx:eax
    cc-switch-depth @ cc-emit-switch-unwind
    cc-emit-epilogue
    [char] ; cc-expect-punct-c
  then, ;

\ Bind the expression parser's sizeof type query after declaration parsing.
: cc-native-sizeof-type cc-parse-type-name cc-cast-desc @ ;
' cc-native-sizeof-type is cc-sizeof-type-fwd
```

</details>

</details>

<details>
<summary>cc/112-cc-stmt.fth · Statements</summary>

<details>
<summary>Blocks and conditional branches · lines 1–102</summary>

```forth file=cc/112-cc-stmt.fth
\ 112-cc-stmt.fth — statement parser for the C-subset compiler.
\
\ Parses compound blocks, if, while, for, do/while, switch, break, continue,
\ labels and goto, and expression statements.  Each emits jumps with rel32
\ placeholders and patches them once their targets are known.
\
\ Depends on 110-cc-decl.fth (local declarations, return) and everything it
\ depends on.

\ ===========================================================================
\ Statement dispatch
\ ===========================================================================
\ cc-parse-stmt is mutually recursive with every statement that has a body
\ (compound, if, while, for, do, switch), and those come first, so they call
\ it through this deferred word (010-lib.fth), filled in once it is defined.

defer cc-parse-stmt-fwd

\ cc-parse-compound ( -- )  '{' (stmt | decl)* '}'
\ Caller has already consumed '{'.  Pushes/pops a scope so locals declared
\ inside the block are discarded at end-of-block.
: cc-parse-compound
  cc-scope-push
  begin,
    cc-next-token-keep
    \ Stop on '}'.
    tok-kind @ tk-punct = tok-num @ [char] } = and 0=
  while,
    cc-putback-token
    cc-parse-stmt-fwd
  repeat,
  \ '}' was consumed by the loop test.
  cc-scope-pop ;

\ cc-parse-if ( -- )  'if' already consumed.
\   if (expr) stmt
\   if (expr) stmt else stmt
\
\ Codegen:
\     <eval cond>
\     test edx:eax
\     jz   <else-or-end>            (rel32 fixup #1)
\     <then-body>
\     [if else:]
\     jmp  <end>                    (rel32 fixup #2)
\   else-or-end:
\     <else-body>
\   end:
: cc-parse-if
  lparen cc-expect-punct-c
  cc-parse-expr
  [char] ) cc-expect-punct-c

  cc-emit-test-edx:eax
  cc-emit-jz-rel32-placeholder                    ( fixup-jz )

  cc-parse-stmt-fwd                             \ then-body

  \ Optional else.
  cc-next-token-keep
  tok-kind @ tk-kw = tok-kw-id @ kw-else = and if,
    \ jmp end ; patch jz to here ; else-body ; patch jmp to here.
    cc-emit-jmp-rel32-placeholder                 ( fixup-jz fixup-jmp )
    swap cc-patch-rel32-to-here                   ( fixup-jmp )
    cc-parse-stmt-fwd                           \ else-body
    cc-patch-rel32-to-here                        ( -- )
  else,
    cc-putback-token
    cc-patch-rel32-to-here                        ( -- )
  then, ;

\ ===========================================================================
\ Loop helpers
\ ===========================================================================
\ cc-emit-jmp-vaddr lives here (rather than in 090-cc-emit.fth) alongside the
\ loop constructs that call it.  cc-here-vaddr (080) loads before 090, so the
\ split is organizational, not a load-order dependency.

\ cc-emit-jmp-vaddr ( target-vaddr -- )  Emit `E9 <rel32>` to absolute target.
\ After emitting the E9 opcode, cc-out-pos points at the rel32 slot's first
\ byte; the address of the next instruction is cc-here-vaddr + 4.
: cc-emit-jmp-vaddr                               ( target-vaddr -- )
  233 cc-emit-byte                                \ E9 opcode
  cc-here-vaddr 4 + -                             \ rel32
  cc-emit-4le ;

\ cc-emit-jnz-vaddr ( target-vaddr -- )  Emit `0F 85 <rel32>` to absolute target.
\ After emitting `0F 85`, cc-out-pos points at the rel32 slot's first byte.
: cc-emit-jnz-vaddr                               ( target-vaddr -- )
   15 cc-emit-byte                                \ 0F prefix
  133 cc-emit-byte                                \ 85 opcode
  cc-here-vaddr 4 + -                             \ rel32
  cc-emit-4le ;

\ cc-emit-je-vaddr ( target-vaddr -- )  Emit `0F 84 <rel32>` to absolute
\ target.  Mirror of cc-emit-jnz-vaddr; used by switch dispatch.
: cc-emit-je-vaddr                                ( target-vaddr -- )
   15 cc-emit-byte                                \ 0F prefix
  132 cc-emit-byte                                \ 84 opcode
  cc-here-vaddr 4 + -                             \ rel32
  cc-emit-4le ;

```

</details>

<details>
<summary>Jump lists and while loops · lines 103–227</summary>

```forth file=cc/112-cc-stmt.fth
\ ===========================================================================
\ Break / continue fixup-list infrastructure
\ ===========================================================================
\ Each loop maintains TWO linked lists of pending forward-jump fixups: one for
\ break-statements (target = end-of-loop), one for continue-statements (target =
\ continue-point — for-loop step, do-while cond test, while-loop top).
\
\ A node is two cells (16 bytes): { fixup-offset (8), next-pointer (8) }.  The
\ list head is just the variable cc-break-stack-head / cc-continue-stack-head.
\ "0" is the empty-list sentinel.
\
\ When entering a loop, save the outer head on the rstack and reset to 0.  When
\ leaving, walk the list patching each fixup's rel32 to a known target vaddr,
\ then restore the outer head.

variable cc-break-stack-head
variable cc-continue-stack-head
\ Temp slot for cc-walk-and-patch-to-vaddr (avoids deeper stack juggling).
variable cc-fixup-target-tmp
variable cc-for-top-vaddr
variable cc-for-end-fixup
variable cc-for-step-start
variable cc-for-step-end

\ cc-add-fixup-to-list is now defined in 090-cc-emit.fth so 100-cc-expr.fth can
\ reference it from cc-parse-primary's forward-function-rvalue path.

: cc-add-break-fixup                              ( off -- )
  cc-break-stack-head cc-add-fixup-to-list ;

: cc-add-continue-fixup                           ( off -- )
  cc-continue-stack-head cc-add-fixup-to-list ;

\ cc-walk-and-patch-to-vaddr ( head-ptr target-vaddr -- )
\ Walk the linked list head-ptr, patching each fixup's rel32 to point at
\ target-vaddr.
: cc-walk-and-patch-to-vaddr                      ( head target -- )
  cc-fixup-target-tmp !                           ( head )
  begin,
    dup 0 <>
  while,
    \ Stack: ( node-ptr ).  Read the fixup-offset (node[0]).
    dup @                                         ( node off )
    \ rel32 = target - (cc-base-vaddr + off + 4)
    cc-fixup-target-tmp @                         ( node off target )
    over cc-base-vaddr + 4 + -                    ( node off rel32 )
    \ Patch 4 bytes at off with rel32.
    over cc-out-patch-4le                         ( node off )
    drop                                          ( node )
    \ Advance to next node: head := node[8].
    8 + @                                         ( next-node )
  repeat,
  drop ;

\ cc-walk-and-patch-address ( head target-vaddr -- )
\ Walk the linked list head, patching each fixup's 4-byte imm32 to the
\ absolute target vaddr.  Used for forward `mov eax, imm32` sites that
\ load a function's address as an rvalue before the function is defined.
: cc-walk-and-patch-address                       ( head target -- )
  cc-fixup-target-tmp !                           ( head )
  begin,
    dup 0 <>
  while,
    dup @                                         ( node off )
    cc-fixup-target-tmp @                         ( node off target )
    swap cc-out-patch-address                     ( node )
    8 + @                                         ( next-node )
  repeat,
  drop ;

\ cc-walk-and-patch-fixups ( head-ptr -- )  Patch each fixup to current cc-out-pos.
: cc-walk-and-patch-fixups                        ( head -- )
  cc-here-vaddr
  cc-walk-and-patch-to-vaddr ;

\ cc-parse-while ( -- )  'while' already consumed.
\
\ Codegen:
\   <top:>           ; record vaddr; continue-target
\   <eval cond>      ; edx:eax = cond
\   test edx:eax
\   jz   <end>       ; rel32 placeholder
\   <body>           ; break/continue inside emit forward-fixed jmps
\   jmp  <top>       ; absolute via cc-emit-jmp-vaddr
\   <end:>           ; patch jz to here; break-target
\
\ The outer break/continue list heads are saved/restored on the rstack.
\ During the body, both heads are 0 (= empty list); break/continue stmts
\ inside add forward-jmp fixup nodes that we patch at end-of-loop.
: cc-parse-while
  \ Save outer break/continue list heads + loop switch-depth on rstack.
  cc-break-stack-head    @ >r
  cc-continue-stack-head @ >r
  cc-loop-switch-depth   @ >r
  0 cc-break-stack-head    !
  0 cc-continue-stack-head !
  cc-switch-depth @ cc-loop-switch-depth !

  lparen cc-expect-punct-c
  cc-here-vaddr                                   ( top-vaddr )
  cc-parse-expr
  [char] ) cc-expect-punct-c
  cc-emit-test-edx:eax
  cc-emit-jz-rel32-placeholder                    ( top fixup-end )

  \ Park top-vaddr on rstack so it survives the body parse.
  swap >r                                         ( fixup-end ; R: ... top )

  cc-parse-stmt-fwd                             \ body

  \ Continue target = top-vaddr.  Walk continue list (no-op if empty).
  cc-continue-stack-head @ r@ cc-walk-and-patch-to-vaddr

  \ Emit jmp top, then patch jz fixup.
  r> cc-emit-jmp-vaddr                            ( fixup-end )
  cc-patch-rel32-to-here

  \ Break target = here.  Walk break list (no-op if empty).
  cc-break-stack-head @ cc-walk-and-patch-fixups

  \ Restore outer heads.
  r> cc-loop-switch-depth   !
  r> cc-continue-stack-head !
  r> cc-break-stack-head    ! ;

```

</details>

<details>
<summary>For and do-while loops · lines 228–401</summary>

```forth file=cc/112-cc-stmt.fth
\ cc-parse-for ( -- )  'for' already consumed.
\
\ Grammar: 'for' '(' init? ';' cond? ';' step? ')' stmt
\
\ The step expression appears textually BEFORE the body but must execute
\ AFTER it.  We handle this by recording the source range of the step,
\ scanning past the close-paren, parsing the body, then rewinding the lexer
\ to re-parse the step in place after the body.
\
\ Codegen:
\   <init expr (if any)>
\   <top:>
\   <cond expr (if any, else mov edx:eax, 1)>
\   test edx:eax
\   jz   <end>
\   <body>
\   <step expr (if any)>
\   jmp  <top>
\   <end:>
: cc-parse-for
  cc-for-top-vaddr @ >r cc-for-end-fixup @ >r
  cc-for-step-start @ >r cc-for-step-end @ >r
  cc-scope-push
  lparen cc-expect-punct-c

  \ --- Init (optional); declaration scope ends with this loop. ---
  cc-next-token-keep
  [char] ; cc-tok-punct? 0= if,
    cc-type-start? if,
      cc-native-decl-fwd
    else,
      cc-putback-token cc-parse-expr [char] ; cc-expect-punct-c
    then,
  then,

  \ Save outer break/continue heads + loop switch-depth on rstack (after
  \ init, since init runs outside the loop and shouldn't see this loop's
  \ break/continue).
  cc-break-stack-head    @ >r
  cc-continue-stack-head @ >r
  cc-loop-switch-depth   @ >r
  0 cc-break-stack-head    !
  0 cc-continue-stack-head !
  cc-switch-depth @ cc-loop-switch-depth !

  \ Top of loop.
  cc-here-vaddr                                   ( top-vaddr )

  \ --- Cond (optional) ---
  cc-next-token-keep
  tok-kind @ tk-punct = tok-num @ [char] ; = and if,
    \ ';' — empty cond; synthesize an integer value, including its metadata.
    1 cc-emit-mov-edx:eax-imm32 cc-mark-int-value
  else,
    cc-putback-token
    cc-parse-expr
    [char] ; cc-expect-punct-c
  then,

  cc-emit-test-edx:eax
  cc-emit-jz-rel32-placeholder                    ( top fixup-end )
  cc-for-end-fixup !
  cc-for-top-vaddr !

  \ --- Step source-range capture ---
  \ Before scanning forward we must clear any pending putback so the lexer's
  \ next read after we rewind re-tokenises from the new cc-src-pos.
  \ (No putback is in flight here — cc-expect-punct-c above consumed it — but
  \ the assertion is cheap.)
  0 cc-tok-pending !
  cc-src-pos @ cc-for-step-start !
  \ Scan to the matching ')'.  Track depth starting at 1 (we're already
  \ inside the outer for-paren).
  1                                               ( depth )
  begin,
    dup 0 >  cc-eof? 0= and
  while,
    cc-next-token-keep
    lparen cc-tok-punct? if, 1+ then,
    [char] ) cc-tok-punct? if, 1- then,
  repeat,
  drop                                            ( -- )
  \ cc-src-pos is now just past ')'.  step-end = position of ')'.
  cc-src-pos @ 1- cc-for-step-end !

  \ --- Body ---
  cc-parse-stmt-fwd

  \ Continue target = HERE (just before step).  Walk continue list.
  cc-continue-stack-head @ cc-walk-and-patch-fixups

  \ --- Re-parse step at recorded range ---
  \ Save current lexer state, set pos := step-start, len := step-end (so the
  \ tokenizer naturally hits EOF at the close-paren).  After parsing, restore.
  cc-lex-state-size cc-alloc dup cc-lex-mark >r
  cc-src-len @ >r
  cc-for-step-end @ cc-src-len !
  cc-for-step-start @ cc-src-pos !
  \ Clear any pending putback before re-tokenising at the new position.
  0 cc-tok-pending !
  \ Whitespace/comments alone do not make an omitted step an expression.
  cc-skip-ws-and-comments
  cc-src-pos @ cc-src-len @ < if,
    cc-parse-expr
  then,
  \ Restore lexer state.
  r> cc-src-len !
  r> cc-lex-reset

  \ Emit jmp top.
  cc-for-top-vaddr @ cc-emit-jmp-vaddr

  \ Patch jz fixup to current position.
  cc-for-end-fixup @ cc-patch-rel32-to-here

  \ Break target = here.  Walk break list (no-op if empty).
  cc-break-stack-head @ cc-walk-and-patch-fixups

  \ Restore outer heads.
  r> cc-loop-switch-depth   !
  r> cc-continue-stack-head !
  r> cc-break-stack-head    !
  cc-scope-pop
  r> cc-for-step-end ! r> cc-for-step-start !
  r> cc-for-end-fixup ! r> cc-for-top-vaddr ! ;

\ ===========================================================================
\ do-while loop
\ ===========================================================================
\ Codegen:
\   <top:>           ; record vaddr (back-target for jnz)
\   <body>           ; break/continue inside emit forward-fixup jmps
\   <continue-here:> ; walk continue list, patch each to here
\   <eval cond>      ; edx:eax = cond
\   test edx:eax
\   jnz <top>        ; absolute backward branch
\   <break-here:>    ; walk break list, patch each to here
\
\ "do" has already been consumed.  Grammar:  do stmt while ( expr ) ;
: cc-parse-do-while
  \ Save outer break/continue heads + loop switch-depth.
  cc-break-stack-head    @ >r
  cc-continue-stack-head @ >r
  cc-loop-switch-depth   @ >r
  0 cc-break-stack-head    !
  0 cc-continue-stack-head !
  cc-switch-depth @ cc-loop-switch-depth !

  \ Record top-vaddr for the backward jnz.
  cc-here-vaddr >r                                ( ; R: ... top )

  cc-parse-stmt-fwd                             \ body

  \ Continue target = HERE (just before cond test).
  cc-continue-stack-head @ cc-walk-and-patch-fixups

  \ Parse 'while ( expr ) ;'
  kw-while cc-expect-kw-id
  lparen cc-expect-punct-c
  cc-parse-expr
  [char] ) cc-expect-punct-c
  [char] ; cc-expect-punct-c

  cc-emit-test-edx:eax
  r> cc-emit-jnz-vaddr                            \ jnz top

  \ Break target = here.
  cc-break-stack-head @ cc-walk-and-patch-fixups

  \ Restore outer heads.
  r> cc-loop-switch-depth   !
  r> cc-continue-stack-head !
  r> cc-break-stack-head    ! ;

```

</details>

<details>
<summary>Switch, break and continue · lines 402–616</summary>

```forth file=cc/112-cc-stmt.fth
\ ===========================================================================
\ switch / case / default
\ ===========================================================================
\ Codegen layout (single-pass with a deferred dispatch table):
\
\     <eval e>                  ; edx:eax = scrutinee
\     push edi:esi              ; preserve the outer switch's scrutinee
\     mov  edi:esi, edx:eax     ; edi:esi = scrutinee for the rest of the switch
\     jmp  <dispatch>           ; rel32, patched after body parse
\   case-K1-body:               ; vaddr recorded in case-list
\     <stmts>
\     [break: jmp <end-A>]      ; (registered as a break fixup)
\     ... (falls through to next case-body if no break)
\   default-body:               ; (or absent)
\     <stmts>
\     jmp <end-A>               ; fall-through past last case (always emitted)
\   dispatch:
\     cmp edi:esi, K1; je case-K1-body
\     cmp edi:esi, K2; je case-K2-body
\     ...
\     [jmp default-body | jmp <end-A>]
\   end-A:                      ; break fixups + fall-through + no-default land here
\     pop edi:esi               ; restore the outer switch's scrutinee
\   end:
\
\ The break list and the cc-switch-default-vaddr / cc-switch-cases-head state
\ are saved/restored on the rstack across recursion (nested switches and
\ switch-inside-loop and loop-inside-switch all work).

variable cc-switch-cases-head     \ linked list of { K (8), vaddr (8), next (8) }
variable cc-switch-default-vaddr  \ 0 if no default seen
variable cc-switch-type           \ promoted controlling type

\ cc-add-switch-case ( K body-vaddr -- )  Allocate a 24-byte node and prepend
\ it to cc-switch-cases-head.  The list is built in reverse source order;
\ this is fine because the dispatch table semantics are order-independent
\ (duplicate K is illegal C anyway).
: cc-add-switch-case                              ( K vaddr -- )
  24 cc-alloc                                     ( K vaddr node )
  >r                                              ( K vaddr ; R: node )
  r@ 8 + !                                        \ node[8] = vaddr
  r@ !                                            \ node[0] = K
  cc-switch-cases-head @ r@ 16 + !                \ node[16] = old head
  r> cc-switch-cases-head ! ;                     \ head := node

\ Labels are converted to the promoted controlling type (C90 6.6.4.2),
\ so a 32-bit label is sign- or zero-extended exactly as the scrutinee is.
: cc-switch-label                                 ( K -- K' )
  cc-switch-type @ ty-size 4 = if,
    4294967295 and
    cc-switch-type @ ty-unsigned? 0= if,
      dup 2147483648 and if, 4294967296 - then,
    then,
  then, ;

\ cc-switch-case ( -- )  `case` has been consumed inside an open switch.
\ This is the one entry point for every label, whether it sits at the top
\ of the switch body or nested in a statement within it (C90 6.6.4.2 lets
\ a label appear anywhere in the body): read the constant, convert it to
\ the promoted controlling type, require ':' (170), and record it here.
: cc-switch-case                                  ( -- )
  cc-parse-const cc-switch-label                  ( K )
  cc-next-token-keep
  [char] : cc-tok-punct? 0= if, 170 cc-die then,
  cc-here-vaddr cc-add-switch-case ;

\ cc-switch-default ( -- )  `default` has been consumed: require ':' and
\ record the current vaddr as the switch's default.
: cc-switch-default                               ( -- )
  [char] : cc-expect-punct-c
  cc-here-vaddr cc-switch-default-vaddr ! ;

\ A label outside signed-32 range needs all 64 bits: load it into edx:eax,
\ which is free during dispatch, and compare registers.  Every other
\ label keeps the imm32 form.
: cc-emit-switch-compare                          ( K -- )
  dup 2147483648 + 4294967296 / if,
    cc-emit-mov-edx:eax-imm64 cc-emit-cmp-edi:esi-edx:eax
    exit,
  then,
  cc-emit-cmp-edi:esi-imm32 ;

\ cc-emit-switch-dispatch ( -- )  Walk cc-switch-cases-head, emitting
\ `cmp edi:esi, K; je <body-vaddr>` for each entry.  Order is reverse of source,
\ which is semantically irrelevant for switch/case.
: cc-emit-switch-dispatch                         ( -- )
  cc-switch-cases-head @                          ( node )
  begin,
    dup 0 <>
  while,
    dup @                                         ( node K )
    cc-emit-switch-compare                        \ cmp edi:esi, K
    dup 8 + @                                     ( node body-vaddr )
    cc-emit-je-vaddr                              \ je <body-vaddr>
    16 + @                                        \ next
  repeat,
  drop ;

\ cc-parse-switch ( -- )  'switch' already consumed by cc-parse-stmt.
\ Grammar:  switch ( expr ) { (case CONSTANT : | default : | stmt)* }
\ The body is a single compound statement; we parse it inline rather than
\ via cc-parse-compound so that case/default can be intercepted.
: cc-parse-switch
  \ Save outer state on rstack.
  cc-switch-cases-head    @ >r
  cc-switch-default-vaddr @ >r
  cc-break-stack-head     @ >r
  cc-switch-type          @ >r
  0 cc-switch-cases-head    !
  0 cc-switch-default-vaddr !
  0 cc-break-stack-head     !

  \ '(' expr ')'
  lparen cc-expect-punct-c
  cc-parse-expr                                   \ edx:eax = scrutinee
  cc-last-expr-type @ cc-unary-type cc-switch-type !
  [char] ) cc-expect-punct-c

  \ Save the outer edi:esi, then load the switch expression's value.
  \ Count this level for return and continue (cc-emit-switch-unwind)
  \ and for jumps between switch depths (cc-native-goto-adjust).
  cc-emit-push-edi:esi
  cc-emit-mov-edi:esi-edx:eax
  1 cc-switch-depth +!

  \ Forward jmp to the dispatch table (emitted after the body).
  cc-emit-jmp-rel32-placeholder                   ( jmp-to-dispatch )
  >r

  \ '{' (case|default|stmt)* '}'
  [char] { cc-expect-punct-c
  cc-scope-push

  begin,
    cc-next-token-keep
    \ Stop on '}'.
    tok-kind @ tk-punct = tok-num @ [char] } = and 0=
  while,
    \ Three sub-cases: 'case' CONSTANT ':', 'default' ':', or generic stmt.
    tok-kind @ tk-kw = tok-kw-id @ kw-case = and if,
      \ 'case' has been consumed; the label is a constant expression
      \ (cc-parse-const): a number, a character, an enum constant, -1 ...
      cc-switch-case
    else,
      tok-kind @ tk-kw = tok-kw-id @ kw-default = and if,
        \ 'default' has been consumed.
        cc-switch-default
      else,
        \ Generic statement — put back, parse it as one.
        cc-putback-token
        cc-parse-stmt-fwd
      then,
    then,
  repeat,
  \ '}' was consumed by the loop test.

  \ Fall-through past the last case-body must skip the dispatch table and
  \ land at end-A.  Emit a jmp placeholder and register it in the break list
  \ so it gets patched together with the rest.
  cc-emit-jmp-rel32-placeholder
  cc-add-break-fixup

  \ Patch the initial jmp-to-dispatch to land here (start of dispatch table).
  r> cc-patch-rel32-to-here                       ( -- )

  \ Emit the dispatch chain.
  cc-emit-switch-dispatch

  \ After the dispatch chain: if there's a default, jump to it; otherwise
  \ register a final jmp to end-A (no case matched, no default).
  cc-switch-default-vaddr @ 0 <> if,
    cc-switch-default-vaddr @ cc-emit-jmp-vaddr
  else,
    cc-emit-jmp-rel32-placeholder
    cc-add-break-fixup
  then,

  \ end-A: walk break list, patching each fixup to here.
  cc-break-stack-head @ cc-walk-and-patch-fixups

  \ Restore outer edi:esi; the switch is closed again.
  cc-emit-pop-edi:esi
  cc-switch-depth @ 1- cc-switch-depth !

  \ Restore outer state.
  r> cc-switch-type          !
  r> cc-break-stack-head     !
  r> cc-switch-default-vaddr !
  r> cc-switch-cases-head    !
  cc-scope-pop ;

\ ===========================================================================
\ break / continue statements
\ ===========================================================================
\ Each emits a forward-jmp placeholder and prepends its rel32-fixup-offset to
\ the innermost loop's break or continue list.  The enclosing loop walks the
\ list at end-of-loop, patching each fixup's rel32 to the appropriate target.
\
\ cc-parse-break-stmt ( -- )  "break" already consumed by cc-parse-stmt.
\ NB: detecting "break outside any loop" requires a depth counter.  This
\ compiler assumes break/continue appear in valid loop or switch contexts.
: cc-parse-break-stmt
  [char] ; cc-expect-punct-c
  cc-emit-jmp-rel32-placeholder                   ( fixup-offset )
  cc-add-break-fixup ;

\ cc-parse-continue-stmt ( -- )  "continue" already consumed.
\ Unwind the scrutinee pushes of any switches between here and the loop
\ being continued before jumping out of them.
: cc-parse-continue-stmt
  [char] ; cc-expect-punct-c
  cc-switch-depth @ cc-loop-switch-depth @ - cc-emit-switch-unwind
  cc-emit-jmp-rel32-placeholder                   ( fixup-offset )
  cc-add-continue-fixup ;

```

</details>

The comment above `cc-peek-after-is-colon?` in the next listing
gets the token positions wrong. Trace both paths in the code.

- In `x: return 42;` the test has already consumed `:`. The next
  statement starts at `return`.
- In `x = 42;` the test rewinds to just after `x`. The current
  token is `x` and the pending flag is clear. The first word
  in `cc-parse-expr-stmt` puts `x` back for the expression parser.

<details>
<summary>Labels, goto and statement selection · lines 617–812</summary>

```forth file=cc/112-cc-stmt.fth
\ ===========================================================================
\ Label table (per-function) + goto / label definition
\ ===========================================================================
\ Labels are function-local.  We use parallel arrays similar to cc-sym, sized
\ for 64 labels.  The count resets on function entry.
\
\ Five arrays share the same label id. The first two give the name's
\ address in cc-src-buf and its length. The third gives the label's
\ virtual address, or zero until the definition. The fourth holds the
\ head of the list of forward jumps, or zero for an empty list. The
\ last records the switch depth at the definition.

64 constant cc-label-cap
create cc-label-name-addr cc-label-cap 8 * allot
create cc-label-name-len cc-label-cap 8 * allot
create cc-label-vaddr cc-label-cap 8 * allot
create cc-label-fixup cc-label-cap 8 * allot
create cc-label-switch-depth cc-label-cap 8 * allot
variable cc-label-count

\ Each table is indexed with cell[] (010).
: cc-label-vaddr-of   cc-label-vaddr cell[] @ ;              \ ( id -- vaddr )
: cc-label-set-vaddr  cc-label-vaddr cell[] ! ;              \ ( v id -- )
: cc-label-fixups     cc-label-fixup cell[] ;                \ ( id -- list-cell )

\ cc-label-find ( name-addr name-len -- id-or-neg1 )  Newest first, like
\ cc-sym-find; cc-name-find (030) does the walk.
: cc-label-find
  cc-label-name-addr cc-label-name-len cc-label-count @ cc-name-find ;

\ cc-label-create ( name-addr name-len -- id )  Append a new label entry.
\ Initial vaddr=0 (undefined), fixup=0 (no forward refs yet).
: cc-label-create                                 ( a u -- id )
  cc-label-count @ 1+ cc-label-cap 171 cc-check-cap
  cc-label-count @                                ( a u id )
  >r                                              \ R: id
  r@ cc-label-name-len  cell[] !                  \ store len
  r@ cc-label-name-addr cell[] !                  \ store addr
  0 r@ cc-label-set-vaddr                         \ vaddr := 0
  0 r@ cc-label-fixups !                          \ empty list
  0 r@ cc-label-switch-depth cell[] !              \ initial depth
  1 cc-label-count +!
  r> ;

\ cc-label-find-or-create ( name-addr name-len -- id )
\ Look up by name; if not found, append a new entry.
: cc-label-find-or-create                         ( a u -- id )
  2dup cc-label-find                              ( a u id )
  dup 0 >= if,
    \ Found.  Discard name args, keep id.
    >r 2drop r>
  else,
    drop                                          ( a u )
    cc-label-create
  then, ;

\ cc-define-label ( name-addr name-len -- )
\ Record the label's current virtual address and switch depth.
\ Dies with code 172 on a duplicate definition.
: cc-define-label                                 ( a u -- )
  cc-label-find-or-create                         ( id )
  \ Reject duplicates.
  dup cc-label-vaddr-of 0 <> if,
    172 cc-die
  then,
  \ Set vaddr.
  >r                                              ( ; R: id )
  cc-here-vaddr r@ cc-label-set-vaddr
  cc-switch-depth @ r@ cc-label-switch-depth cell[] !
  \ Forward gotos use end-of-function switch-stack trampolines.
  r> drop ;

\ For a known label, adjust the saved pairs and emit E9 rel32.
\ For a forward goto, save a 24-byte entry with the patch offset,
\ source depth and link to the next entry. After the epilogue,
\ cc-native-finish-gotos patches each jump to a short sequence that
\ adjusts the stack and jumps to the label.
\ See cc-parse-goto-stmt below for the two paths.
: cc-native-goto-adjust ( source-depth target-depth -- )
  - dup 0< if,
    0 swap -
    begin, dup while, cc-emit-push-edi:esi 1- repeat, drop
  else, cc-emit-switch-unwind then, ;
: cc-native-goto-fixup ( label-id patch-offset -- )
  24 cc-alloc >r r@ !
  cc-switch-depth @ r@ 8 + !
  dup cc-label-fixups @ r@ 16 + !
  r> swap cc-label-fixups ! ;
: cc-native-finish-gotos
  0
  begin, dup cc-label-count @ < while,
    dup cc-label-fixups @
    begin, dup while,
      over cc-label-vaddr-of 0= if, 174 cc-die then,
      dup @ cc-patch-rel32-to-here
      dup >r 8 + @ over cc-label-switch-depth cell[] @
      r> swap >r swap r>
      cc-native-goto-adjust
      over cc-label-vaddr-of cc-emit-jmp-vaddr
      16 + @
    repeat, drop 1+
  repeat, drop ;

: cc-parse-goto-stmt
  cc-next-token-keep
  tok-kind @ tk-ident <> if,
    173 cc-die
  then,
  tok-str-addr @ tok-str-len @ cc-label-find-or-create   ( id )
  dup cc-label-vaddr-of if,
    cc-switch-depth @ over cc-label-switch-depth cell[] @
    cc-native-goto-adjust
    cc-label-vaddr-of cc-emit-jmp-vaddr
  else,
    cc-emit-jmp-rel32-placeholder cc-native-goto-fixup
  then,
  [char] ; cc-expect-punct-c ;

\ ===========================================================================
\ One-token lookahead used to detect "IDENT :" label definitions.
\ ===========================================================================
\ The putback layer (cc-tok-pending) only buffers one token.  To peek TWO
\ tokens ahead we mark the lexer state in cc-peek-mark, read one fresh token,
\ and either commit (if it confirms a label) or reset to the mark (if not).

\ cc-peek-after-is-colon? ( -- f )
\ Caller has already consumed one token (e.g. IDENT) into tok-* via
\ cc-next-token-keep.  This peeks the FOLLOWING token without consuming.
\ Returns -1 iff that token is the punctuation ':'.
\
\ If the answer is true, the caller should also consume the colon (it has
\ been read into tok-* and cc-tok-pending=0 — i.e. it's "current").
\ If false, this word restores everything so the IDENT remains pending.
: cc-peek-after-is-colon?
  cc-peek-mark cc-lex-mark
  cc-next-token
  tok-kind @ tk-punct = tok-num @ [char] : = and
  dup 0= if,
    \ Not a colon — rewind.
    cc-peek-mark cc-lex-reset
  then, ;

\ cc-parse-expr-stmt ( -- )  An expression statement `e ;`.  The token
\ that starts it has been read, so it goes back first.
: cc-parse-expr-stmt
  cc-putback-token
  cc-parse-expr
  [char] ; cc-expect-punct-c ;

\ cc-parse-ident-stmt ( -- )  A statement that starts with an identifier:
\ a label definition if a ':' follows, an expression statement otherwise.
: cc-parse-ident-stmt
  tok-str-addr @ tok-str-len @                    ( a u )
  cc-peek-after-is-colon? if,
    cc-define-label
    cc-parse-stmt-fwd
    exit,
  then,
  2drop
  cc-parse-expr-stmt ;

\ cc-parse-stmt ( -- )  Dispatch on the leading token: one line per kind of
\ statement, each returning with exit, once its parser has run.  Silently
\ skip any leading storage-class / type-qualifier keywords (static,
\ extern, const, volatile, ...).  A lone ';' is the empty statement.  A
\ declaration goes to cc-native-decl-fwd (115-cc-native.fth).
: cc-parse-stmt
  cc-skip-storage-quals
  cc-next-token-keep
  kw-case cc-tok-kw? if,
    cc-switch-depth @ 0= if, 170 cc-die then,
    cc-switch-case cc-parse-stmt-fwd exit,
  then,
  kw-default cc-tok-kw? if,
    cc-switch-depth @ 0= if, 170 cc-die then,
    cc-switch-default cc-parse-stmt-fwd exit,
  then,
  cc-type-start? kw-typedef cc-tok-kw? or if,
    cc-native-decl-fwd exit,
  then,
  [char] ;    cc-tok-punct? if, exit, then,           \ the empty statement
  kw-return   cc-tok-kw? if, cc-parse-return            exit, then,
  kw-if       cc-tok-kw? if, cc-parse-if                exit, then,
  kw-while    cc-tok-kw? if, cc-parse-while             exit, then,
  kw-for      cc-tok-kw? if, cc-parse-for               exit, then,
  kw-do       cc-tok-kw? if, cc-parse-do-while          exit, then,
  kw-switch   cc-tok-kw? if, cc-parse-switch            exit, then,
  kw-break    cc-tok-kw? if, cc-parse-break-stmt        exit, then,
  kw-continue cc-tok-kw? if, cc-parse-continue-stmt     exit, then,
  kw-goto     cc-tok-kw? if, cc-parse-goto-stmt         exit, then,
  [char] {    cc-tok-punct? if, cc-parse-compound       exit, then,
  tok-kind @ tk-ident = if, cc-parse-ident-stmt exit, then,
  cc-parse-expr-stmt ;

\ Fill in the forward reference now that cc-parse-stmt is defined.
' cc-parse-stmt is cc-parse-stmt-fwd
```

</details>

</details>
