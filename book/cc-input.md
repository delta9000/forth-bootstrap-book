# From files to tokens

The program we just compiled is short enough to keep in view.

```c
int main(void) { return 42; }
```

Follow the two digits in `42`. At first they occupy two bytes in a file.
Three readers will handle them. The preprocessor expands names in the
text, the lexer groups bytes into tokens, and the parser decides what the
tokens mean together. Why keep the digits once the lexer knows the value?

## Read just enough

Count from zero in the line above. The `4` is at byte 24, the `2` at
25 and the semicolon at 26. When the lexer stops reading a number,
where should it leave the reader? If it silently discarded the
semicolon, the statement parser would see the closing brace instead.

The lexer can **look** at a byte with `cc-peek-char` and **take**
it with `cc-next-char`. Start with zero, multiply by ten and add
the value of each digit. Here is the entire decimal loop.

```forth excerpt=cc/050-cc-lex.fth lines=267-278
: cc-lex-number-dec
  [lit] 0
  begin,
    cc-eof? 0=
    cc-peek-char digit? and
  while,
    [lit] 10 *
    cc-peek-char [char] 0 - +
    cc-next-char drop
  repeat,
  tok-num !
  tk-num tok-kind ! ;
```

In this definition `[lit] 10` supplies the number 10.
The word `[char] 0` supplies the character code for the digit zero. Subtract
that code from the code for `4` to get the number 4. The word
`digit?` tests whether a byte is a decimal digit. The loop continues
while we have input and the next byte passes that test.

| Next byte | Value before | Action | Next position |
|---|---:|---|---:|
| `4` | 0 | Take it. Keep 0 × 10 + 4. | 25 |
| `2` | 4 | Take it. Keep 4 × 10 + 2. | 26 |
| `;` | 42 | Stop. Save 42 in `tok-num`. | 26 |

`cc-next-char drop` advances the position and discards the copy of
the byte we already inspected. The enclosing word `cc-lex-number` also
handles suffixes and records where the spelling starts and ends.

## Keep the right facts

The lexer reuses a small set of cells. **Read the kind first.** That
tells you which other cells describe this token. Reading new text can
give an old field a different job.

| Text | Kind | What to read |
|---|---|---|
| `return` | `tk-kw` | `tok-kw-id` is `kw-return`. |
| `42` | `tk-num` | `tok-num` is 42. The spelling occupies two bytes. |
| `;` | `tk-punct` | `tok-num` is now 59, the ASCII code for `;`. |

Change `42` to `42U`. Which fields would tell the two tokens apart?

<details>
<summary>Check your prediction</summary>

Both have kind `tk-num` and value 42. The second spelling has length
three and ends with `U`. The compiler needs that letter to choose
an unsigned type. It can recover it from the slice of `cc-src-buf`
starting at `tok-str-addr` and extending for `tok-str-len` bytes.

</details>

## Give one token back

The expression parser has a problem. After `42` it might see `+`,
which would continue the expression, or `;`, which belongs to the
statement. How could it look ahead without losing the next token?

It already has the token in those cells. One more bit of information
will do. **Is this token still waiting for someone to take it?**

```forth excerpt=cc/050-cc-lex.fth lines=650-660
: cc-next-token-keep
  cc-tok-pending @ if,
    [lit] 0 cc-tok-pending !
  else,
    cc-next-token
  then, ;

\ cc-putback-token ( -- )  Mark the current tok-* as still-pending so the
\ next cc-next-token-keep returns it without advancing.
: cc-putback-token
  true cc-tok-pending ! ;
```

After reading the semicolon the byte position is 27. Putting it back
sets the pending flag. The next `cc-next-token-keep` clears that flag
and keeps the token. The position is still 27. This also works when
several parts of the parser take turns looking at the same semicolon.

## Where the text lives

Why is it safe to save just an address and length for the spelling?
Remember how the Forth reader could overwrite `dup` with `+`. The C
lexer has a different arrangement.

`tests/cc/job.fth` registers the C file by name. This matters on
builder-hex0, where descriptor zero carries the boot commands.
`cc-load-files` appends the named files to `cc-in-buf` in order, without
inserting a separator. If one file ends with `ret` and the next starts
with `urn`, the preprocessor sees `return`.

`cc-read-all` requires a byte of spare room. At exactly the capacity,
it would take another read to distinguish a complete file from a prefix
of a longer one. The loader refuses both with error 20. The preprocessor
gets a separate, larger buffer for the result. Once it finishes, the
lexer can refer to any spelling by address and length for the rest of
the compilation.

## Follow a macro through two replacements

A `#define` records a name and its replacement text. What number reaches
the lexer in this version?

```c example=compiler status=42
#define ANSWER VALUE
#define VALUE 42
int main(void) { return ANSWER; }
```

`cc-pp-ident` finds `ANSWER` and `cc-pp-expand-object` scans its body
again. That scan sees `VALUE`, which expands to `42`. The newlines from
the two directives remain, so the function is still on line 3.

What keeps `#define X X` from expanding forever? A macro is busy while
the preprocessor scans its body. The inner `X` gets copied with a mark in
a separate buffer that keeps that occurrence from expanding on a later
scan. A fresh `X` elsewhere can still expand.

