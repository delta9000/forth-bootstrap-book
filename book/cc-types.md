# Why a number needs a type

Add two letters to the number in `return 42;`. The source
gets longer. Will the executable grow too?

```c
int main(void) { return 42LL; }
```

<details>
<summary>Try both spellings with the same compiler</summary>

After the [Bash setup](cc-first.md#set-up-the-file), use the
`pair` step from the previous chapter. If you typed that
version, use `build` without the name in both lines.

```sh
(
  set -eu
  printf '%s\n' 'int main(void) { return 42; }' | build pair
  cp "$work/out" "$work/short"
  printf '%s\n' 'int main(void) { return 42LL; }' | build pair
  cmp "$work/short" "$work/out"
)
```

`cmp` stays silent. Both files have 99 bytes and exit with 42.

</details>

With `build pair`, both spellings give us the same six bytes
of instructions and the same eight-byte value in `edx:eax`.
If the load can't tell us which type we have, what can?

## Where do the letters go?

The decimal loop stops at the first `L`, at byte 26. Why doesn't
the parser get `LL` as a separate token?

Before calling the decimal loop, `cc-lex-number` saves the address
of the `4`. When the loop returns, `cc-lex-number` reads the suffix
`LL`. The semicolon is at byte 28, so the full spelling takes
28 − 24 = 4 bytes. The lexer stores the start address in
`tok-str-addr` and the length in `tok-str-len`. The parser can
then read the spelling directly from `cc-src-buf`.

| Spelling from byte 24 | `tok-num` | `tok-str-len` | Next unread byte |
|---|---:|---:|---|
| `42` | 42 | 2 | `;` at 26 |
| `42LL` | 42 | 4 | `;` at 28 |

## Count bytes on the target

On our i386 target an `int`, a `long` and a pointer each occupy
four bytes. That's what **ILP32** means. A pointer holds an
address. A `long long` occupies eight bytes.

Once `pair,` knows the token is a number, it uses only the value
in `tok-num`. The full parser calls `cc-integer-literal-type`
to check both the spelling and the value.
With no suffix, 42 fits a signed 32-bit `int`. The suffix `LL`
selects `long long` even for a small value.

| Statement inside `int main(void)` | Type of the expression | Declared return type |
|---|---|---|
| `return 42;` | `int` | `int` |
| `return 42LL;` | `long long` | `int` |

Compare `84 / 2` with `84LL / 2`. The loads are identical.
Are both divisions of type `int`? In the second expression
the left operand is a `long long`. C converts the right operand to
`long long` before the division. Even though `main` returns
`int`, that conversion back to `int` comes **after** the division.

## Fit a type in one cell

The compiler stores a type code in one Forth cell. We loaded
`ty-make` with the `pair` step. It takes the base type and the
number of pointer levels, with the count on top.

```forth excerpt=cc/060-cc-types.fth lines=53-54
: ty-make
  swap 65536 *  swap +  ;                     \ (base << 16) | ptr-depth
```

The base code `ty-int` is 2. For a plain `int` we start with `2 0`.
`swap` gives `0 2`. Multiplication by 65,536 moves the 2 left by
sixteen bits. Finally `swap +` adds zero, giving `0x00020000`.
For `int *`, start with `2 1` and get `0x00020001`.

How does the compiler get a size from that code? For `0x00020000`,
`ty-size` finds zero pointer levels, extracts the base code 2 with
`ty-base` and returns 4 bytes for an `int`. For `0x00020001`,
`ty-size` sees one pointer level and immediately returns 4 bytes,
the size of a pointer on this target.

**Your turn.** `ty-llong` is 15. Which type code belongs to
`42LL`? How many bytes would `ty-size` give us?

<details>
<summary>Check the type before dividing</summary>

Multiply 15 by 65,536 and add zero pointer levels to get
`0x000f0000`. That code gives a size of eight bytes. Our
32-bit division instruction alone can't implement general
64-bit division.

</details>

When the [expression parser](cc-expressions.md) sees `/` in
`84LL / 2`, it needs the type of `84LL`. Reading 2 will reuse
the same cells. What must we save before we read on?

## Source for types and symbols

<details>
<summary>cc/060-cc-types.fth · Types</summary>

<details>
<summary>Type codes, sizes and integer literals · lines 1–184</summary>

```forth file=cc/060-cc-types.fth
\ 060-cc-types.fth — C type encoding for the C-subset compiler.
\
\ A type is one machine word:
\   bits[ 0.. 7] = pointer depth (0 = scalar T, 1 = T*, 2 = T**, ...)
\   bits[ 8..15] = always 0
\   bits[16..31] = base kind (one of ty-* below)
\
\ Struct and function types use base = ty-struct / ty-func.  The type word
\ does not say which struct: the descriptor pointer lives in the symbol
\ table — the tag's sk-struct entry keeps it in val, and a struct-typed
\ variable keeps it in its struct-desc cell (070-cc-sym.fth) — and in a
\ field record's pointee slot (below).  The caller resolves it before any
\ size-of/field-offset query.
\
\ Depends on 010-lib.fth: constant, variable, if,/then,/else,, exit,,
\   begin,/while,/repeat,, +, -, *, /, =, dup, swap, drop, and, or, >, 1+,
\   @, !, c!, over; 020-cc-arena.fth: cc-check-cap, cc-alloc.

0 constant ty-void
1 constant ty-char
2 constant ty-int
3 constant ty-struct
4 constant ty-func
5 constant ty-short
6 constant ty-long
7 constant ty-float
8 constant ty-double
9 constant ty-uchar
10 constant ty-ushort
11 constant ty-uint
12 constant ty-ulong
13 constant ty-ldouble
14 constant ty-array
\ The long long kinds rank above long.
15 constant ty-llong
16 constant ty-ullong
\ C99 _Bool: one byte holding 0 or 1, an unsigned type of lowest rank.
\ Conversion to it tests for nonzero; storage and loads are a byte's.
17 constant ty-bool

\ Array nodes carry element type/descriptor, dimensions, size and alignment.
\ The last cell is the elements' qualifier set (110's cc-qualifier-bit:
\ const 1, volatile 2, restrict 4), 0 when unqualified: a pointer to the
\ node then points to qualified elements, as a pointer to const T would.
: cc-ad-type @ ;
: cc-ad-desc 8 + @ ;
: cc-ad-count 16 + @ ;
: cc-ad-inner 24 + @ ;
: cc-ad-size 32 + @ ;
: cc-ad-align 40 + @ ;

\ ty-make ( base ptrdepth -- ty )  Pack base and ptr-depth into one word.
: ty-make
  swap 65536 *  swap +  ;                     \ (base << 16) | ptr-depth

\ ty-base ( ty -- base )  Extract the base kind (bits 16..31).
: ty-base
  65536 /  65535 and ;                        \ shift right 16, mask low 16

\ ty-ptr ( ty -- depth )  Extract pointer depth (bits 0..7).
: ty-ptr
  255 and ;

\ ty-size ( ty -- bytes )  Scalar/pointer storage size, not aggregate size.
\ The caller resolves struct descriptors before asking their size/alignment.
\ The model is ILP32: int, long and pointers are 4 bytes, long long is 8.
\ A float, double or long double travels as its bits in an 8-byte cell;
\ there is no floating-point arithmetic.  Every other size, struct layout,
\ sizeof and pointer step in the compiler comes from here and ty-align.
: ty-size
  dup ty-ptr if, drop 4 exit, then,
  ty-base
  dup ty-void = if, drop 0 exit, then,
  dup ty-char = over ty-uchar = or over ty-bool = or if, drop 1 exit, then,
  dup ty-short = over ty-ushort = or if, drop 2 exit, then,
  dup ty-int = over ty-uint = or over ty-long = or over ty-ulong = or if,
    drop 4 exit,
  then,
  drop 8 ;

\ ty-unsigned? ( ty -- flag )  Pointers compare as unsigned addresses.
\ Plain char is signed.
: ty-unsigned?
  dup ty-ptr 0 > if, drop true exit, then,
  ty-base
  dup ty-uchar = over ty-ushort = or
  over ty-uint = or over ty-ulong = or over ty-ullong = or
  swap ty-bool = or ;

\ ty-long-long? ( ty -- flag )  Scalar long long, signed or unsigned.
: ty-long-long?
  dup ty-ptr if, drop 0 exit, then,
  ty-base dup ty-llong = swap ty-ullong = or ;

\ ty-align ( ty -- bytes )  The i386 System V alignment inside a struct:
\ the size, but never more than 4, so long long and double sit on 4-byte
\ boundaries; void uses 1.  Struct/union alignment is cc-sd-align, not the
\ type word's fallback.
: ty-align
  ty-size
  dup 0= if, drop 1 then,
  dup 4 > if, drop 4 then, ;

\ cc-integer-suffix ( addr len -- flag )  The one integer-suffix parser,
\ shared by literal typing below and the constant evaluator (100).  The
\ text addr len starts at the suffix's first letter; flag is true only if
\ all of it is one C suffix: an optional U on either side of an optional
\ l, L, ll or LL (C90 6.1.3.2 plus long long).  So 1LLL, 1lL, 1LUL and
\ 1uu are false.  cc-literal-unsigned and cc-literal-long (0, 1 or 2)
\ record what was read.
variable cc-literal-unsigned
variable cc-literal-long
: cc-integer-suffix-u ( addr len -- addr' len' )
  dup 0= if, exit, then,
  cc-literal-unsigned @ if, exit, then,
  over c@ dup [char] u = swap [char] U = or if,
    true cc-literal-unsigned ! swap 1+ swap 1-
  then, ;
: cc-integer-suffix-l ( addr len -- addr' len' )
  dup 0= if, exit, then,
  over c@ dup [char] l = swap [char] L = or 0= if, exit, then,
  1 cc-literal-long !
  over c@ >r swap 1+ swap 1-                      ( addr' len' ; R: letter )
  dup if,
    over c@ r@ = if, 2 cc-literal-long ! swap 1+ swap 1- then,
  then,
  r> drop ;
: cc-integer-suffix ( addr len -- flag )
  0 cc-literal-unsigned ! 0 cc-literal-long !
  cc-integer-suffix-u cc-integer-suffix-l cc-integer-suffix-u
  nip 0= ;

\ cc-integer-suffix-letter? ( c -- flag )  u, U, l or L.
: cc-integer-suffix-letter?
  dup [char] u = over [char] U = or
  over [char] l = or swap [char] L = or ;

\ cc-integer-suffix-start ( addr len -- addr' len' )  Step over the
\ digits to the first suffix letter, or to the end.
: cc-integer-suffix-start
  begin, dup while,
    over c@ cc-integer-suffix-letter? if, exit, then,
    swap 1+ swap 1-
  repeat, ;

\ cc-integer-literal-check ( -- )  Parse the current tk-num token's
\ suffix, the letters the lexer (050) kept after the digits; no hex digit
\ is one of them.  A malformed suffix is 240, the constant evaluator's
\ code for an unsupported constant form, in every expression context.
: cc-integer-literal-check
  tok-str-addr @ tok-str-len @ cc-integer-suffix-start
  cc-integer-suffix 0= if, 240 cc-die then, ;

\ cc-integer-literal-type ( -- ty )  Type of the current tk-num token under
\ ILP32 (C99 6.4.4.1).  The original spelling (050) distinguishes decimal
\ from hex/octal and keeps the U/L/LL suffixes.  int and long both hold 31
\ bits, their unsigned kinds 32, and the long long kinds take what is wider:
\   bit 63 set                        unsigned long long
\   an LL suffix, or 2^32 and above   long long, unsigned with a U
\   a U suffix                        unsigned int, unsigned long with an L
\   below 2^31                        int, long with an L
\   2^31 to 2^32-1, decimal           long long
\   2^31 to 2^32-1, hex or octal      unsigned int, unsigned long with an L
\ A leading 0 marks hex and octal.  Range tests use unsigned division, so
\ bit-63-set constants stay correct.
: cc-integer-literal-type
  cc-integer-literal-check
  tok-num @ 2^63 / if, ty-ullong 0 ty-make exit, then,
  cc-literal-long @ 1 > tok-num @ 4294967296 / or if,
    cc-literal-unsigned @ if, ty-ullong else, ty-llong then,
    0 ty-make exit,
  then,
  cc-literal-unsigned @ 0= if,
    tok-num @ 2147483648 / 0= if,
      cc-literal-long @ if, ty-long else, ty-int then,
      0 ty-make exit,
    then,
    tok-str-addr @ c@ [char] 0 <> if,
      ty-llong 0 ty-make exit,
    then,
  then,
  cc-literal-long @ if, ty-ulong else, ty-uint then,
  0 ty-make ;

```

</details>

<details>
<summary>Struct descriptors and fields · lines 185–299</summary>

```forth file=cc/060-cc-types.fth
\ ===========================================================================
\ Struct descriptor accessors.
\ ===========================================================================
\ A struct/union descriptor (allocated via cc-sd-alloc) is a fixed header
\ whose address never changes, plus a separately allocated field table:
\
\   offset  0: total-size (bytes)
\   offset  8: field-count
\   offset 16: aggregate alignment
\   offset 24: is-union flag
\   offset 32: unused
\   offset 40: field-table address (0 until the first field)
\   offset 48: field-table capacity, in records
\
\ Field i's record is at table + i*record-bytes.  A record is 6 cells:
\     +  0: name-addr
\     +  8: name-len
\     + 16: field type (array element type when array-len is nonzero)
\     + 24: field offset (bytes from aggregate base)
\     + 32: aggregate/pointee descriptor, or 0
\     + 40: array length (0 for a scalar)
\
\ The table starts with room
\ for 8 records and doubles when an append needs more, so small structs
\ stay small.  The live table holds fewer than twice the records in use,
\ but each outgrown table stays behind in the bump arena: together they
\ hold 8 + 16 + ... + C records for a final capacity C, under four times
\ the member count.  513 members leave tables of 8, 16, ... 512 and the
\ capped 1023, 2,039 records (about 4x).  The cap
\ is policy, not storage: 1023 members is C99's translation limit for one
\ struct or union (5.2.4.1).

1023 constant cc-sd-field-cap
56 constant cc-sd-header-bytes
8 constant cc-sd-initial-fields

: cc-sd-record-bytes
  48 ;

\ cc-zalloc ( bytes -- addr )  Arena storage cleared to zero, so cells a
\ target adds read as 0 even where the arena reuses mapped memory.
: cc-zalloc
  dup cc-alloc                                   ( bytes addr )
  dup >r swap over +                             ( start end ; R: addr )
  begin, over over < while,
    swap 0 over c! 1+ swap
  repeat,
  drop drop r> ;

\ cc-sd-alloc ( -- desc )  A zeroed header with no field table yet.
: cc-sd-alloc  cc-sd-header-bytes cc-zalloc ;

: cc-sd-total-size      @ ;                            \ ( desc -- size )
: cc-sd-field-count     8 + @ ;                        \ ( desc -- n )
: cc-sd-align           16 + @ ;                       \ ( desc -- align )
: cc-sd-union?          24 + @ ;                       \ ( desc -- flag )
: cc-sd-set-total-size  ! ;                            \ ( v desc -- )
: cc-sd-set-field-count 8 + ! ;                        \ ( v desc -- )
: cc-sd-set-align       16 + ! ;                       \ ( v desc -- )
: cc-sd-set-union       24 + ! ;                       \ ( v desc -- )
: cc-sd-table           40 + @ ;                       \ ( desc -- addr )
: cc-sd-table-cap       48 + @ ;                       \ ( desc -- n )

\ cc-sd-grow ( desc need -- )  Replace the table with a zeroed one holding
\ at least need records (double, at least 8, at most the field cap) and
\ copy the old records across.  The old table stays behind in the arena,
\ so a record address taken before an append to the same descriptor is
\ stale afterwards; callers fetch each record after any such append.
\ cc-sd-table-moved ( old new bytes -- ) lets side tables keyed by record
\ address follow the records (115-cc-native.fth: field qualification).
defer cc-sd-table-moved                           \ 115: cc-nqualified-move
variable cc-sd-grow-desc
: cc-sd-grow
  swap cc-sd-grow-desc !                         ( need )
  cc-sd-grow-desc @ cc-sd-table-cap 2 *          ( need cap )
  dup cc-sd-initial-fields < if, drop cc-sd-initial-fields then,
  begin, over over > while, 2 * repeat,
  nip dup cc-sd-field-cap > if, drop cc-sd-field-cap then,
  dup cc-sd-record-bytes * cc-zalloc             ( cap new )
  cc-sd-grow-desc @ cc-sd-table over             ( cap new old new )
  cc-sd-grow-desc @ cc-sd-table-cap cc-sd-record-bytes *
  begin, dup while,                              ( cap new src dst n )
    >r over c@ over c! 1+ swap 1+ swap r> 1-
  repeat, drop 2drop                             ( cap new )
  cc-sd-grow-desc @ cc-sd-table over
  cc-sd-grow-desc @ cc-sd-table-cap cc-sd-record-bytes * cc-sd-table-moved
  cc-sd-grow-desc @ 40 + !
  cc-sd-grow-desc @ 48 + ! ;

\ cc-sd-field-rec ( desc i -- rec-addr )  Error 50 if record i would exceed
\ the target's member cap; grow the table when i is past its capacity.
: cc-sd-field-rec
  dup 1+ cc-sd-field-cap 50 cc-check-cap
  over cc-sd-table-cap over > 0= if, over over 1+ cc-sd-grow then,
  cc-sd-record-bytes * swap cc-sd-table + ;

\ Field-record accessors / mutators.  Each takes rec-addr on TOS.
: cc-sf-name-addr       @ ;                            \ ( rec -- a )
: cc-sf-name-len         8 + @ ;                       \ ( rec -- u )
: cc-sf-type            16 + @ ;                       \ ( rec -- ty )
: cc-sf-offset          24 + @ ;                       \ ( rec -- off )
: cc-sf-desc            32 + @ ;                       \ ( rec -- desc )
: cc-sf-array-len       40 + @ ;                       \ ( rec -- n )

: cc-sf-set-name-addr   ! ;                            \ ( a rec -- )
: cc-sf-set-name-len     8 + ! ;                       \ ( u rec -- )
: cc-sf-set-type        16 + ! ;                       \ ( ty rec -- )
: cc-sf-set-offset      24 + ! ;                       \ ( off rec -- )
: cc-sf-set-desc        32 + ! ;                       \ ( desc rec -- )
: cc-sf-set-array-len   40 + ! ;                       \ ( n rec -- )

\ A member that is an array of arrays is refused (213): a record has no
\ cell for the inner length.
: cc-sf-set-array-inner ( n rec -- )
  drop if, 213 cc-die then, ;
```

</details>

</details>

<details>
<summary>cc/070-cc-sym.fth · Symbols, name lookup and scopes</summary>

```forth file=cc/070-cc-sym.fth
\ 070-cc-sym.fth — symbol table for the C-subset compiler.
\
\ Ten parallel arrays indexed by symbol id (cell[], 010-lib.fth):
\   cc-sym-name-addr [id] : pointer into cc-src-buf where the name begins
\   cc-sym-name-len  [id] : length of the name in bytes
\   cc-sym-kind      [id] : sk-* (global/local/func/struct/enum/typedef)
\   cc-sym-type      [id] : encoded type word from cc-types
\   cc-sym-val       [id] : kind-specific payload
\                            sk-global/sk-func: globals-buf offset / vaddr
\                            sk-local         : slot index (disp -8*(slot+1))
\                            sk-struct        : arena-pointer to descriptor
\                            sk-enum          : integer value
\                            sk-typedef       : encoded type word
\   cc-sym-extra     [id] : array length or pending calls
\   cc-sym-extra2    [id] : object size or pending function addresses
\   cc-sym-desc      [id] : type descriptor
\   cc-sym-inner     [id] : inner array information
\   cc-sym-qualified [id] : type qualifiers
\
\ Scope markers stored in cc-scope-stack (push records the current sym-count;
\ pop restores it, discarding all symbols added since the matching push).
\
\ Depends on 010-lib.fth (constant, variable, create, allot, if,/then,,
\   0=, 1+, !, @, +!, -!, drop, swap, >r, r@, r>, cell[]), 020-cc-arena.fth
\   (cc-die, cc-check-cap) and 030-cc-io.fth (cc-name-find).

8192 constant cc-sym-cap

create cc-sym-name-addr  cc-sym-cap 8 * allot
create cc-sym-name-len   cc-sym-cap 8 * allot
create cc-sym-kind       cc-sym-cap 8 * allot
create cc-sym-type       cc-sym-cap 8 * allot
create cc-sym-val        cc-sym-cap 8 * allot
create cc-sym-extra      cc-sym-cap 8 * allot
create cc-sym-extra2     cc-sym-cap 8 * allot
create cc-sym-desc        cc-sym-cap 8 * allot
create cc-sym-inner       cc-sym-cap 8 * allot
\ Qualification provenance is separate from the encoded C type.
create cc-sym-qualified cc-sym-cap 8 * allot
variable cc-qualified-fields
\ A field's qualifier set (110's cc-qualifier-bit) lives in a list of
\ { next, record, set } nodes; the newest node for a record wins.
: cc-field-qualified ( record -- set )
  cc-qualified-fields @ begin, dup while,
    2dup 8 + @ = if, nip 16 + @ exit, then, @
  repeat, 2drop 0 ;
: cc-field-set-qualified ( set record -- )
  over if,
    24 cc-alloc dup >r 8 + ! r@ 16 + !
    cc-qualified-fields @ r@ ! r> cc-qualified-fields !
  else, 2drop then, ;
variable cc-sym-count

\ Lookup by name goes through a hash table, as the preprocessor's macros
\ do (040): cc-sym-bucket holds, per cc-name-hash bucket (030), one more
\ than the id of the newest live symbol there (0 for none), and
\ cc-sym-hnext links each symbol to the next older one in its bucket (-1
\ at the end).  cc-scope-pop unlinks what it discards.
create cc-sym-bucket  cc-name-buckets 8 * allot
create cc-sym-hnext   cc-sym-cap 8 * allot

\ cc-sym-bucket-of ( id -- addr )  The bucket of symbol id's name.
: cc-sym-bucket-of
  dup cc-sym-name-addr cell[] @ swap cc-sym-name-len cell[] @
  cc-name-hash cc-sym-bucket cell[] ;

\ cc-sym-link ( id -- )  Put symbol id, whose name is filed, at the head
\ of its bucket.  Entries at id or above were discarded without
\ cc-scope-pop (a count stored directly): leave them out of the chain.
: cc-sym-link
  >r  r@ cc-sym-bucket-of
  dup @ 1-
  begin, dup r@ < 0= while, cc-sym-hnext cell[] @ repeat,
  r@ cc-sym-hnext cell[] !
  r> 1+ swap ! ;

\ cc-sym-unlink ( id -- )  Take symbol id, the newest in its bucket, out.
: cc-sym-unlink
  dup cc-sym-hnext cell[] @ 1+  swap cc-sym-bucket-of ! ;

64 constant cc-scope-cap
create cc-scope-stack  cc-scope-cap 8 * allot
variable cc-scope-depth

\ Symbol kinds.
0 constant sk-global
1 constant sk-local
2 constant sk-func
3 constant sk-struct
4 constant sk-enum
5 constant sk-typedef

\ ===========================================================================
\ Add / lookup
\ ===========================================================================

\ cc-sym-add ( name-addr name-len kind type val -- id )
\ Append a new symbol; return its id.  Dies with code 60 if the table
\ already holds cc-sym-cap symbols.
\ Stores fields by parking the new id on the return stack so each store
\ has a fresh copy to compute the slot address.
: cc-sym-add
  cc-sym-count @ 1+ cc-sym-cap 60 cc-check-cap
  cc-sym-count @                                 ( a u k t v id )
  >r                                              \ R: id
  r@ cc-sym-val       cell[] !                   \ store val
  r@ cc-sym-type      cell[] !                   \ store type
  r@ cc-sym-kind      cell[] !                   \ store kind
  r@ cc-sym-name-len  cell[] !                   \ store name-len
  r@ cc-sym-name-addr cell[] !                   \ store name-addr
  r@ cc-sym-link                                 \ file it under its hash
  \ Extra is reused across scope pops; zero it on every add so callers don't
  \ inherit a stale value (sk-local array-len, sk-func fixup-list, etc.).
  0 r@ cc-sym-extra  cell[] !
  0 r@ cc-sym-extra2 cell[] !
  0 r@ cc-sym-desc cell[] !
  0 r@ cc-sym-inner cell[] !
  0 r@ cc-sym-qualified cell[] !
  1 cc-sym-count +!
  r> ;

\ cc-sym-find ( name-addr name-len -- id-or-neg1 )
\ The walk goes newest first along the name's bucket and returns at the
\ first match, which gives innermost-scope semantics: -1 means "not
\ found", anything >= 0 is the matched id.
: cc-sym-find
  cc-nf-u ! cc-nf-a !
  cc-nf-a @ cc-nf-u @ cc-name-hash cc-sym-bucket cell[] @ 1-     ( id )
  begin, dup 0< 0= while,
    dup cc-sym-count @ < over cc-sym-name-len cell[] @ cc-nf-u @ = and if,
      dup cc-sym-name-addr cell[] @ cc-nf-a @ cc-nf-u @ bytes-eq if, exit, then,
    then,
    cc-sym-hnext cell[] @
  repeat, ;

\ ===========================================================================
\ Field accessors / mutators (all take id on TOS).
\ ===========================================================================

: cc-sym-kind-of       cc-sym-kind      cell[] @ ;       \ ( id -- kind )
: cc-sym-type-of       cc-sym-type      cell[] @ ;       \ ( id -- ty   )
: cc-sym-val-of        cc-sym-val       cell[] @ ;       \ ( id -- val  )

\ cc-sym-extra holds an object's array length (0 for a scalar) or a
\ function's call fixups.
: cc-sym-array-len-of     cc-sym-extra     cell[] @ ;  \ ( id -- n    )
: cc-sym-set-array-len    cc-sym-extra     cell[] ! ;  \ ( n id --    )
\ The descriptor has its own cell. An array of structs needs both
\ an element count and a descriptor.
: cc-sym-struct-desc-of
  cc-sym-desc cell[] @ ;  \ ( id -- desc )
: cc-sym-set-struct-desc
  cc-sym-desc cell[] ! ;
: cc-sym-array-inner-of cc-sym-inner cell[] @ ;
: cc-sym-set-array-inner cc-sym-inner cell[] ! ;  \ ( desc id -- )
\   call fixups: for an sk-func not yet defined, the head of the list of
\   `call rel32` sites waiting for its address.  This word gives the cell's
\   address, so the list code can push onto it (0 = no pending calls).
: cc-sym-call-fixups cc-sym-extra cell[] ;
\ cc-sym-extra2 holds object size in bytes or, for a function,
\   address fixups: the head of the list of `mov eax, imm32` sites that
\   load the function's address before it is defined (a forward-declared
\   function used as a value, e.g. `common_recursion(expression)` before
\   expression's body).  cc-parse-function patches each imm32 to the real
\   vaddr when it reaches the definition.  0 = no pending loads.
: cc-sym-addr-fixups cc-sym-extra2 cell[] ;
: cc-sym-object-size-of cc-sym-extra2 cell[] @ ;
: cc-sym-set-object-size cc-sym-extra2 cell[] ! ;    \ ( id -- cell )

\ ===========================================================================
\ Scopes
\ ===========================================================================

\ cc-scope-push ( -- )  Mark the current sym-count as a scope boundary.
\ Dies with code 61 past cc-scope-cap nested scopes.
: cc-scope-push
  cc-scope-depth @ 1+ cc-scope-cap 61 cc-check-cap
  cc-sym-count @
  cc-scope-depth @ cc-scope-stack cell[] !
  1 cc-scope-depth +! ;

\ cc-scope-pop ( -- )  Discard any symbols added since the matching push;
\ pops the marker off cc-scope-stack.  A pop with no push to match is a
\ parser bug: die with code 62.
: cc-scope-pop
  cc-scope-depth @ 0= if, 62 cc-die then,
  1 cc-scope-depth -!
  cc-scope-depth @ cc-scope-stack cell[] @       ( mark )
  begin, cc-sym-count @ over > while,
    1 cc-sym-count -!  cc-sym-count @ cc-sym-unlink
  repeat, drop ;
```

</details>