Cover the macro definitions. At the moment the lexer reads `42`,
how much of that history does it need? For this number it needs
only the resulting spelling and value. Next, see how
[the spelling decides the type](cc-types.md#count-bytes-on-the-target).

## Source for input, preprocessing and tokens

<details>
<summary>cc/030-cc-io.fth · Input and output</summary>

<details>
<summary>Reading files and tracking the source position · lines 1–81</summary>

```forth file=cc/030-cc-io.fth
\ 030-cc-io.fth — Input and source buffers, output-buffer emitter, file I/O
\ wrappers, and a few helpers shared by the preprocessor, lexer and symbol
\ table.  Loaded after 010-lib.fth and 020-cc-arena.fth.
\
\ Four responsibilities:
\   A. Read the input files into the 1 MiB cc-in-buf.  The preprocessor (040) turns
\      it into the 2 MiB cc-src-buf, which the lexer walks via peek/next.
\   B. Accumulate the output ELF into cc-out-buf via emit-byte / 4le / 8le
\      with patch-byte / patch-4le for back-fixups.
\   C. Share identifier classifiers, cell[], cc-name-find and workspace allocation.
\   D. Collect the input paths. The driver writes the finished output.
\
\ Depends on 010-lib.fth: constant, variable, create, allot, [lit], if,/then,/else,,
\   begin,/while,/repeat,, exit,, +, -, /, =, >, >=, 0=, 0<, +!, !, @, c!, c@,
\   drop, dup, over, swap, >r, r@, r>, read, write, open, close, bytes-eq;
\   020-cc-arena.fth: cc-src-pos, cc-src-line, cc-die, cc-check-cap.

\ ===========================================================================
\ A. Input buffer, source buffer + reader
\ ===========================================================================

\ cc-in-buf holds the input files exactly as read; nothing but the preprocessor reads it.
1048576 constant cc-in-cap
create cc-in-buf cc-in-cap allot
variable cc-in-len

\ cc-src-buf holds the preprocessed source the lexer reads: #include'd files
\ spliced in, directives blanked. Its capacity is twice the raw one.  The
\ reader's cursor is in the lexer's state block (020-cc-arena.fth).
2097152 constant cc-src-cap
create cc-src-buf cc-src-cap allot
variable cc-src-len

\ cc-src-init ( -- )  Empty the source buffer and rewind the reader.
: cc-src-init
  0 cc-src-len !
  0 cc-src-pos !
  1 cc-src-line ! ;

\ cc-read-all ( fd buf cap code -- n )  Read fd to end of file into buf and
\ return the byte count.  Each read asks for all the room left.  A buffer
\ that fills up dies with code: a full buffer and a longer file look the
\ same, so the data must leave at least one byte of buf unused.
variable cc-ra-fd
variable cc-ra-buf
variable cc-ra-cap
variable cc-ra-code
variable cc-ra-n
: cc-read-all
  cc-ra-code ! cc-ra-cap ! cc-ra-buf ! cc-ra-fd !
  0 cc-ra-n !
  begin,
    cc-ra-fd @  cc-ra-buf @ cc-ra-n @ +  cc-ra-cap @ cc-ra-n @ -  read
    dup 0 >
  while,
    cc-ra-n +!
    cc-ra-n @ 1+ cc-ra-cap @ cc-ra-code @ cc-check-cap   \ full: die
  repeat,
  drop cc-ra-n @ ;

\ cc-eof? ( -- f )  -1 if pos has reached len; 0 otherwise.
: cc-eof?  cc-src-pos @ cc-src-len @ >= ;

\ cc-peek-char ( -- c )  Returns byte at the current position; 0 at EOF.
\ Both arms of if,/else, produce exactly one value, so stack stays balanced.
: cc-peek-char
  cc-eof? if,
    0
  else,
    cc-src-buf cc-src-pos @ + c@
  then, ;

\ cc-next-char ( -- c )  Returns current byte and advances pos.
\ Tracks line number when consuming '\n' (10).
: cc-next-char
  cc-peek-char
  1 cc-src-pos +!
  dup nl = if,
    1 cc-src-line +!
  then, ;

```

</details>

<details>
<summary>Writing and patching bytes, comparing names and loading files · lines 82–235</summary>

```forth file=cc/030-cc-io.fth
\ ===========================================================================
\ B. Output buffer + ELF-aware emit helpers
\ ===========================================================================

\ 1 MiB output cap — fits any reasonable ELF the C-subset compiler emits.
1048576 constant cc-out-cap
create cc-out-buf cc-out-cap allot
variable cc-out-pos

\ cc-out-init ( -- )
: cc-out-init  0 cc-out-pos ! ;

\ cc-emit-byte ( b -- )  Append a byte at cc-out-buf[cc-out-pos++]; die 21
\ if the buffer is full.
: cc-emit-byte
  cc-out-pos @ 1+ cc-out-cap [lit] 21 cc-check-cap
  cc-out-buf cc-out-pos @ + c!
  1 cc-out-pos +! ;

\ x{ hh ... }  Like c{ with cc-emit-byte as the sink. For example,
\ `x{ 31 d2 }` emits xor edx, edx, the same two bytes as
\ `49 cc-emit-byte 210 cc-emit-byte`.
' cc-emit-byte constant cc-emit-byte-xt
: x{  cc-emit-byte-xt hex{ ; immediate

\ cc-emit-4le ( v -- )  Emit low 4 bytes of v in little-endian.
: cc-emit-4le
  dup cc-emit-byte                              \ byte 0
  256 / dup cc-emit-byte                        \ byte 1
  256 / dup cc-emit-byte                        \ byte 2
  256 / cc-emit-byte ;                          \ byte 3

\ cc-emit-8le ( v -- )  Emit all 8 bytes of v in little-endian.
\ Reuses cc-emit-4le for both halves; shifts by 32 between halves.
: cc-emit-8le
  dup cc-emit-4le                                              \ low 4 bytes
  256 / 256 / 256 / 256 /                                      \ shift right 32
  cc-emit-4le ;                                                \ high 4 bytes

\ cc-out-patch-byte ( v offset -- )  Overwrite cc-out-buf[offset] with low byte of v.
: cc-out-patch-byte  cc-out-buf + c! ;

\ cc-out-patch-4le ( v offset -- )  Overwrite 4 bytes at offset (LE).
\ Stash offset on the return stack so we can compute offset+1, +2, +3.
: cc-out-patch-4le
  >r                                                  ( v       ; R: offset )
  dup r@                       cc-out-patch-byte      ( v       ; R: offset )
  256 / dup r@ 1+ cc-out-patch-byte             ( v>>8    ; R: offset )
  256 / dup r@ 2 + cc-out-patch-byte      ( v>>16   ; R: offset )
  256 /     r> 3 + cc-out-patch-byte ;    ( v>>24>>8 popped )

\ ===========================================================================
\ C. Helpers shared by the preprocessor, lexer and symbol table
\ ===========================================================================

\ ident-start? ( c -- f )  letter or '_'.
: ident-start?
  dup alpha?  swap [char] _ = or ;

\ ident-cont? ( c -- f )  ident-start? or digit.
: ident-cont?
  dup ident-start?  swap digit? or ;

\ cell[] ( i arr -- addr )  Address of cell i of an array of 8-byte cells —
\ how every parallel-array table (macros, symbols, ...) is indexed.
: cell[]  swap 8 * + ;

\ cc-name-find ( a u addrs lens count -- i | -1 )  Look the name a u up in
\ a table kept as two parallel arrays, addrs (where each name's bytes are)
\ and lens (how many), of count entries.  Walks from the newest entry to the
\ oldest and returns the first match, so a later entry hides an earlier one
\ of the same name.  The loop index runs down to -1, so "not found" is
\ simply the final index.  The needle waits in globals so the loop body can
\ reach it without deep stack juggling.
variable cc-nf-a
variable cc-nf-u
variable cc-nf-addrs
variable cc-nf-lens
: cc-name-find
  >r  cc-nf-lens ! cc-nf-addrs ! cc-nf-u ! cc-nf-a !
  r> 1-                                          ( i = count-1 )
  begin,
    dup 0< 0=
  while,
    dup cc-nf-lens @ cell[] @  cc-nf-u @ = if,   \ same length?
      dup cc-nf-addrs @ cell[] @  cc-nf-a @  cc-nf-u @
      bytes-eq if, exit, then,                   \ found: return i
    then,
    1-                                           \ i--
  repeat, ;                                      \ not found: i = -1

\ cc-name-hash ( a u -- h )  djb2 over the name, masked to cc-name-buckets.
\ The macro and symbol tables (040, 070) keep their newest entry in a bucket
\ and link the older ones behind it, so a lookup compares only the names
\ that share its hash.
4096 constant cc-name-buckets
: cc-name-hash
  5381 >r
  begin, dup while,
    over c@ r> 33 * + >r
    1- swap 1+ swap
  repeat, 2drop
  r> cc-name-buckets 1- and ;

\ Round the request for brk-alloc to a page after checking the size.
\ Requests are policy constants at callers; this helper never grows a buffer.
: cc-workspace-round ( bytes code -- page-bytes )
  >r dup [lit] 0 <= if, r@ cc-die then,
  dup [lit] 9223372036854771712 > if, r@ cc-die then,
  4095 + 4096 / 4096 * r> drop ;
\ The memory comes from the break (brk-alloc, forth/010-lib.fth, which
\ answers 0 when it cannot give it): builder-hex0 has no mmap.
: cc-workspace-map ( bytes code -- address )
  >r r@ cc-workspace-round brk-alloc
  dup [lit] 0 <= if, r@ cc-die then, r> drop ;

\ ===========================================================================
\ D. The C source files
\ ===========================================================================
\ The C source comes from files named beforehand: builder-hex0's
\ descriptor 0 is the boot disk's command stream and never ends.
\
\ cc-input-file ( zaddr -- )  Add a NUL-terminated path to the list of C
\ source files, at most 8; a ninth dies with 20, the code for input that
\ does not fit.
create cc-input-files  [lit] 64 allot             \ 8 cells
variable cc-input-count
: cc-input-file
  cc-input-count @ 1+ [lit] 8 [lit] 20 cc-check-cap
  cc-input-count @ cc-input-files cell[] !
  [lit] 1 cc-input-count +! ;

\ cc-load-file ( zaddr -- )  Append the file's bytes to cc-in-buf, directly
\ after those already there.  Dies 20 if it cannot be opened or the buffer
\ fills.
: cc-load-file
  [lit] 0 [lit] 0 open                            ( fd )  \ O_RDONLY
  dup 0< if, [lit] 20 cc-die then,
  dup  cc-in-buf cc-in-len @ +  cc-in-cap cc-in-len @ -  [lit] 20 cc-read-all
  cc-in-len +!
  close drop ;

\ cc-load-files ( -- )  Read the listed files into cc-in-buf, in order,
\ with nothing between them.  Rewinds the reader first, so an error here
\ reports line 1.
: cc-load-files
  cc-src-init
  [lit] 0 cc-in-len !
  [lit] 0
  begin, dup cc-input-count @ < while,
    dup cc-input-files cell[] @ cc-load-file
    1+
  repeat,
  drop ;
```

</details>

</details>

<details>
<summary>cc/040-cc-prep.fth · Preprocessor</summary>

<details>
<summary>Output and scratch space · lines 1–186</summary>

```forth file=cc/040-cc-prep.fth
\ 040-cc-prep.fth — the C preprocessor.
\
\ One pass over the raw source, before the lexer sees anything:
\   1. #include "FILE" is looked for relative to its includer, then in the
\      include directories the driver named; <FILE> in those directories.
\   2. #define NAME BODY and #define NAME(PARAMS) BODY record a macro, and
\      #undef NAME forgets it.  Outside directives every identifier is
\      looked up: a macro's name is replaced by its body (for a function-
\      like macro, with the call's arguments put in for the parameters),
\      and the replacement is scanned again for more macros.
\   3. #if, #ifdef, #ifndef, #elif, #else and #endif keep or drop lines;
\      #if and #elif evaluate a constant expression in which
\      `defined NAME` asks whether NAME is a macro.
\   4. #error stops the compiler.  Other directives, #line among them, are
\      dropped.
\   5. Everything else is copied through unchanged.
\
\ Every source line keeps its line number, so cc-die's "line N" is the line
\ of the spliced-together program: a dropped line or directive leaves its
\ newline behind, and the newlines a directive or a macro call spanning
\ several lines swallows are written out right after it.
\
\ The pass reads a region (addr, len, pos) byte by byte and writes to a
\ sink.  The first region is the program in cc-in-buf; an #include pushes
\ the included file as a new region, and a macro expansion pushes the
\ replacement text.  The sink is cc-src-buf, the buffer the lexer reads
\ (030), except while an argument or a replacement is being built in a
\ temporary buffer.
\
\ Depends on 010-lib.fth (open/close, digit?, bytes-eq, control flow),
\ 020-cc-arena.fth (cc-src-line, cc-die, cc-check-cap) and 030-cc-io.fth
\ (cc-in-buf, cc-src-buf, cc-src-init, cc-read-all, ident-start?/ident-cont?,
\ cell[], cc-name-find).  #if's expression evaluator comes from
\ 100-cc-expr.fth, through the deferred word cc-pp-eval.

\ ===========================================================================
\ The sink
\ ===========================================================================
\ Where output bytes go: one 4-cell block, so a sink can be parked and
\ restored by copying the block.

create cc-pp-sink  [lit] 32 allot
cc-pp-sink             constant cc-pp-out          \ buffer address
cc-pp-sink [lit]  8 +  constant cc-pp-out-pos      \ bytes written so far
cc-pp-sink [lit] 16 +  constant cc-pp-out-cap      \ buffer size
cc-pp-sink [lit] 24 +  constant cc-pp-out-code     \ die code when it fills

\ The flags that mark tokens unavailable for expansion are kept outside
\ the C text, one shadow byte per text byte; cc-pp-out-flags is the shadow
\ of the current sink's buffer, or 0 if that buffer has none.
variable cc-pp-out-flags

\ ===========================================================================
\ Scratch space for temporary text
\ ===========================================================================
\ A macro call's arguments and its replacement are built here, in temporary
\ sinks allocated from the top of a stack.  A temp buffer being written
\ owns cc-pp-temp-cap bytes; once finished it keeps only its text.  Each
\ macro call gives back everything it took when it is done.

[lit] 2097152 constant cc-pp-scratch-cap          \ 2 MiB
create cc-pp-scratch  cc-pp-scratch-cap allot
variable cc-pp-scratch-top                        \ first free byte
[lit] 65536 constant cc-pp-temp-cap               \ one temp buffer's room

\ A copied identifier that encountered a disabled macro remains unavailable
\ during every later argument/replacement rescan. One shadow byte per text
\ byte retains that token property without changing spelling or line counts.
\ Only scratch and final-source sinks can contain expanded tokens; raw input,
\ includes and stored replacement bodies have no such flags.
variable cc-pp-flags-base
: cc-pp-flag-address ( address -- shadow-address-or-zero )
  cc-pp-flags-base @ 0= if, drop [lit] 0 exit, then,
  dup cc-pp-scratch >= over cc-pp-scratch cc-pp-scratch-cap + < and if,
    cc-pp-scratch - cc-pp-flags-base @ + exit,
  then,
  dup cc-src-buf >= over cc-src-buf cc-src-cap + < and if,
    cc-src-buf - cc-pp-flags-base @ cc-pp-scratch-cap + + exit,
  then, drop [lit] 0 ;
: cc-pp-unavailable? ( address -- flag )
  cc-pp-flag-address dup if, c@ then, ;
\ cc-pp-select-flags ( -- )  Point cc-pp-out-flags at the shadow of the
\ sink that has just become current.
: cc-pp-select-flags
  cc-pp-out @ cc-pp-flag-address cc-pp-out-flags ! ;

\ ===========================================================================
\ Writing to the sink
\ ===========================================================================

\ cc-prep-emit-byte ( b -- )  Append b to the sink; die with the sink's
\ code if it is full.  Counts lines as it goes, so a failure during the
\ pass reports the line of the output it had reached.
: cc-prep-emit-byte
  cc-pp-out-pos @ 1+ cc-pp-out-cap @ cc-pp-out-code @ cc-check-cap
  cc-pp-out-flags @ if, [lit] 0 cc-pp-out-flags @ cc-pp-out-pos @ + c! then,
  dup cc-pp-out @ cc-pp-out-pos @ + c!
  [lit] 1 cc-pp-out-pos +!
  nl = if, [lit] 1 cc-src-line +! then, ;

\ cc-pp-copy-marked-byte ( address -- )  Append the byte at address, and
\ carry its unavailable flag over to the sink's shadow byte.
: cc-pp-copy-marked-byte ( address -- )
  dup cc-pp-unavailable? >r c@ cc-prep-emit-byte
  r> cc-pp-out-flags @ 0= 0= and if,
    true cc-pp-out-flags @ cc-pp-out-pos @ + 1- c!
  then, ;

\ cc-pp-emit-bytes ( a u -- )  Append u bytes from a.
: cc-pp-emit-bytes
  begin, dup while,
    over cc-pp-copy-marked-byte
    1- swap 1+ swap
  repeat,
  2drop ;

\ cc-pp-copy4 ( src dst -- )  Copy one 4-cell block (a sink).
: cc-pp-copy4
  [lit] 32
  begin, dup while,
    [lit] 8 -                                    ( src dst off )
    >r  over r@ + @  over r@ + !  r>
  repeat,
  drop 2drop ;

\ Parked sinks, innermost last.  Every sink parked here but the first
\ two (the source buffer and the macro pool, §2) belongs to a temp
\ buffer, and each temp buffer takes cc-pp-temp-cap bytes of the scratch
\ area above, so the scratch runs out (code 43) before this stack could:
\ it has room for as many temp buffers as the scratch holds, plus two.
[lit] 34 constant cc-pp-sinks-cap
create cc-pp-sinks  cc-pp-sinks-cap [lit] 32 * allot
variable cc-pp-sink-depth

\ cc-pp-sink-push ( addr pos cap code -- )  Park the current sink and make
\ a new one.
: cc-pp-sink-push
  cc-pp-sink  cc-pp-sink-depth @ [lit] 32 * cc-pp-sinks +  cc-pp-copy4
  [lit] 1 cc-pp-sink-depth +!
  cc-pp-out-code ! cc-pp-out-cap ! cc-pp-out-pos ! cc-pp-out !
  cc-pp-select-flags ;

\ cc-pp-sink-pop ( -- )  Resume writing to the most recently parked sink.
: cc-pp-sink-pop
  [lit] 1 cc-pp-sink-depth -!
  cc-pp-sink-depth @ [lit] 32 * cc-pp-sinks +  cc-pp-sink  cc-pp-copy4
  cc-pp-select-flags ;

\ cc-pp-flags-init ( -- )  Get the shadow bytes, once: one for each byte
\ of the scratch area, then one for each byte of the source buffer.
: cc-pp-flags-init
  [lit] 0 cc-pp-out-flags !
  cc-pp-flags-base @ 0= if,
    cc-pp-scratch-cap cc-src-cap + [lit] 43 cc-workspace-map
    cc-pp-flags-base !
  then,
  cc-pp-select-flags ;
\ A paste containing an unavailable token needs token-level placemarker
\ rules beyond this text engine. Reject it instead of re-expanding a token
\ or leaking metadata into its spelling. Ordinary paste operands are intact.
: cc-pp-paste-bytes ( address count -- )
  2dup begin, dup while,
    over cc-pp-unavailable? if, [lit] 47 cc-die then,
    swap 1+ swap 1-
  repeat, 2drop cc-pp-emit-bytes ;

\ cc-pp-scratch-alloc ( n -- a )  Take n bytes; die 43 if they aren't
\ there (macro calls nested some 32 deep inside each other's arguments).
: cc-pp-scratch-alloc
  cc-pp-scratch-top @ swap over +                  ( a new-top )
  dup cc-pp-scratch - cc-pp-scratch-cap [lit] 43 cc-check-cap
  cc-pp-scratch-top ! ;

\ cc-pp-temp-begin ( -- )  Park the sink; write to a new temp buffer.  A
\ temp buffer that fills dies with 37.
: cc-pp-temp-begin
  cc-pp-temp-cap cc-pp-scratch-alloc  [lit] 0  cc-pp-temp-cap  [lit] 37
  cc-pp-sink-push ;

\ cc-pp-temp-end ( -- a u )  Finish the temp buffer: answer its text, give
\ back the room it did not use, and resume the parked sink.
: cc-pp-temp-end
  cc-pp-out @ cc-pp-out-pos @                      ( a u )
  2dup + cc-pp-scratch-top !
  cc-pp-sink-pop ;

```

</details>

<details>
<summary>Macro table, input regions and newlines · lines 187–358</summary>

```forth file=cc/040-cc-prep.fth
\ ===========================================================================
\ The macro table
\ ===========================================================================
\ Parallel arrays indexed by macro number (cell[], 030).  A macro's name
\ and body are copied into cc-macro-pool: the source they came from may be
\ an include-pool slot that the next #include at that depth overwrites.
\   name-addr / name-len  the name; #undef sets the length to 0, so the
\                         entry can never match again
\   body-addr / body-len  the replacement text.  In a function-like macro's
\                         body ordinary parameter k is encoded as 1, k.
\                         #k is encoded as 2, k and ## as 3.
\   params                -1 for an object-like macro; else how many
\                         parameters the function-like macro has
\   busy                  -1 while the macro's own replacement is being
\                         scanned: a macro met inside itself is not
\                         expanded again, so no expansion loops.


[lit] 4096 constant cc-macro-cap
create cc-macro-name-addr cc-macro-cap [lit] 8 * allot
create cc-macro-name-len cc-macro-cap [lit] 8 * allot
create cc-macro-body-addr cc-macro-cap [lit] 8 * allot
create cc-macro-body-len cc-macro-cap [lit] 8 * allot
create cc-macro-params cc-macro-cap [lit] 8 * allot
create cc-macro-busy cc-macro-cap [lit] 8 * allot
variable cc-macro-count

[lit] 262144 constant cc-macro-pool-cap           \ 256 KiB
create cc-macro-pool  cc-macro-pool-cap allot
variable cc-macro-pool-pos

[lit] 4608 constant cc-macro-direct-cap
\ The selectors that switch these arrays follow the include pool below.

\ cc-pp-to-pool ( -- )  Make the macro pool the sink (die 35 when full).
: cc-pp-to-pool
  cc-macro-pool cc-macro-pool-pos @
  cc-macro-pool-cap [lit] 35
  cc-pp-sink-push ;

\ cc-pp-from-pool ( -- )  Keep what was written to the pool; resume the
\ parked sink.
: cc-pp-from-pool
  cc-pp-out-pos @ cc-macro-pool-pos !
  cc-pp-sink-pop ;

\ cc-pp-pool-copy ( a u -- a' u )  Copy u bytes into the pool.
: cc-pp-pool-copy
  cc-macro-pool cc-macro-pool-pos @ + >r          ( a u ; R: a' )
  cc-pp-to-pool  dup >r cc-pp-emit-bytes  cc-pp-from-pool
  r> r> swap ;

\ Lookup goes through a hash table (cc-name-hash, 030): cc-macro-bucket
\ holds, per bucket, one more than the index of the newest macro whose name
\ hashes there (0 for none), and cc-macro-hnext links each macro to the
\ next older one in its bucket (-1 at the end), so a chain is walked
\ newest-first.
create cc-macro-bucket  cc-name-buckets [lit] 8 * allot
create cc-macro-hnext   cc-macro-direct-cap [lit] 8 * allot

\ cc-macro-hash-reset ( -- )  Empty every bucket (with cc-macro-count 0).
: cc-macro-hash-reset
  [lit] 0 begin, dup cc-name-buckets < while,
    [lit] 0 over cc-macro-bucket cell[] !  1+
  repeat, drop ;
cc-macro-hash-reset

\ cc-macro-link ( i -- )  Put macro i, whose name is filed, at the head of
\ its bucket.
: cc-macro-link
  >r
  r@ cc-macro-name-addr cell[] @  r@ cc-macro-name-len cell[] @  cc-name-hash
  dup cc-macro-bucket cell[] @ 1-  r@ cc-macro-hnext cell[] !
  r> 1+ swap cc-macro-bucket cell[] ! ;

\ cc-macro-record ( name-a name-u body-a body-u params -- )  Add an entry
\ whose name and body already sit in the pool.  Dies with code 34 if the
\ table already holds cc-macro-cap macros.
: cc-macro-record
  cc-macro-count @ 1+
  cc-macro-cap [lit] 34 cc-check-cap
  cc-macro-count @ >r
  r@ cc-macro-params    cell[] !
  r@ cc-macro-body-len  cell[] !
  r@ cc-macro-body-addr cell[] !
  r@ cc-macro-name-len  cell[] !
  r@ cc-macro-name-addr cell[] !
  r@ cc-macro-link
  [lit] 0 r> cc-macro-busy cell[] !
  [lit] 1 cc-macro-count +! ;

\ cc-macro-find ( a u -- i | -1 )  The newest macro named a u, so a later
\ #define of the same name wins: the newest of its bucket's chain whose
\ length and bytes match.
variable cc-mf-a
variable cc-mf-u
: cc-macro-find
  cc-mf-u ! cc-mf-a !
  cc-mf-a @ cc-mf-u @ cc-name-hash cc-macro-bucket cell[] @ 1-   ( i )
  begin, dup 0< 0= while,
    dup cc-macro-name-len cell[] @ cc-mf-u @ = if,
      dup cc-macro-name-addr cell[] @ cc-mf-a @ cc-mf-u @ bytes-eq if, exit, then,
    then,
    cc-macro-hnext cell[] @
  repeat, ;

\ ===========================================================================
\ The region being read
\ ===========================================================================
\ cc-prep-in-file is true while the region is a source file, where a line
\ may be a directive; false while it is macro text being scanned again.

variable cc-prep-src-addr
variable cc-prep-src-len
variable cc-prep-src-pos
variable cc-prep-in-file
variable cc-prep-at-line-start                    \ true at the start of a line

\ cc-prep-eor? ( -- f )  End-of-region.
: cc-prep-eor?
  cc-prep-src-pos @ cc-prep-src-len @ >= ;

\ cc-prep-peek ( -- c )  Current byte; 0 at EOR.
: cc-prep-peek
  cc-prep-eor? if,
    [lit] 0
  else,
    cc-prep-src-addr @ cc-prep-src-pos @ + c@
  then, ;

\ cc-prep-advance ( -- )
: cc-prep-advance
  [lit] 1 cc-prep-src-pos +! ;

\ cc-prep-peek2 ( -- c )  The byte one past pos; 0 if that is at/after EOR.
\ Used to recognise two-byte markers such as /* and */.
: cc-prep-peek2
  cc-prep-src-pos @ 1+ cc-prep-src-len @ >= if,
    [lit] 0
  else,
    cc-prep-src-addr @ cc-prep-src-pos @ + 1+ c@
  then, ;

\ cc-prep-skip-blanks ( -- )  Skip spaces and tabs (NOT newlines).
: cc-prep-skip-blanks
  begin,
    cc-prep-eor? 0=
    cc-prep-peek dup bl = swap tab = or  and
  while,
    cc-prep-advance
  repeat, ;

\ cc-prep-at? ( c1 c2 -- f )  True if the next two bytes are c1 c2.
: cc-prep-at?
  cc-prep-peek2 = swap cc-prep-peek = and ;

\ ===========================================================================
\ Newlines that are owed
\ ===========================================================================
\ A newline swallowed without being written (inside a directive's comment,
\ a continued line, a macro call's arguments) is counted here and written
\ out after the directive or the macro call, so later lines keep their
\ numbers.

variable cc-pp-pending-nl

: cc-pp-flush-nl
  begin, cc-pp-pending-nl @ while,
    nl cc-prep-emit-byte
    [lit] 1 cc-pp-pending-nl -!
  repeat, ;

```

</details>

<details>
<summary>Comments, quoted text, names and numbers · lines 359–531</summary>

```forth file=cc/040-cc-prep.fth
\ ===========================================================================
\ Walking comments and literals
\ ===========================================================================
\ One walker per construct; what happens to each byte walked over is set by
\ cc-pp-put-mode: put-emit copies it to the sink, put-count only counts its
\ newlines as owed, put-drop does nothing.

[lit] 0 constant put-drop
[lit] 1 constant put-emit
[lit] 2 constant put-count
variable cc-pp-put-mode

\ cc-pp-put ( c -- )  Dispose of one walked-over byte.
: cc-pp-put
  cc-pp-put-mode @ put-emit = if, cc-prep-emit-byte exit, then,
  cc-pp-put-mode @ put-count = if,
    nl = if, [lit] 1 cc-pp-pending-nl +! then, exit,
  then,
  drop ;

\ cc-pp-take ( -- )  Put the current byte and step past it.
: cc-pp-take  cc-prep-peek cc-pp-put cc-prep-advance ;

\ cc-pp-line-continuation? ( -- f )  pos is at a backslash that ends its
\ line, with LF or CRLF.
: cc-pp-line-continuation?
  backslash nl cc-prep-at? if, true exit, then,
  backslash [lit] 13 cc-prep-at? if,
    cc-prep-src-pos @ [lit] 2 + cc-prep-src-len @ < if,
      cc-prep-src-addr @ cc-prep-src-pos @ + [lit] 2 + c@ nl = exit,
    then,
  then, [lit] 0 ;

\ cc-pp-block-comment ( -- )  pos at "/*": walk through the closing "*/",
\ or to EOR.
: cc-pp-block-comment
  cc-pp-take cc-pp-take
  begin,
    cc-prep-eor? if, exit, then,
    [char] * [char] / cc-prep-at? 0=
  while,
    cc-pp-take
  repeat,
  cc-pp-take cc-pp-take ;

\ cc-pp-line-comment ( -- )  pos at "//": walk to the newline, which is
\ left for the caller.
: cc-pp-line-comment
  begin,
    cc-prep-eor? 0= cc-prep-peek nl <> and
  while,
    cc-pp-take
  repeat, ;

\ cc-pp-literal-splices ( -- )  Remove physical continuations before
\ interpreting escapes, including between a backslash and its escaped byte.
: cc-pp-literal-splices
  begin, backslash nl cc-prep-at? while,
    cc-prep-advance cc-prep-advance
    cc-pp-put-mode @ put-drop <> if, [lit] 1 cc-pp-pending-nl +! then,
  repeat, ;

\ cc-pp-literal ( -- )  pos at a ' or ": walk through the closing quote.
\ A backslash takes the next logical byte with it; an unclosed literal
\ stops at the end of its logical line.
: cc-pp-literal
  cc-prep-peek cc-pp-take                          ( q )
  begin,
    cc-pp-literal-splices
    cc-prep-eor? if, drop exit, then,
    cc-prep-peek nl = if, drop exit, then,
    cc-prep-peek backslash = if,
      cc-pp-take cc-pp-literal-splices
      cc-prep-eor? 0= if, cc-pp-take then,
    else,
      cc-prep-peek over = if, drop cc-pp-take exit, then,
      cc-pp-take
    then,
  again, ;

\ cc-prep-skip-to-eol ( -- )  Step to the end of the line: pos stops on the
\ newline (or at EOR).  A /* comment */ or a backslash-newline on the way
\ is stepped over whole, and the newlines inside it are owed.
: cc-prep-skip-to-eol
  put-count cc-pp-put-mode !
  begin,
    cc-prep-eor? 0= cc-prep-peek nl <> and
  while,
    [char] / [char] * cc-prep-at? if,
      cc-pp-block-comment
    else,
      backslash nl cc-prep-at? if, cc-prep-advance then,
      cc-pp-take
    then,
  repeat, ;

\ cc-pp-line-slice ( -- a u )  The rest of the directive line, from pos to
\ (not including) the newline that ends it; pos moves there.  Comments and
\ backslash-newlines stay in the slice (scanning it counts their newlines).
: cc-pp-line-slice
  cc-prep-src-addr @ cc-prep-src-pos @ +  cc-prep-src-pos @   ( a start )
  put-drop cc-pp-put-mode !
  begin,
    cc-prep-eor? 0= cc-prep-peek nl <> and
  while,
    cc-prep-peek dup [char] " = swap [char] ' = or if,
      cc-pp-literal
    else,
      [char] / [char] / cc-prep-at? if,
        cc-pp-line-comment
      else,
        [char] / [char] * cc-prep-at? if,
          cc-pp-block-comment
        else,
          backslash nl cc-prep-at? if, cc-prep-advance then,
          cc-prep-advance
        then,
      then,
    then,
  repeat,
  cc-prep-src-pos @ swap - ;

\ ===========================================================================
\ Identifiers and numbers
\ ===========================================================================

variable cc-prep-ident-addr
variable cc-prep-ident-len

\ cc-prep-read-ident ( -- )  Reads an identifier at cc-prep-src-pos into
\ cc-prep-ident-{addr,len}.  Pre: peek is ident-start.  Advances pos past it.
: cc-prep-read-ident
  cc-prep-src-addr @ cc-prep-src-pos @ +  cc-prep-ident-addr !
  cc-prep-src-pos @                                ( start )
  begin,
    cc-prep-eor? 0=
    cc-prep-peek ident-cont? and
  while,
    cc-prep-advance
  repeat,
  cc-prep-src-pos @ swap -  cc-prep-ident-len ! ;

\ cc-prep-ident= ( a u -- f )  True if the identifier just read is a u.
: cc-prep-ident=
  dup cc-prep-ident-len @ = if,
    cc-prep-ident-addr @ swap bytes-eq
  else,
    2drop [lit] 0
  then, ;

\ cc-pp-need-name ( -- )  Read the name a directive requires (#ifdef NAME,
\ defined NAME) into cc-prep-ident-{addr,len}; die 42 if there is none.
: cc-pp-need-name
  cc-prep-skip-blanks
  cc-prep-peek ident-start? 0= if, [lit] 42 cc-die then,
  cc-prep-read-ident ;

\ cc-pp-need-rparen ( -- )  Step past the ')' that closes `defined(NAME`
\ or a #define's parameter list; die 47 if it isn't there.
: cc-pp-need-rparen
  cc-prep-skip-blanks
  cc-prep-peek [char] ) <> if, [lit] 47 cc-die then,
  cc-prep-advance ;

\ cc-pp-copy-number ( -- )  A number is copied whole, suffix and all, so
\ the letters in 0x1F or 10UL are never taken for an identifier.
: cc-pp-copy-number
  begin,
    cc-prep-peek ident-cont?  cc-prep-peek [char] . = or
  while,
    cc-prep-peek cc-prep-emit-byte cc-prep-advance
  repeat, ;

```

</details>

<details>
<summary>Include paths and file loading · lines 532–682</summary>

```forth file=cc/040-cc-prep.fth
\ ===========================================================================
\ Include pool: 1 MiB, in which the files being included lie one after
\ another; a file's bytes are released when its #include ends.
\ ===========================================================================

[lit] 1048576 constant cc-prep-inc-cap
create cc-prep-inc-buf  cc-prep-inc-cap allot
variable cc-prep-inc-depth
variable cc-prep-inc-top                          \ bytes of the pool in use
[lit] 32 constant cc-prep-direct-depth

\ ===========================================================================
\ Path building.  Concat prefix + name + NUL into cc-prep-path-buf.
\ ===========================================================================

[lit] 1024 constant cc-prep-path-cap
create cc-prep-path-buf  cc-prep-path-cap allot
variable cc-prep-path-out

\ cc-prep-append ( src-addr src-len -- )  Append bytes to cc-prep-path-buf.
\ Dies with code 33 if they and the closing NUL would not fit.
: cc-prep-append
  cc-prep-path-out @ over + 1+ cc-prep-path-cap [lit] 33 cc-check-cap
  begin,
    dup [lit] 0 >
  while,
    over c@
    cc-prep-path-buf cc-prep-path-out @ + c!
    [lit] 1 cc-prep-path-out +!
    swap 1+ swap
    1-
  repeat,
  drop drop ;

\ cc-prep-build-path ( pa pu na nu -- )
\ Build NUL-terminated cc-prep-path-buf = prefix + name + 0.
: cc-prep-build-path
  >r >r                                            ( pa pu ; R: nu na )
  [lit] 0 cc-prep-path-out !
  cc-prep-append                                   \ append prefix
  r> r>                                            ( na nu )
  cc-prep-append                                   \ append name
  [lit] 0 cc-prep-path-buf cc-prep-path-out @ + c! ;  \ NUL

\ Include directories are explicit and relative to the process's working
\ directory.  Quote includes first search the including file's
\ directory; angle includes search only the configured directories.
[lit] 32 constant cc-prep-include-max
create cc-prep-include-dirs  cc-prep-include-max cc-prep-path-cap * allot
create cc-prep-include-lens  cc-prep-include-max [lit] 8 * allot
variable cc-prep-include-count
create cc-prep-source-path  cc-prep-path-cap allot
variable cc-prep-source-len
create cc-prep-file-paths  cc-prep-direct-depth 1+ cc-prep-path-cap * allot
create cc-prep-file-lens   cc-prep-direct-depth 1+ [lit] 8 * allot
variable cc-prep-inc-mode                         \ 1=quote, 2=angle


\ cc-prep-copy-path ( a u dst -- )  Copy a path including a new terminator.
: cc-prep-copy-path
  >r dup cc-prep-path-cap 1- [lit] 33 cc-check-cap
  begin, dup while,
    over c@ r@ c!  r> 1+ >r  swap 1+ swap 1-
  repeat,
  2drop [lit] 0 r> c! ;

: cc-prep-source-name
  dup cc-prep-source-len ! cc-prep-source-path cc-prep-copy-path ;

: cc-prep-add-include
  cc-prep-include-count @ 1+ cc-prep-include-max [lit] 33 cc-check-cap
  [lit] 0 cc-prep-path-out ! cc-prep-append
  cc-prep-path-out @ if,
    cc-prep-path-buf cc-prep-path-out @ + 1- c@ [char] / <> if,
      [char] / cc-prep-path-buf cc-prep-path-out @ + c!
      [lit] 1 cc-prep-path-out +!
    then,
  then,
  cc-prep-path-out @ dup cc-prep-include-count @ cc-prep-include-lens cell[] !
  cc-prep-path-buf swap
  cc-prep-include-count @ cc-prep-path-cap * cc-prep-include-dirs +
  cc-prep-copy-path
  [lit] 1 cc-prep-include-count +! ;

\ cc-prep-directory ( a u -- a dir-u )  Prefix through the final slash.
: cc-prep-directory
  begin, dup while,
    2dup + 1- c@ [char] / = if, exit, then,
    1-
  repeat, ;

: cc-prep-current-path
  cc-prep-inc-depth @ cc-prep-path-cap * cc-prep-file-paths + ;

: cc-prep-record-path
  cc-prep-path-out @ cc-prep-inc-depth @ 1+ cc-prep-file-lens cell[] !
  cc-prep-path-buf cc-prep-path-out @
  cc-prep-inc-depth @ 1+ cc-prep-path-cap * cc-prep-file-paths +
  cc-prep-copy-path ;

\ ===========================================================================
\ File loading.  Reads a file into the current include-pool slot.
\ ===========================================================================
\ Linux O_RDONLY = 0.
: cc-prep-try-open  [lit] 0 [lit] 0 open ;         ( path-addr -- fd )

variable cc-prep-load-name-a
variable cc-prep-load-name-u

\ cc-prep-load-file ( path-a path-u -- buf-a buf-u )
\ Looks beside the includer and in the include directories, and packs the
\ live files into one pool.  Dies with 31 at the depth limit, 30 if no
\ path opens, and 32 when the pool is full.
: cc-prep-open-include
  \ Absolute names are already complete in either include form.
  cc-prep-load-name-u @ if,
    cc-prep-load-name-a @ c@ [char] / = if,
      [lit] 0 [lit] 0 cc-prep-load-name-a @ cc-prep-load-name-u @
      cc-prep-build-path cc-prep-path-buf cc-prep-try-open exit,
    then,
  then,
  cc-prep-inc-mode @ [lit] 1 = if,
    cc-prep-current-path cc-prep-inc-depth @ cc-prep-file-lens cell[] @
    cc-prep-directory cc-prep-load-name-a @ cc-prep-load-name-u @
    cc-prep-build-path cc-prep-path-buf cc-prep-try-open
    dup 0< 0= if, exit, then, drop
  then,
  [lit] 0
  begin, dup cc-prep-include-count @ < while,
    dup cc-prep-path-cap * cc-prep-include-dirs +
    over cc-prep-include-lens cell[] @
    cc-prep-load-name-a @ cc-prep-load-name-u @ cc-prep-build-path
    cc-prep-path-buf cc-prep-try-open
    dup 0< 0= if, nip exit, then, drop 1+
  repeat,
  drop true ;

: cc-prep-load-file
  cc-prep-load-name-u ! cc-prep-load-name-a !
  cc-prep-inc-depth @ 1+
  cc-prep-direct-depth [lit] 31 cc-check-cap
  cc-prep-open-include
  dup 0< if, drop [lit] 30 cc-die then,
  >r
  cc-prep-record-path
  cc-prep-inc-buf cc-prep-inc-top @ +
  r@ over cc-prep-inc-cap
  cc-prep-inc-top @ - [lit] 32 cc-read-all
  dup cc-prep-inc-top +!
  r> close drop ;

```

</details>

<details>
<summary>Scanning text and collecting macro arguments · lines 683–800</summary>

```forth file=cc/040-cc-prep.fth
\ ===========================================================================
\ Scanning: the main walker and macro expansion
\ ===========================================================================
\ cc-pp-scan walks the current region to its end.  A macro use pushes the
\ replacement as a new region and scans it (cc-pp-expand-text), which
\ calls cc-pp-scan again: the two are mutually recursive, and the
\ directive dispatcher (defined further on) is reached from the walker as
\ well, so both go through deferred words (010-lib.fth).

defer cc-pp-scan-fwd
defer cc-prep-handle-directive-fwd
defer cc-pp-rescan-tail-fwd

\ cc-pp-expand-text ( a u -- )  Scan the text a u (macro text, never a
\ file) as a region of its own, then return to the region we were in.  A
\ blank on either side keeps the replacement from gluing onto its
\ neighbours (`-N` with N defined as -1 is `- -1`, not `--1`).
: cc-pp-expand-text
  cc-prep-src-addr @ >r  cc-prep-src-len @ >r  cc-prep-src-pos @ >r
  cc-prep-in-file @ >r  cc-prep-at-line-start @ >r
  cc-prep-src-len ! cc-prep-src-addr !  [lit] 0 cc-prep-src-pos !
  [lit] 0 cc-prep-in-file !
  bl cc-prep-emit-byte  cc-pp-scan-fwd  bl cc-prep-emit-byte
  r> cc-prep-at-line-start !  r> cc-prep-in-file !
  r> cc-prep-src-pos !  r> cc-prep-src-len !  r> cc-prep-src-addr ! ;

\ ---------------------------------------------------------------------------
\ `defined` in #if and #elif
\ ---------------------------------------------------------------------------
\ While an #if line is being expanded, cc-pp-in-if is true and
\ `defined NAME` / `defined(NAME)` becomes 1 or 0, before NAME itself could
\ be expanded.

variable cc-pp-in-if
create cc-pp-n-defined  s, defined

\ cc-pp-defined ( -- )  `defined` has just been read.
: cc-pp-defined
  cc-prep-skip-blanks
  cc-prep-peek lparen = dup if, cc-prep-advance then,
  cc-pp-need-name
  cc-prep-ident-addr @ cc-prep-ident-len @ cc-macro-find 0< 0=   ( paren? f )
  swap if, cc-pp-need-rparen then,
  if, [char] 1 else, [char] 0 then, cc-prep-emit-byte ;

\ ---------------------------------------------------------------------------
\ Function-like macro calls
\ ---------------------------------------------------------------------------

\ cc-pp-paren-ahead? ( -- f )  After a function-like macro's name: true,
\ with pos past it, if the next thing (blanks, newlines and LF or CRLF
\ continuations skipped) is '('.  Otherwise pos is left where it was, and
\ the name is not a call.
: cc-pp-paren-ahead?
  cc-prep-src-pos @ [lit] 0                        ( pos0 nls )
  begin,
    cc-pp-line-continuation? if,                   \ leave pos at its nl
      cc-prep-advance cc-prep-peek [lit] 13 = if, cc-prep-advance then,
    then,
    cc-prep-peek bl =  cc-prep-peek tab = or  cc-prep-peek nl = or
  while,
    cc-prep-peek nl = if, 1+ then,
    cc-prep-advance
  repeat,
  cc-prep-peek lparen = if,
    cc-pp-pending-nl +!  drop  cc-prep-advance  true
  else,
    drop  cc-prep-src-pos !  [lit] 0
  then, ;

\ A call's arguments are recorded as (addr, len) pairs, 16 bytes each, in a
\ record block taken from the scratch space.
[lit] 16 constant cc-pp-args-max

variable cc-pp-ca-recs                            \ the record block
variable cc-pp-ca-n                               \ arguments so far
variable cc-pp-ca-depth                           \ ( ) nesting inside the call
variable cc-pp-ca-start                           \ where this argument began

\ cc-pp-ca-record ( -- )  The argument from cc-pp-ca-start to pos is done.
\ Dies with 46 past cc-pp-args-max arguments.
: cc-pp-ca-record
  cc-pp-ca-n @ 1+ cc-pp-args-max [lit] 46 cc-check-cap
  cc-pp-ca-recs @ cc-pp-ca-n @ [lit] 16 * +                 ( rec )
  cc-prep-src-addr @ cc-pp-ca-start @ + over !
  cc-prep-src-pos @ cc-pp-ca-start @ -  swap [lit] 8 + !
  [lit] 1 cc-pp-ca-n +! ;

\ cc-pp-collect-args ( recs -- n )  pos is just past the call's '('.  Split
\ the arguments at the commas outside inner parentheses, record each as a
\ slice of the region, and stop past the closing ')'.  A call that runs off
\ the end of its region dies with 44.
: cc-pp-collect-args
  cc-pp-ca-recs !  [lit] 0 cc-pp-ca-n !  [lit] 1 cc-pp-ca-depth !
  cc-prep-src-pos @ cc-pp-ca-start !
  put-drop cc-pp-put-mode !
  begin,
    cc-prep-eor? if, [lit] 44 cc-die then,
    cc-prep-peek
    dup [char] " =  over [char] ' = or if, drop cc-pp-literal else,
    [char] / [char] * cc-prep-at? if, drop cc-pp-block-comment else,
    [char] / [char] / cc-prep-at? if, drop cc-pp-line-comment else,
    dup lparen = if, drop [lit] 1 cc-pp-ca-depth +! cc-prep-advance else,
    dup [char] , =  cc-pp-ca-depth @ [lit] 1 = and if,
      drop cc-pp-ca-record cc-prep-advance
      cc-prep-src-pos @ cc-pp-ca-start !
    else,
    [char] ) = if,
      [lit] 1 cc-pp-ca-depth -!
      cc-pp-ca-depth @ 0= if,
        cc-pp-ca-record cc-prep-advance cc-pp-ca-n @ exit,
      then,
      cc-prep-advance
    else,
      cc-prep-advance
    then, then, then, then, then, then,
  again, ;

```

</details>

<details>
<summary>Substitution, stringification and token pasting · lines 801–998</summary>

```forth file=cc/040-cc-prep.fth
\ Argument records retain both spellings: ordinary substitution uses the
\ fully expanded argument; # and ## use its unexpanded spelling.
: cc-pp-duplicate-args
  [lit] 16 * dup cc-pp-scratch-alloc >r
  r@ swap
  begin, dup while,
    [lit] 8 - >r over r@ + @ over r@ + ! r>
  repeat,
  drop 2drop r> ;

variable cc-pp-sub-raw
variable cc-pp-sub-recs
variable cc-pp-sub-n

\ cc-pp-trim-slice ( a u -- a' u' )  Strip argument-edge whitespace.
: cc-pp-trim-slice
  begin, dup if, over c@ space? else, [lit] 0 then, while,
    swap 1+ swap 1-
  repeat,
  begin, dup if, 2dup + 1- c@ space? else, [lit] 0 then, while, 1- repeat, ;

variable cc-pp-string-quote
variable cc-pp-string-escape
variable cc-pp-string-space
variable cc-pp-string-start

: cc-pp-string-byte
  dup [char] " = over backslash = or if, backslash cc-prep-emit-byte then,
  cc-prep-emit-byte ;

variable cc-pp-string-a
variable cc-pp-string-u
: cc-pp-string-peek  cc-pp-string-a @ c@ ;
: cc-pp-string-step
  [lit] 1 cc-pp-string-a +! [lit] 1 cc-pp-string-u -! ;
: cc-pp-string-at?
  cc-pp-string-u @ [lit] 1 > if,
    cc-pp-string-a @ 1+ c@ = swap cc-pp-string-peek = and
  else, 2drop [lit] 0 then, ;

: cc-pp-string-comment
  [char] / [char] * cc-pp-string-at? if,
    cc-pp-string-step cc-pp-string-step
    begin, cc-pp-string-u @ while,
      [char] * [char] / cc-pp-string-at? if,
        cc-pp-string-step cc-pp-string-step exit,
      then,
      cc-pp-string-step
    repeat,
  else,
    begin, cc-pp-string-u @ if, cc-pp-string-peek nl <> else, [lit] 0 then,
    while, cc-pp-string-step repeat,
  then, ;

\ # collapses whitespace and comments, preserving literal contents and
\ escaping quotes/backslashes in the resulting C string token.
: cc-pp-stringify
  \ Whitespace is collapsed below, after physical splices are removed.
  cc-pp-string-u ! cc-pp-string-a !
  [lit] 0 cc-pp-string-quote ! [lit] 0 cc-pp-string-escape !
  [lit] 0 cc-pp-string-space ! true cc-pp-string-start !
  [char] " cc-prep-emit-byte
  begin, cc-pp-string-u @ while,
    backslash nl cc-pp-string-at? if,
      \ Raw-argument line accounting is done by argument prescan.
      cc-pp-string-step cc-pp-string-step
    else,
    cc-pp-string-peek
    cc-pp-string-quote @ if,
      dup cc-pp-string-byte
      cc-pp-string-escape @ if,
        drop [lit] 0 cc-pp-string-escape !
      else,
        dup backslash = if, true cc-pp-string-escape ! then,
        cc-pp-string-quote @ = if, [lit] 0 cc-pp-string-quote ! then,
      then,
      cc-pp-string-step
    else,
      dup space? if,
        drop true cc-pp-string-space ! cc-pp-string-step
      else,
        [char] / [char] * cc-pp-string-at?
        [char] / [char] / cc-pp-string-at? or if,
          drop true cc-pp-string-space ! cc-pp-string-comment
        else,
          cc-pp-string-space @ cc-pp-string-start @ 0= and if,
            bl cc-prep-emit-byte
          then,
          [lit] 0 cc-pp-string-space ! [lit] 0 cc-pp-string-start !
          dup [char] " = over [char] ' = or if, dup cc-pp-string-quote ! then,
          cc-pp-string-byte cc-pp-string-step
        then,
      then,
    then,
    then,
  repeat,
  [char] " cc-prep-emit-byte ;

variable cc-pp-sub-joining

\ The next nonblank body byte after this parameter is the paste marker.
: cc-pp-paste-ahead?
  swap [lit] 2 + swap [lit] 2 - cc-pp-trim-slice
  dup if, drop c@ [lit] 3 = else, 2drop [lit] 0 then, ;

variable cc-pp-arg-index
variable cc-pp-arg-paste
\ Only parameters used outside # and ## undergo argument prescan.
: cc-pp-arg-expanded?
  cc-pp-arg-index !
  dup cc-macro-body-addr cell[] @ swap cc-macro-body-len cell[] @
  [lit] 0 cc-pp-arg-paste !
  begin, dup while,
    over c@
    dup [lit] 1 = if,
      drop
      over 1+ c@ cc-pp-arg-index @ = if,
        2dup cc-pp-paste-ahead? cc-pp-arg-paste @ or 0= if,
          2drop true exit,
        then,
      then,
      [lit] 0 cc-pp-arg-paste ! swap [lit] 2 + swap [lit] 2 -
    else,
    dup [lit] 2 = if,
      drop [lit] 0 cc-pp-arg-paste ! swap [lit] 2 + swap [lit] 2 -
    else,
    dup [lit] 3 = if,
      drop true cc-pp-arg-paste ! swap 1+ swap 1-
    else,
      space? 0= if, [lit] 0 cc-pp-arg-paste ! then,
      swap 1+ swap 1-
    then, then, then,
  repeat, 2drop [lit] 0 ;

\ Arguments used only by #/## (or not used) still owe their source
\ newlines even though no argument prescan walks them.
: cc-pp-count-raw-lines
  begin, dup while,
    over c@ nl = if, [lit] 1 cc-pp-pending-nl +! then,
    swap 1+ swap 1-
  repeat, 2drop ;

\ ( recs n macro -- )  The macro number lives on the return stack while
\ expanding each argument, so nested calls cannot overwrite it.
: cc-pp-expand-used-args
  >r
  begin, dup while,
    1- r@ over cc-pp-arg-expanded? if,
      2dup [lit] 16 * +
      dup >r dup @ swap [lit] 8 + @
      cc-pp-temp-begin cc-pp-expand-text cc-pp-temp-end
      r@ [lit] 8 + ! r> !
    else,
      2dup [lit] 16 * + dup @ swap [lit] 8 + @ cc-pp-count-raw-lines
    then,
  repeat,
  2drop r> drop ;

: cc-pp-sub-argument
  \ ( k raw? -- a u )  Missing parameters have empty text.
  if, cc-pp-sub-raw @ else, cc-pp-sub-recs @ then,
  over cc-pp-sub-n @ < if,
    swap [lit] 16 * + dup @ swap [lit] 8 + @
  else, 2drop [lit] 0 [lit] 0 then, ;

: cc-pp-substitute
  [lit] 0 cc-pp-sub-joining !
  begin, dup while,
    over c@
    dup [lit] 3 = if,
      drop
      begin, cc-pp-out-pos @ if,
        cc-pp-out @ cc-pp-out-pos @ + 1- c@ space?
      else, [lit] 0 then, while, [lit] 1 cc-pp-out-pos -! repeat,
      true cc-pp-sub-joining !
      swap 1+ swap 1- cc-pp-trim-slice
    else,
    dup [lit] 2 = if,
      drop over 1+ c@ true cc-pp-sub-argument cc-pp-stringify
      [lit] 0 cc-pp-sub-joining !
      swap [lit] 2 + swap [lit] 2 -
    else,
    [lit] 1 = if,
      2dup cc-pp-paste-ahead? cc-pp-sub-joining @ or >r
      over 1+ c@ r@ cc-pp-sub-argument
      r@ if,
        cc-pp-trim-slice cc-pp-paste-bytes
      else,
        bl cc-prep-emit-byte cc-pp-emit-bytes bl cc-prep-emit-byte
      then,
      r> drop [lit] 0 cc-pp-sub-joining !
      swap [lit] 2 + swap [lit] 2 -
    else,
      over c@ cc-prep-emit-byte
      [lit] 0 cc-pp-sub-joining ! swap 1+ swap 1-
    then, then, then,
  repeat, 2drop ;

```

</details>

<details>
<summary>Busy macros, rescanning and identifier expansion · lines 999–1107</summary>

```forth file=cc/040-cc-prep.fth
\ The busy flag of macro i.
: cc-macro-busy-cell  cc-macro-busy cell[] ;       ( i -- cell )

\ cc-pp-expand-object ( i -- )  Scan object-like macro i's body in place of
\ its name.
: cc-pp-expand-object
  cc-pp-out-pos @ >r
  true over cc-macro-busy-cell !
  dup cc-macro-body-addr cell[] @  over cc-macro-body-len cell[] @
  cc-pp-expand-text
  [lit] 0 swap cc-macro-busy-cell !
  r> cc-pp-rescan-tail-fwd ;

\ cc-pp-expand-call ( i -- )  The '(' of function-like macro i's call has
\ been read.  Collect and expand the arguments, substitute them into the
\ body, and scan the result in place of the call.  A call with more
\ arguments than the macro has parameters dies with 45 (a macro with no
\ parameters takes one empty argument).
: cc-pp-expand-call
  cc-pp-out-pos @ >r
  cc-pp-scratch-top @ >r                           ( i ; R: top )
  cc-pp-args-max [lit] 16 * cc-pp-scratch-alloc    ( i recs )
  dup cc-pp-collect-args >r                        ( i recs ; R: top n )
  over cc-macro-params cell[] @ r@ <  r@ [lit] 1 > and if,
    [lit] 45 cc-die
  then,
  r>                                               ( i recs n )
  2dup cc-pp-duplicate-args >r
  2dup >r >r
  >r over r> swap cc-pp-expand-used-args
  r> r>                                           ( i recs n )
  r> cc-pp-sub-raw !
  cc-pp-temp-begin
  cc-pp-sub-n ! cc-pp-sub-recs !                   ( i )
  dup cc-macro-body-addr cell[] @  over cc-macro-body-len cell[] @
  cc-pp-substitute
  cc-pp-temp-end                                   ( i a u )
  rot true over cc-macro-busy-cell ! >r            ( a u ; R: top i )
  cc-pp-expand-text
  [lit] 0 r> cc-macro-busy-cell !
  r> cc-pp-scratch-top !
  r> cc-pp-rescan-tail-fwd ;

\ Rescan the final token together with the surrounding source.  This is
\ essential for both an alias (DEF_BWLX(mov)) and a computed name such as
\ ELFW(ST_INFO)(bind,type): the final function-like macro's '(' belongs
\ to the outer region, not to the replacement text just scanned.
variable cc-pp-tail-start
variable cc-pp-tail-end
variable cc-pp-tail-name
: cc-pp-rescan-tail
  cc-pp-tail-start !
  cc-pp-out-pos @ cc-pp-tail-end !
  begin, cc-pp-tail-end @ cc-pp-tail-start @ > if,
    cc-pp-out @ cc-pp-tail-end @ + 1- c@ space?
  else, [lit] 0 then, while, [lit] 1 cc-pp-tail-end -! repeat,
  cc-pp-tail-end @ cc-pp-tail-name !
  begin, cc-pp-tail-name @ cc-pp-tail-start @ > if,
    cc-pp-out @ cc-pp-tail-name @ + 1- c@ ident-cont?
  else, [lit] 0 then, while, [lit] 1 cc-pp-tail-name -! repeat,
  cc-pp-tail-name @ cc-pp-tail-end @ = if, exit, then,
  cc-pp-out @ cc-pp-tail-name @ + cc-pp-unavailable? if, exit, then,
  cc-pp-out @ cc-pp-tail-name @ + dup c@ ident-start? 0= if, drop exit, then,
  cc-pp-tail-end @ cc-pp-tail-name @ - cc-macro-find
  dup 0< if, drop exit, then,
  dup cc-macro-busy-cell @ if, drop exit, then,
  dup cc-macro-params cell[] @ 0< if, drop exit, then,
  cc-pp-paren-ahead? if,
    cc-pp-tail-name @ cc-pp-out-pos !
    cc-pp-expand-call
  else, drop then, ;
' cc-pp-rescan-tail is cc-pp-rescan-tail-fwd

\ cc-pp-ident ( -- )  pos is at an identifier.  Replace it if it names a
\ macro that is not busy (a function-like one only when '(' follows);
\ otherwise copy it.  Newlines a file-level call swallowed are owed; write
\ them now.
: cc-pp-ident
  cc-prep-read-ident
  cc-pp-in-if @ if,
    cc-pp-n-defined [lit] 7 cc-prep-ident= if, cc-pp-defined exit, then,
  then,
  cc-prep-ident-addr @ cc-pp-unavailable? if,
    cc-prep-ident-addr @ cc-prep-ident-len @ cc-pp-emit-bytes exit,
  then,
  cc-prep-ident-addr @ cc-prep-ident-len @ cc-macro-find     ( i )
  dup 0< 0= if,
    dup cc-macro-busy-cell @ if,
      drop cc-pp-out-pos @ >r
      cc-prep-ident-addr @ cc-prep-ident-len @ cc-pp-emit-bytes
      cc-pp-out-flags @ if, true cc-pp-out-flags @ r@ + c! then,
      r> drop exit,
    then,
  then,
  dup 0< if,
    drop cc-prep-ident-addr @ cc-prep-ident-len @ cc-pp-emit-bytes exit,
  then,
  dup cc-macro-params cell[] @ 0< if,
    cc-pp-expand-object
  else,
    cc-prep-ident-addr @ cc-prep-ident-len @ rot    ( a u i )
    cc-pp-paren-ahead? if,
      nip nip cc-pp-expand-call
    else,
      drop cc-pp-emit-bytes
    then,
  then,
  cc-prep-in-file @ if, cc-pp-flush-nl then, ;

```

</details>

<details>
<summary>Conditional state and the main scan · lines 1108–1235</summary>

```forth file=cc/040-cc-prep.fth
\ ---------------------------------------------------------------------------
\ Conditional groups
\ ---------------------------------------------------------------------------
\ One cell per open #if, innermost last, saying what happens to the lines of
\ its current group:
\   cond-take  the group is compiled
\   cond-done  a group was already taken, or the whole #if sits inside a
\              dropped group: drop lines up to the #endif
\   cond-seek  no group taken yet: drop lines, but an #elif or #else may
\              take the next one

[lit] 0 constant cond-take
[lit] 1 constant cond-done
[lit] 2 constant cond-seek

[lit] 64 constant cc-pp-cond-cap
create cc-pp-cond  cc-pp-cond-cap [lit] 8 * allot
variable cc-pp-cond-depth

\ cc-pp-cond-top ( -- cell )  The innermost open #if's cell.
: cc-pp-cond-top  cc-pp-cond-depth @ 1- cc-pp-cond cell[] ;

\ cc-pp-skipping? ( -- f )  True while lines are being dropped.
: cc-pp-skipping?
  cc-pp-cond-depth @ if,
    cc-pp-cond-top @ cond-take <>
  else,
    [lit] 0
  then, ;

\ ---------------------------------------------------------------------------
\ The walker
\ ---------------------------------------------------------------------------

\ cc-pp-skip-char ( -- )  One byte of a dropped line.  A comment or literal
\ is stepped over whole (a '#' or quote inside it means nothing), and the
\ newlines inside it are owed.
: cc-pp-skip-char
  put-count cc-pp-put-mode !
  [char] / [char] * cc-prep-at? if, cc-pp-block-comment exit, then,
  [char] / [char] / cc-prep-at? if, cc-pp-line-comment  exit, then,
  cc-prep-peek dup [char] " = swap [char] ' = or if, cc-pp-literal exit, then,
  cc-prep-advance ;

\ cc-pp-comment ( -- )  pos at a comment.  A file's comments are copied (the
\ lexer skips them); in macro text a comment is one blank.
: cc-pp-comment
  cc-prep-in-file @ if,
    put-emit cc-pp-put-mode !
  else,
    put-count cc-pp-put-mode !
    bl cc-prep-emit-byte
  then,
  [char] / [char] * cc-prep-at? if,
    cc-pp-block-comment
  else,
    cc-pp-line-comment
  then, ;

\ cc-pp-scan-char ( -- )  Deal with the byte at pos, and the construct it
\ starts.  A newline in macro text (an argument spread over lines) is a
\ blank, and the newline is owed.
: cc-pp-scan-char
  cc-prep-peek nl = if,
    cc-prep-advance
    cc-prep-in-file @ if,
      nl cc-prep-emit-byte  true cc-prep-at-line-start !
    else,
      bl cc-prep-emit-byte  [lit] 1 cc-pp-pending-nl +!
    then,
    exit,
  then,
  [lit] 0 cc-prep-at-line-start !
  cc-prep-in-file @ if,
    cc-pp-skipping? if, cc-pp-skip-char exit, then,
  then,
  cc-prep-peek dup [char] " = swap [char] ' = or if,
    put-emit cc-pp-put-mode ! cc-pp-literal
    cc-prep-in-file @ if, cc-pp-flush-nl then, exit,
  then,
  [char] / [char] * cc-prep-at?  [char] / [char] / cc-prep-at? or if,
    cc-pp-comment exit,
  then,
  backslash nl cc-prep-at?  cc-prep-in-file @ 0= and if,
    cc-prep-advance cc-prep-advance  [lit] 1 cc-pp-pending-nl +! exit,
  then,
  cc-prep-peek digit?       if, cc-pp-copy-number exit, then,
  cc-prep-peek ident-start? if, cc-pp-ident       exit, then,
  cc-prep-peek cc-prep-emit-byte  cc-prep-advance ;

\ cc-prep-line-is-directive? ( -- f )  -1 iff the first non-blank byte on
\ the current line is '#'.  Does NOT advance pos.
variable cc-prep-isd-save-pos

: cc-prep-line-is-directive?
  cc-prep-src-pos @ cc-prep-isd-save-pos !
  cc-prep-skip-blanks
  cc-prep-peek [char] # = >r
  cc-prep-isd-save-pos @ cc-prep-src-pos !
  r> ;

\ cc-prep-at-directive? ( -- f )  -1 iff pos is at a line start and the line
\ is a directive.  Looks ahead only at a line start, so a long line of
\ blanks is scanned once, not once per byte.
: cc-prep-at-directive?
  cc-prep-at-line-start @ 0= if, [lit] 0 exit, then,
  cc-prep-line-is-directive? ;

\ cc-pp-scan ( -- )  Walk the current region to its end.  In a file, a line
\ that starts with '#' is a directive; the newlines it owes are written
\ right after it.
: cc-pp-scan
  true cc-prep-at-line-start !
  begin,
    cc-prep-eor? 0=
  while,
    cc-prep-in-file @ if, cc-prep-at-directive? else, [lit] 0 then,
    if,
      cc-prep-handle-directive-fwd
      cc-pp-flush-nl
      [lit] 0 cc-prep-at-line-start !
    else,
      cc-pp-scan-char
    then,
  repeat, ;

' cc-pp-scan is cc-pp-scan-fwd

```

</details>

<details>
<summary>Conditional directives and includes · lines 1236–1438</summary>

```forth file=cc/040-cc-prep.fth
\ ===========================================================================
\ Directives
\ ===========================================================================

\ ---------------------------------------------------------------------------
\ #if, #ifdef, #ifndef, #elif, #else, #endif
\ ---------------------------------------------------------------------------

\ cc-pp-eval ( a u -- n )  The value of the constant expression a u, which
\ has no macros left in it.  100-cc-expr.fth fills it in: #if uses the
\ same grammar as array sizes and case labels, with intmax_t/uintmax_t
\ signedness and conversions.
defer cc-pp-eval

\ cc-pp-if-value ( -- f )  Expand the rest of the #if / #elif line into a
\ temp buffer, with `defined` answered first, and evaluate it.
: cc-pp-if-value
  cc-pp-scratch-top @ >r
  cc-pp-line-slice
  true cc-pp-in-if !
  cc-pp-temp-begin cc-pp-expand-text cc-pp-temp-end
  [lit] 0 cc-pp-in-if !
  cc-pp-eval 0= 0=
  r> cc-pp-scratch-top ! ;

\ cc-pp-cond-push ( state -- )  Open an #if.  Dies with 38 past
\ cc-pp-cond-cap nested ones.
: cc-pp-cond-push
  cc-pp-cond-depth @ 1+ cc-pp-cond-cap [lit] 38 cc-check-cap
  cc-pp-cond-depth @ cc-pp-cond cell[] !
  [lit] 1 cc-pp-cond-depth +! ;

\ cc-pp-cond-open ( f -- )  Open an #if whose first group is taken iff f.
: cc-pp-cond-open
  if, cond-take else, cond-seek then, cc-pp-cond-push ;

\ cc-pp-defined-name? ( -- f )  #ifdef / #ifndef: is the next name a macro?
: cc-pp-defined-name?
  cc-pp-need-name
  cc-prep-ident-addr @ cc-prep-ident-len @ cc-macro-find 0< 0= ;

\ cc-pp-need-group ( -- )  #elif / #else / #endif with no #if open: die 41.
: cc-pp-need-group
  cc-pp-cond-depth @ 0= if, [lit] 41 cc-die then, ;

create cc-pp-n-if      s, if
create cc-pp-n-ifdef   s, ifdef
create cc-pp-n-ifndef  s, ifndef
create cc-pp-n-elif    s, elif
create cc-pp-n-else    s, else
create cc-pp-n-endif   s, endif

\ cc-pp-cond-directive ( -- f )  If the directive just read is one of the
\ six conditionals, act on it and answer true.  Inside a dropped group an
\ #if is not evaluated: the whole #if is dropped.
: cc-pp-cond-directive
  cc-pp-n-if [lit] 2 cc-prep-ident= if,
    cc-pp-skipping? if,
      cond-done cc-pp-cond-push
    else,
      cc-pp-if-value cc-pp-cond-open
    then,
    true exit,
  then,
  cc-pp-n-ifdef [lit] 5 cc-prep-ident= if,
    cc-pp-skipping? if,
      cond-done cc-pp-cond-push
    else,
      cc-pp-defined-name? cc-pp-cond-open
    then,
    true exit,
  then,
  cc-pp-n-ifndef [lit] 6 cc-prep-ident= if,
    cc-pp-skipping? if,
      cond-done cc-pp-cond-push
    else,
      cc-pp-defined-name? 0= cc-pp-cond-open
    then,
    true exit,
  then,
  cc-pp-n-elif [lit] 4 cc-prep-ident= if,
    cc-pp-need-group
    cc-pp-cond-top @ cond-take = if, cond-done cc-pp-cond-top ! then,
    cc-pp-cond-top @ cond-seek = if,
      cc-pp-if-value if, cond-take cc-pp-cond-top ! then,
    then,
    true exit,
  then,
  cc-pp-n-else [lit] 4 cc-prep-ident= if,
    cc-pp-need-group
    cc-pp-cond-top @ cond-seek = if, cond-take else, cond-done then,
    cc-pp-cond-top !
    true exit,
  then,
  cc-pp-n-endif [lit] 5 cc-prep-ident= if,
    cc-pp-need-group
    [lit] 1 cc-pp-cond-depth -!
    true exit,
  then,
  [lit] 0 ;

\ ---------------------------------------------------------------------------
\ #include
\ ---------------------------------------------------------------------------

\ State save / restore for recursive descent.
\ Arrays indexed by cc-prep-inc-depth (parallel to the include-pool slots),
\ so nested includes don't corrupt each other's restore state.
cc-prep-direct-depth constant cc-prep-save-count
create cc-prep-save-addr  cc-prep-save-count [lit] 8 * allot
create cc-prep-save-len   cc-prep-save-count [lit] 8 * allot
create cc-prep-save-pos   cc-prep-save-count [lit] 8 * allot

\ cc-prep-save-slot ( arr -- addr )  Compute the save-slot address for the
\ current include depth.  Arrays are indexed by cc-prep-inc-depth.
: cc-prep-save-slot  cc-prep-inc-depth @ swap cell[] ;

\ cc-prep-handle-include
\ Pre: pos points just past "include".  Skip blanks, read "..." or <...>,
\ then recurse into the file named, quoted or in angle brackets.
\ At exit pos is at end-of-line (or EOR); newline is NOT consumed.
variable cc-prep-inc-end
variable cc-prep-inc-expanded

: cc-prep-include-literal
  cc-prep-skip-blanks
  [lit] 0 cc-prep-inc-mode !
  cc-prep-peek [char] " = if,
    [lit] 1 cc-prep-inc-mode ! [char] " cc-prep-inc-end !
  else,
    cc-prep-peek [char] < = if,
      [lit] 2 cc-prep-inc-mode ! [char] > cc-prep-inc-end !
    then,
  then,
  cc-prep-inc-mode @ if,
    cc-prep-advance
    cc-prep-src-addr @ cc-prep-src-pos @ + cc-prep-src-pos @
    begin,
      cc-prep-eor? 0= cc-prep-peek cc-prep-inc-end @ <> and
      cc-prep-peek nl <> and
    while,
      cc-prep-inc-expanded @ cc-prep-inc-mode @ [lit] 1 = and
      cc-prep-peek backslash = and if,
        cc-prep-advance
        cc-prep-eor? 0= cc-prep-peek nl <> and if, cc-prep-advance then,
      else, cc-prep-advance then,
    repeat,
    cc-prep-src-pos @ swap -
    dup 0= cc-prep-peek cc-prep-inc-end @ <> or if, [lit] 30 cc-die then,
    cc-prep-peek cc-prep-inc-end @ = if, cc-prep-advance then,
    cc-prep-inc-expanded @ if,
      \ Macro expansion must yield exactly one header operand.
      cc-prep-skip-blanks cc-prep-eor? 0= if, [lit] 30 cc-die then,
      cc-prep-inc-mode @ [lit] 2 = if,
        \ Whitespace-sensitive angle token joining is not yet represented.
        \ Reject it explicitly instead of silently selecting another file.
        2dup begin, dup while,
          over c@ space? if, [lit] 30 cc-die then,
          swap 1+ swap 1-
        repeat, 2drop
      then,
    then,
    [lit] 0 cc-prep-inc-expanded !
    cc-prep-inc-top @ >r
    cc-prep-load-file
    cc-prep-src-addr @ cc-prep-save-addr cc-prep-save-slot !
    cc-prep-src-len  @ cc-prep-save-len  cc-prep-save-slot !
    cc-prep-src-pos  @ cc-prep-save-pos  cc-prep-save-slot !
    [lit] 1 cc-prep-inc-depth +!
    cc-prep-src-len ! cc-prep-src-addr ! [lit] 0 cc-prep-src-pos !
      cc-pp-scan
    [lit] 1 cc-prep-inc-depth -!
    cc-prep-save-addr cc-prep-save-slot @ cc-prep-src-addr !
    cc-prep-save-len  cc-prep-save-slot @ cc-prep-src-len  !
    cc-prep-save-pos  cc-prep-save-slot @ cc-prep-src-pos  !
    r> cc-prep-inc-top !

  then, ;

\ A computed operand is rescanned with the same macro engine as C text.
\ Preserve the original file region while parsing its expanded header token;
\ recursive include search and location state still belong to that file.
: cc-prep-handle-include
  [lit] 0 cc-prep-inc-expanded !
  cc-prep-skip-blanks
  cc-prep-peek [char] " = cc-prep-peek [char] < = or
  if, cc-prep-include-literal exit, then,
  cc-pp-scratch-top @ >r
  cc-pp-line-slice
  cc-pp-temp-begin cc-pp-expand-text cc-pp-temp-end
  cc-prep-src-addr @ >r cc-prep-src-len @ >r cc-prep-src-pos @ >r
  cc-prep-at-line-start @ >r
  cc-prep-src-len ! cc-prep-src-addr ! [lit] 0 cc-prep-src-pos !
  cc-prep-skip-blanks
  cc-prep-peek [char] " = cc-prep-peek [char] < = or 0= if,
    [lit] 30 cc-die
  then,
  true cc-prep-inc-expanded ! cc-prep-include-literal
  r> cc-prep-at-line-start !
  r> cc-prep-src-pos ! r> cc-prep-src-len ! r> cc-prep-src-addr !
  r> cc-pp-scratch-top ! ;


```

</details>

<details>
<summary>Definitions, directive dispatch and cc-preprocess · lines 1439–1652</summary>

```forth file=cc/040-cc-prep.fth
\ ---------------------------------------------------------------------------
\ #define and #undef
\ ---------------------------------------------------------------------------

\ A function-like macro's parameter names, while its body is copied:
\ legacy source slices or direct logical names in scratch, looked up
\ with cc-name-find. Direct scratch is released after copying the body.
[lit] 16 constant cc-pp-params-max
create cc-pp-param-addr  cc-pp-params-max [lit] 8 * allot
create cc-pp-param-len   cc-pp-params-max [lit] 8 * allot
variable cc-pp-param-count

\ cc-pp-read-params ( -- )  pos is just past the '(' of `#define NAME(`.
\ Read the parameter names through the ')'.  Anything but names, commas
\ and blanks before the ')' dies with 47, more than cc-pp-params-max
\ parameters with 48.
: cc-pp-read-params
  [lit] 0 cc-pp-param-count !
  begin,
    cc-prep-skip-blanks
    cc-prep-peek ident-start? if,
      cc-pp-param-count @ 1+ cc-pp-params-max [lit] 48 cc-check-cap
      cc-prep-read-ident
      cc-prep-ident-addr @ cc-pp-param-count @ cc-pp-param-addr cell[] !
      cc-prep-ident-len  @ cc-pp-param-count @ cc-pp-param-len  cell[] !
      [lit] 1 cc-pp-param-count +!
      cc-prep-skip-blanks
    then,
    cc-prep-peek [char] , =
  while,
    cc-prep-advance
  repeat,
  cc-pp-need-rparen ;

\ cc-pp-param? ( -- k | -1 )  Is the identifier just read parameter k?
: cc-pp-param?
  cc-prep-ident-addr @ cc-prep-ident-len @
  cc-pp-param-addr cc-pp-param-len cc-pp-param-count @ cc-name-find ;

\ cc-pp-copy-hash ( -- )  Encode #parameter and ## outside literals.
: cc-pp-copy-hash
  cc-prep-advance
  cc-prep-peek [char] # = if,
    [lit] 3 cc-prep-emit-byte cc-prep-advance
  else,
    cc-prep-skip-blanks
    cc-pp-need-name cc-pp-param?
    dup 0< if, [lit] 47 cc-die then,
    [lit] 2 cc-prep-emit-byte cc-prep-emit-byte
  then, ;

\ cc-pp-copy-body ( -- )  Copy the rest of the #define line to the sink (the
\ macro pool): a comment becomes one blank, a backslash-newline joins the
\ lines (the newline is owed), and a parameter becomes the marker 1, k.
: cc-pp-copy-body
  begin,
    cc-prep-eor? 0= cc-prep-peek nl <> and
  while,
    backslash nl cc-prep-at? if,
      cc-prep-advance cc-prep-advance  [lit] 1 cc-pp-pending-nl +!
    else,
    [char] / [char] * cc-prep-at?  [char] / [char] / cc-prep-at? or if,
      put-count cc-pp-put-mode !
      [char] / [char] * cc-prep-at? if,
        cc-pp-block-comment
      else,
        cc-pp-line-comment
      then,
      bl cc-prep-emit-byte
    else,
    cc-prep-peek dup [char] " = swap [char] ' = or if,
      put-emit cc-pp-put-mode !  cc-pp-literal
    else,
    cc-prep-peek [char] # = if,
      cc-pp-copy-hash
    else,
    cc-prep-peek digit? if,
      cc-pp-copy-number
    else,
    cc-prep-peek ident-start? if,
      cc-prep-read-ident
      cc-pp-param? dup 0< if,
        drop cc-prep-ident-addr @ cc-prep-ident-len @ cc-pp-emit-bytes
      else,
        [lit] 1 cc-prep-emit-byte  cc-prep-emit-byte
      then,
    else,
      cc-prep-peek cc-prep-emit-byte  cc-prep-advance
    then, then, then, then, then, then,
  repeat, ;

\ cc-pp-trim ( start -- start )  Drop the blanks that end the text written
\ to the sink since address start.
: cc-pp-trim
  begin,
    cc-pp-out @ cc-pp-out-pos @ +                  ( start end )
    2dup < if,
      1- c@ dup bl = swap tab = or
    else,
      drop [lit] 0
    then,
  while,
    [lit] 1 cc-pp-out-pos -!
  repeat, ;

\ cc-prep-handle-define ( -- )  pos is just past "define".  `NAME(` with no
\ blank before the '(' makes a function-like macro.  The name and the body
\ go to the pool.  A #define with no name is dropped.
: cc-prep-handle-define
  cc-prep-skip-blanks
  cc-prep-peek ident-start? 0= if, exit, then,
  cc-prep-read-ident
  cc-prep-ident-addr @ cc-prep-ident-len @ cc-pp-pool-copy   ( na nu )
  cc-pp-scratch-top @ >r
  cc-prep-peek lparen = if,
    cc-prep-advance
    cc-pp-read-params
    cc-pp-param-count @
  else,
    [lit] 0 cc-pp-param-count !  true
  then,
  >r                                               ( na nu ; R: saved-scratch params )
  cc-prep-skip-blanks
  cc-macro-pool cc-macro-pool-pos @ +              ( na nu ba )
  cc-pp-to-pool  cc-pp-copy-body  cc-pp-trim  cc-pp-from-pool
  cc-macro-pool cc-macro-pool-pos @ + over -       ( na nu ba bu )
  r> cc-macro-record
  r> cc-pp-scratch-top ! ;

\ cc-prep-handle-undef ( -- )  pos is just past "undef".  Forget every
\ definition of the name (a zero length never matches).
: cc-prep-handle-undef
  cc-prep-skip-blanks
  cc-prep-peek ident-start? 0= if, exit, then,
  cc-prep-read-ident
  begin,
    cc-prep-ident-addr @ cc-prep-ident-len @ cc-macro-find
    dup 0< 0=
  while,
    [lit] 0 swap cc-macro-name-len cell[] !
  repeat,
  drop ;

\ ---------------------------------------------------------------------------
\ cc-prep-handle-directive  ( -- )
\ ---------------------------------------------------------------------------
\ Pre: pos is at the line's '#'.  Read the directive's name and dispatch.
\ In a dropped group only the conditionals count.  #error dies with 40.
\ Anything else is dropped.  Always ends at the end of the line.

create cc-prep-name-include  s, include
create cc-prep-name-define   s, define
create cc-prep-name-undef    s, undef
create cc-prep-name-error    s, error

: cc-prep-handle-directive
  cc-prep-skip-blanks                             \ leading indent before '#'
  cc-prep-advance                                 \ consume '#'
  cc-prep-skip-blanks
  cc-prep-peek ident-start? if,
    cc-prep-read-ident
    cc-pp-cond-directive if, cc-prep-skip-to-eol exit, then,
    cc-pp-skipping? 0= if,
      cc-prep-name-include [lit] 7 cc-prep-ident= if,
        cc-prep-handle-include cc-prep-skip-to-eol exit,
      then,
      cc-prep-name-define [lit] 6 cc-prep-ident= if,
        cc-prep-handle-define cc-prep-skip-to-eol exit,
      then,
      cc-prep-name-undef [lit] 5 cc-prep-ident= if,
        cc-prep-handle-undef cc-prep-skip-to-eol exit,
      then,
      cc-prep-name-error [lit] 5 cc-prep-ident= if,
        [lit] 40 cc-die
      then,
    then,
  then,
  cc-prep-skip-to-eol ;

' cc-prep-handle-directive is cc-prep-handle-directive-fwd

\ ===========================================================================
\ cc-preprocess  ( -- )
\ ===========================================================================
\ Top-level driver.  Walks cc-in-buf and writes the result into cc-src-buf,
\ then rewinds the reader (cc-src-pos 0, cc-src-line 1) for the lexer.  An
\ #if still open at the end dies with 39.


: cc-preprocess
  cc-src-init
  [lit] 0 cc-macro-count !  cc-macro-hash-reset
  [lit] 0 cc-macro-pool-pos !
  [lit] 0 cc-prep-inc-depth !
  [lit] 0 cc-pp-cond-depth !
  [lit] 0 cc-pp-sink-depth !
  [lit] 0 cc-pp-pending-nl !
  [lit] 0 cc-pp-in-if !
  cc-pp-scratch cc-pp-scratch-top !
  cc-src-buf cc-pp-out !  [lit] 0 cc-pp-out-pos !
  cc-src-cap cc-pp-out-cap !  [lit] 36 cc-pp-out-code !
  cc-pp-flags-init
  [lit] 0 cc-prep-inc-top !
  cc-prep-source-path cc-prep-source-len @ cc-prep-file-paths cc-prep-copy-path
  cc-prep-source-len @ cc-prep-file-lens !
  cc-in-buf cc-prep-src-addr !
  cc-in-len @ cc-prep-src-len !
  [lit] 0 cc-prep-src-pos !
  true cc-prep-in-file !
  cc-pp-scan
  cc-pp-cond-depth @ if, [lit] 39 cc-die then,
  cc-pp-out-pos @ cc-src-len !
  [lit] 0 cc-src-pos !
  [lit] 1 cc-src-line ! ;
```

</details>

</details>

<details>
<summary>cc/050-cc-lex.fth · Lexer</summary>

<details>
<summary>Token kinds, keywords and whitespace · lines 1–229</summary>

```forth file=cc/050-cc-lex.fth
\ 050-cc-lex.fth — C tokenizer (one-token lookahead) for the C-subset compiler.
\ Reads bytes from cc-src-buf via cc-peek-char/cc-next-char/cc-eof? (030-cc-io.fth).
\ Stores the current token in 5 cells of the lexer's state block
\ (020-cc-arena.fth): tok-kind, tok-num, tok-str-addr, tok-str-len, tok-kw-id.
\ The parser drives the lexer through the interface at the end of this file:
\ cc-next-token-keep / cc-putback-token, and cc-lex-mark / cc-lex-reset.
\
\ Depends on 010-lib.fth (control-flow combinators, classifiers, bytes-eq, etc.),
\ 020-cc-arena.fth (cc-lex-state and its cells), 030-cc-io.fth (cc-src-buf,
\ cc-peek-char, cc-next-char, cc-eof?, ident-start?, ident-cont?).

\ ===========================================================================
\ Token kinds and punctuation IDs
\ ===========================================================================

[lit] 0 constant tk-eof
[lit] 1 constant tk-ident
[lit] 2 constant tk-num
[lit] 3 constant tk-str
[lit] 4 constant tk-chr
[lit] 5 constant tk-punct
[lit] 6 constant tk-kw

\ Multi-char punctuation codes start at 256 to avoid clash with single-byte
\ ASCII codes used directly for one-char punct (e.g. '(' = 40).
[lit] 256 constant pt-eq-eq         \ ==
[lit] 257 constant pt-bang-eq       \ !=
[lit] 258 constant pt-le            \ <=
[lit] 259 constant pt-ge            \ >=
[lit] 260 constant pt-and-and       \ &&
[lit] 261 constant pt-or-or         \ ||
[lit] 262 constant pt-arrow         \ ->
[lit] 263 constant pt-plus-plus     \ ++
[lit] 264 constant pt-minus-minus   \ --
[lit] 265 constant pt-shl           \ <<
[lit] 266 constant pt-shr           \ >>
[lit] 267 constant pt-plus-eq       \ +=
[lit] 268 constant pt-minus-eq      \ -=
[lit] 269 constant pt-star-eq       \ *=
[lit] 270 constant pt-slash-eq      \ /=
[lit] 271 constant pt-percent-eq    \ %=
[lit] 272 constant pt-amp-eq        \ &=
[lit] 273 constant pt-pipe-eq       \ |=
[lit] 274 constant pt-caret-eq      \ ^=
[lit] 275 constant pt-shl-eq        \ <<=
[lit] 276 constant pt-shr-eq        \ >>=
[lit] 277 constant pt-ellipsis      \ ...

\ ===========================================================================
\ Keyword table + IDs
\ ===========================================================================
\ Flat byte array: each entry is [length-byte][name-bytes]; terminator is a
\ length-byte of 0.  Defined here (before cc-check-keyword) so the latter can
\ reference kw-table directly.

\ kw, ( "name" -- )  lay down one entry: the length byte, then the bytes.
: kw,  token dup c, bytes, ;

create kw-table
kw, int
kw, char
kw, void
kw, short
kw, long
kw, unsigned
kw, signed
kw, const
kw, volatile
kw, static
kw, extern
kw, auto
kw, register
kw, restrict
kw, struct
kw, enum
kw, typedef
kw, sizeof
kw, if
kw, else
kw, while
kw, for
kw, do
kw, return
kw, break
kw, continue
kw, goto
kw, switch
kw, case
kw, default
kw, union
kw, float
kw, double
kw, inline
kw, _Bool
[lit] 0 c,                                      \ terminator

\ Keyword IDs in declaration order.
[lit]  0 constant kw-int
[lit]  1 constant kw-char
[lit]  2 constant kw-void
[lit]  3 constant kw-short
[lit]  4 constant kw-long
[lit]  5 constant kw-unsigned
[lit]  6 constant kw-signed
[lit]  7 constant kw-const
[lit]  8 constant kw-volatile
[lit]  9 constant kw-static
[lit] 10 constant kw-extern
[lit] 11 constant kw-auto
[lit] 12 constant kw-register
[lit] 13 constant kw-restrict
[lit] 14 constant kw-struct
[lit] 15 constant kw-enum
[lit] 16 constant kw-typedef
[lit] 17 constant kw-sizeof
[lit] 18 constant kw-if
[lit] 19 constant kw-else
[lit] 20 constant kw-while
[lit] 21 constant kw-for
[lit] 22 constant kw-do
[lit] 23 constant kw-return
[lit] 24 constant kw-break
[lit] 25 constant kw-continue
[lit] 26 constant kw-goto
[lit] 27 constant kw-switch
[lit] 28 constant kw-case
[lit] 29 constant kw-default
[lit] 30 constant kw-union
[lit] 31 constant kw-float
[lit] 32 constant kw-double
[lit] 33 constant kw-inline
[lit] 34 constant kw-bool

\ ===========================================================================
\ Helper: 2-byte peek
\ ===========================================================================

\ cc-peek-char-2 ( -- c1 c2 )  Returns the byte at pos and the byte at pos+1
\ without advancing.  Returns 0 for c2 at EOF.  c1 is also 0 at EOF.
: cc-peek-char-2
  cc-peek-char                                  ( c1 )
  cc-src-pos @ 1+                               ( c1 next-pos )
  dup cc-src-len @ < if,
    cc-src-buf swap + c@                        ( c1 c2 )
  else,
    drop [lit] 0                                ( c1 0 )
  then, ;

\ ===========================================================================
\ cc-check-keyword
\ ===========================================================================

\ cc-check-keyword ( -- )  After cc-lex-ident-or-kw has set tok-str-addr/len,
\ this walks kw-table; on a match it sets tok-kind=tk-kw + tok-kw-id and
\ returns at once, otherwise tok-kind=tk-ident.  Loop invariant on the data
\ stack: ( ptr id ).
: cc-check-keyword
  kw-table                                      \ ptr
  [lit] 0                                       \ id
  begin,
    over c@ [lit] 0 >                           \ entry length non-zero?
  while,
    over c@ tok-str-len @ = if,                 \ same length?
      \ Stack here: ( ptr id ).  bytes-eq wants ( a1 a2 u ) where
      \ a1 = tok-str-addr, a2 = ptr+1 (skipping length byte), u = tok-str-len.
      over 1+  tok-str-addr @  swap  tok-str-len @  bytes-eq if,
        tok-kw-id !  drop                       \ matched: record the id
        tk-kw tok-kind !  exit,
      then,
    then,
    \ Advance: ( ptr id ) -> ( ptr+len+1 id+1 )
    swap dup c@ 1+ + swap 1+
  repeat,
  2drop                                         \ discard ptr and id
  tk-ident tok-kind ! ;

\ ===========================================================================
\ Whitespace and comment skipping
\ ===========================================================================

\ cc-skip-line-comment ( -- )  Caller has already consumed the //.  Skip
\ to (but do not consume) the next newline; the outer ws-skip will eat it.
: cc-skip-line-comment
  begin,
    cc-eof? 0=
    cc-peek-char nl <> and
  while,
    cc-next-char drop
  repeat, ;

\ cc-skip-block-comment ( -- )  Caller has already consumed the /*.  Skip
\ to and including the closing */, or to EOF.
: cc-skip-block-comment
  begin,
    cc-eof? 0=
  while,
    cc-next-char [char] * = if,                 \ saw '*'
      cc-peek-char [char] / = if,               \ followed by '/'
        cc-next-char drop exit,                 \ consume '/': done
      then,
    then,
  repeat, ;

\ cc-skip-ws-and-comments ( -- )  Skip whitespace, // line-comments, and
\ /* block comments.  Returns at the first non-whitespace, non-comment byte.
: cc-cspace? dup space? over [lit] 11 = or swap [lit] 12 = or ;

: cc-skip-ws-and-comments
  begin,
    cc-eof? 0=
  while,
    cc-peek-char dup cc-cspace? if,
      drop cc-next-char drop
    else,
      [char] / <> if, exit, then,               \ stop: not ws or comment
      cc-peek-char-2 nip [char] / = if,         \ // ?
        cc-next-char drop  cc-next-char drop
        cc-skip-line-comment
      else,
        cc-peek-char-2 nip [char] * = if,       \ /* ?
          cc-next-char drop  cc-next-char drop
          cc-skip-block-comment
        else,
          exit,                                 \ stop: bare '/'
        then,
      then,
    then,
  repeat, ;

```

</details>

<details>
<summary>Reading numbers, names and quoted literals · lines 230–444</summary>

```forth file=cc/050-cc-lex.fth
\ ===========================================================================
\ Number / identifier / string / char lexers
\ ===========================================================================

\ Hex digit helpers (Task D: 0xFF hex literals).
\ cc-hex-digit? ( c -- f )  -1 if c is 0-9, a-f, A-F.
: cc-hex-digit?
  dup digit? if,
    drop true
  else,
    dup alpha-lower? if,
      [char] a - [lit] 6 / 0=                     \ 'a'..'f' -> 0..5 -> /6=0
    else,
      dup alpha-upper? if,
        [char] A - [lit] 6 / 0=                   \ 'A'..'F'
      else,
        drop [lit] 0
      then,
    then,
  then, ;

\ cc-octal-digit? ( c -- f )  True for '0'..'7'.
: cc-octal-digit?  [char] 0 - [lit] 8 / 0= ;

\ cc-hex-digit-val ( c -- v )  Convert hex digit char to 0..15.
: cc-hex-digit-val
  dup digit? if,
    [char] 0 -
  else,
    dup alpha-lower? if,
      [char] a - [lit] 10 +                       \ 'a' -> 10
    else,
      [char] A - [lit] 10 +                       \ 'A' -> 10
    then,
  then, ;

\ cc-lex-number-dec ( -- )  Read decimal digits into tok-num.
: cc-lex-number-dec
  [lit] 0
  begin,
    cc-eof? 0=
    cc-peek-char digit? and
  while,
    [lit] 10 *
    cc-peek-char [char] 0 - +
    cc-next-char drop
  repeat,
  tok-num !
  tk-num tok-kind ! ;

\ cc-lex-number-hex ( -- )  '0x' already consumed; read hex digits into tok-num.
: cc-lex-number-hex
  [lit] 0
  begin,
    cc-eof? 0=
    cc-peek-char cc-hex-digit? and
  while,
    [lit] 16 *
    cc-peek-char cc-hex-digit-val +
    cc-next-char drop
  repeat,
  tok-num !
  tk-num tok-kind ! ;

\ cc-lex-number-oct ( -- )  A leading '0' already consumed; read octal
\ digits into tok-num (C's 010 is eight).
: cc-lex-number-oct
  [lit] 0
  begin,
    cc-eof? 0=
    cc-peek-char cc-octal-digit? and
  while,
    [lit] 8 *
    cc-peek-char [char] 0 - +
    cc-next-char drop
  repeat,
  tok-num !
  tk-num tok-kind ! ;

\ cc-lex-number ( -- )  Hex if it starts 0x or 0X, octal if it starts with
\ 0 and another digit, else decimal.  The full spelling, including a
\ u/U/l/L suffix, is retained in tok-str-addr/len for type classification.
\ tok-num holds the value's unsigned 64-bit bit pattern.
: cc-lex-number
  cc-src-buf cc-src-pos @ + >r                    \ numeric token start
  cc-peek-char-2                                  ( c1 c2 )
  over [char] 0 = if,                             \ c1 == '0' ?
    dup [char] x = over [char] X = or if,         \ c2 == 'x' or 'X' ?
      2drop
      cc-next-char drop                           \ consume '0'
      cc-next-char drop                           \ consume 'x'/'X'
      cc-lex-number-hex
    else,
      digit? if,                                  \ c2 a digit: octal
        drop
        cc-next-char drop                         \ consume '0'
        cc-lex-number-oct
      else,
        drop cc-lex-number-dec
      then,
    then,
  else,
    2drop
    cc-lex-number-dec
  then,
  begin,
    cc-peek-char dup [char] u = over [char] U = or
    over [char] l = or  swap [char] L = or
  while,
    cc-next-char drop
  repeat,
  cc-src-buf cc-src-pos @ + r@ - tok-str-len !
  r> tok-str-addr ! ;

\ cc-lex-ident-or-kw ( -- )  Read [a-zA-Z_][a-zA-Z0-9_]* and check the
\ keyword table.  Sets tok-str-addr/len, then dispatches kind.  Macros are
\ already expanded (040-cc-prep.fth), so an identifier is just a name.
: cc-lex-ident-or-kw
  cc-src-buf cc-src-pos @ +                     \ start address
  [lit] 0                                       ( start len )
  begin,
    cc-eof? 0=
    cc-peek-char ident-cont? and
  while,
    cc-next-char drop
    1+
  repeat,
  tok-str-len !  tok-str-addr !
  cc-check-keyword ;

\ cc-lex-string ( -- )  Read "..." preserving escape sequences as literal
\ bytes (a \" inside the body is two bytes long; the closing quote is the
\ unescaped ").  Stores the slice as offset+len into cc-src-buf for later
\ string-pool insertion or escape decoding.
: cc-lex-string
  cc-next-char drop                             \ consume opening "
  cc-src-buf cc-src-pos @ +                     \ start address
  [lit] 0                                       ( start len )
  begin,
    cc-eof? 0=
    cc-peek-char [char] " <> and
  while,
    cc-peek-char backslash = if,                \ backslash: keep both bytes
      cc-next-char drop
      1+
      cc-eof? 0= if,
        cc-next-char drop
        1+
      then,
    else,
      cc-next-char drop
      1+
    then,
  repeat,
  cc-eof? 0= if, cc-next-char drop then,        \ consume closing "
  tok-str-len !  tok-str-addr !
  tk-str tok-kind ! ;

\ cc-decode-escape ( a -- byte n )  a is the address of what follows a
\ backslash; answer the byte the escape stands for and how many bytes the
\ escape takes after the backslash.  \n \t \r \a \b \f \v are the usual
\ control characters; \ooo (one to three octal digits, so \0 too) and
\ \xhh... (hex digits) give a byte by value; any other \c (including \\
\ \' \") stands for c itself.  The one table for both character literals
\ (cc-lex-char) and string literals (cc-emit-string-bytes, 090).
variable cc-esc-a
variable cc-esc-v
variable cc-esc-n
: cc-decode-escape
  dup cc-esc-a !  c@
  dup [char] x = if,
    drop  [lit] 0 cc-esc-v !  [lit] 1 cc-esc-n !
    begin,
      cc-esc-a @ cc-esc-n @ + c@  dup cc-hex-digit?
    while,
      cc-hex-digit-val  cc-esc-v @ [lit] 16 * +  cc-esc-v !
      [lit] 1 cc-esc-n +!
    repeat,
    drop  cc-esc-v @ [lit] 255 and  cc-esc-n @ exit,
  then,
  dup cc-octal-digit? if,
    drop  [lit] 0 cc-esc-v !  [lit] 0 cc-esc-n !
    begin,
      cc-esc-a @ cc-esc-n @ + c@
      dup cc-octal-digit?  cc-esc-n @ [lit] 3 < and
    while,
      [char] 0 -  cc-esc-v @ [lit] 8 * +  cc-esc-v !
      [lit] 1 cc-esc-n +!
    repeat,
    drop  cc-esc-v @ [lit] 255 and  cc-esc-n @ exit,
  then,
  dup [char] n = if, drop nl       [lit] 1 exit, then,
  dup [char] t = if, drop tab      [lit] 1 exit, then,
  dup [char] r = if, drop [lit] 13 [lit] 1 exit, then,
  dup [char] a = if, drop [lit]  7 [lit] 1 exit, then,
  dup [char] b = if, drop [lit]  8 [lit] 1 exit, then,
  dup [char] f = if, drop [lit] 12 [lit] 1 exit, then,
  dup [char] v = if, drop [lit] 11 [lit] 1 exit, then,
  [lit] 1 ;

\ cc-lex-char ( -- )  Read 'c' or '\c'.  Stores the byte value in tok-num.
: cc-lex-char
  cc-next-char drop                             \ consume opening '
  cc-peek-char backslash = if,                  \ escape
    cc-next-char drop                           \ consume backslash
    cc-src-buf cc-src-pos @ + cc-decode-escape  ( byte n )
    begin, dup while, cc-next-char drop 1- repeat,
    drop
  else,
    cc-next-char                                \ literal char
  then,
  tok-num !
  cc-eof? 0= if, cc-next-char drop then,        \ consume closing '
  tk-chr tok-kind ! ;

```

</details>

<details>
<summary>Recognizing punctuation · lines 445–621</summary>

```forth file=cc/050-cc-lex.fth
\ ===========================================================================
\ Punctuation: per-first-char handlers + dispatch
\ ===========================================================================
\ Each handler is entered after the first char has already been read.  It
\ checks for any multi-char follow-on, then stores the punct code in tok-num
\ and sets tok-kind to tk-punct.

: cc-punct-eq                                   \ '='  '=='
  cc-peek-char [char] = = if,
    cc-next-char drop  pt-eq-eq tok-num !
  else,
    [char] = tok-num !
  then,
  tk-punct tok-kind ! ;

: cc-punct-bang                                 \ '!'  '!='
  cc-peek-char [char] = = if,
    cc-next-char drop  pt-bang-eq tok-num !
  else,
    [char] ! tok-num !
  then,
  tk-punct tok-kind ! ;

: cc-punct-lt                                   \ '<' '<=' '<<' '<<='
  cc-peek-char [char] = = if,
    cc-next-char drop  pt-le tok-num !
  else,
    cc-peek-char [char] < = if,
      cc-next-char drop
      cc-peek-char [char] = = if,
        cc-next-char drop  pt-shl-eq tok-num !
      else,
        pt-shl tok-num !
      then,
    else,
      [char] < tok-num !
    then,
  then,
  tk-punct tok-kind ! ;

: cc-punct-gt                                   \ '>' '>=' '>>' '>>='
  cc-peek-char [char] = = if,
    cc-next-char drop  pt-ge tok-num !
  else,
    cc-peek-char [char] > = if,
      cc-next-char drop
      cc-peek-char [char] = = if,
        cc-next-char drop  pt-shr-eq tok-num !
      else,
        pt-shr tok-num !
      then,
    else,
      [char] > tok-num !
    then,
  then,
  tk-punct tok-kind ! ;

: cc-punct-amp                                  \ '&' '&&' '&='
  cc-peek-char [char] & = if,
    cc-next-char drop  pt-and-and tok-num !
  else,
    cc-peek-char [char] = = if,
      cc-next-char drop  pt-amp-eq tok-num !
    else,
      [char] & tok-num !
    then,
  then,
  tk-punct tok-kind ! ;

: cc-punct-pipe                                 \ '|' '||' '|='
  cc-peek-char [char] | = if,
    cc-next-char drop  pt-or-or tok-num !
  else,
    cc-peek-char [char] = = if,
      cc-next-char drop  pt-pipe-eq tok-num !
    else,
      [char] | tok-num !
    then,
  then,
  tk-punct tok-kind ! ;

: cc-punct-plus                                 \ '+' '++' '+='
  cc-peek-char [char] + = if,
    cc-next-char drop  pt-plus-plus tok-num !
  else,
    cc-peek-char [char] = = if,
      cc-next-char drop  pt-plus-eq tok-num !
    else,
      [char] + tok-num !
    then,
  then,
  tk-punct tok-kind ! ;

: cc-punct-minus                                \ '-' '--' '-=' '->'
  cc-peek-char [char] - = if,
    cc-next-char drop  pt-minus-minus tok-num !
  else,
    cc-peek-char [char] = = if,
      cc-next-char drop  pt-minus-eq tok-num !
    else,
      cc-peek-char [char] > = if,
        cc-next-char drop  pt-arrow tok-num !
      else,
        [char] - tok-num !
      then,
    then,
  then,
  tk-punct tok-kind ! ;

: cc-punct-star                                 \ '*' '*='
  cc-peek-char [char] = = if,
    cc-next-char drop  pt-star-eq tok-num !
  else,
    [char] * tok-num !
  then,
  tk-punct tok-kind ! ;

: cc-punct-slash                                \ '/' '/=' (// and /* handled earlier)
  cc-peek-char [char] = = if,
    cc-next-char drop  pt-slash-eq tok-num !
  else,
    [char] / tok-num !
  then,
  tk-punct tok-kind ! ;

: cc-punct-percent                              \ '%' '%='
  cc-peek-char [char] = = if,
    cc-next-char drop  pt-percent-eq tok-num !
  else,
    [char] % tok-num !
  then,
  tk-punct tok-kind ! ;

: cc-punct-caret                                \ '^' '^='
  cc-peek-char [char] = = if,
    cc-next-char drop  pt-caret-eq tok-num !
  else,
    [char] ^ tok-num !
  then,
  tk-punct tok-kind ! ;

: cc-punct-dot                                  \ '.' '...'
  cc-peek-char [char] . = if,
    cc-peek-char-2 nip [char] . = if,
      cc-next-char drop  cc-next-char drop
      pt-ellipsis tok-num !
    else,
      [char] . tok-num !
    then,
  else,
    [char] . tok-num !
  then,
  tk-punct tok-kind ! ;

\ cc-lex-punct ( -- )  Consume the next char and dispatch to a per-char
\ handler.  Single-char punctuation (; { } ( ) [ ] , ? : ~) falls through
\ to the default arm, which stores the byte itself as the punct code.
: cc-lex-punct
  cc-next-char                                  ( first-char )
  dup [char] = = if, drop cc-punct-eq      else,
  dup [char] ! = if, drop cc-punct-bang    else,
  dup [char] < = if, drop cc-punct-lt      else,
  dup [char] > = if, drop cc-punct-gt      else,
  dup [char] & = if, drop cc-punct-amp     else,
  dup [char] | = if, drop cc-punct-pipe    else,
  dup [char] + = if, drop cc-punct-plus    else,
  dup [char] - = if, drop cc-punct-minus   else,
  dup [char] * = if, drop cc-punct-star    else,
  dup [char] / = if, drop cc-punct-slash   else,
  dup [char] % = if, drop cc-punct-percent else,
  dup [char] ^ = if, drop cc-punct-caret   else,
  dup [char] . = if, drop cc-punct-dot     else,
    \ Default: single-char punct.
    tok-num ! tk-punct tok-kind !
  then, then, then, then, then, then, then,
  then, then, then, then, then, then, ;

```

</details>

<details>
<summary>Dispatch, lookahead and restoring a position · lines 622–685</summary>

```forth file=cc/050-cc-lex.fth
\ ===========================================================================
\ Top-level: cc-next-token
\ ===========================================================================

\ cc-next-token ( -- )  Skip ws/comments, dispatch on the first byte.
: cc-next-token
  cc-skip-ws-and-comments
  cc-eof? if,
    tk-eof tok-kind !
  else,
    cc-peek-char
    dup digit?       if, drop cc-lex-number          else,
    dup [char] " =   if, drop cc-lex-string          else,
    dup [char] ' =   if, drop cc-lex-char            else,
    dup ident-start? if, drop cc-lex-ident-or-kw     else,
      drop cc-lex-punct
    then, then, then, then,
  then, ;

\ ===========================================================================
\ The parser's interface: putback, mark and reset
\ ===========================================================================
\ The lexer reads one token at a time with no built-in peek.  A parser that
\ has read one token too many puts it back: cc-putback-token sets
\ cc-tok-pending, and the next cc-next-token-keep returns the same tok-*
\ state without advancing.

\ cc-next-token-keep ( -- )  Advance to the next token unless one is pending.
: cc-next-token-keep
  cc-tok-pending @ if,
    [lit] 0 cc-tok-pending !
  else,
    cc-next-token
  then, ;

\ cc-putback-token ( -- )  Mark the current tok-* as still-pending so the
\ next cc-next-token-keep returns it without advancing.
: cc-putback-token
  true cc-tok-pending ! ;

\ To look further ahead, a parser marks the whole lexer state (reader
\ cursor, line, current token, putback flag: the cc-lex-state block),
\ reads as many tokens as it likes, and resets to the mark.  A mark is any
\ cc-lex-state-size bytes of storage.

\ cc-lex-copy ( src dst -- )  Copy one lexer-state block, last cell first.
: cc-lex-copy
  cc-lex-state-size
  begin, dup while,
    [lit] 8 -                                   ( src dst off )
    >r  over r@ + @  over r@ + !  r>
  repeat,
  drop 2drop ;

\ cc-lex-mark ( buf -- )  Save the lexer state into buf.
: cc-lex-mark   cc-lex-state swap cc-lex-copy ;

\ cc-lex-reset ( buf -- )  Restore the lexer state saved by cc-lex-mark.
: cc-lex-reset  cc-lex-state cc-lex-copy ;

\ cc-peek-mark is the one mark every lookahead in the parser uses.  Between
\ marking and resetting, each of them only reads tokens, so no lookahead
\ can start while another is in progress and one buffer serves them all.
create cc-peek-mark  cc-lex-state-size allot
```

</details>

</details>
