# Types and names

How many bytes does `42` take? Its spelling in the source takes two.
The Forth cell holding its value takes eight. To decide how much space
a C object needs, ask about its **type**.

## Count bytes on the target

This compiler uses ILP32. An `int`, a `long` and a pointer each occupy
four bytes in a C object. A `long long` occupies eight.

There are two questions in `int main(void) { return 42; }`.
What is the type of the expression `42`? What type did `main` promise
to return? Here both answers are `int`. Replace `42` with `42LL` and
only the first answer changes. The compiler must remember both so it
can convert the result on the way out.

Think back to the spelling the lexer saved. `cc-integer-literal-type`
sees no suffix on `42`, and 42 fits in a signed 32-bit integer.
That selects `ty-int`. The parser saves the result in
`cc-last-expr-type`. The declared return type lives separately in
`cc-native-return-type`.

## Fit a type in one cell

How could we distinguish `int`, `int *` and `int **` using the
same base code for all three? Reserve part of the cell for the number
of stars. In this compiler `ty-int` is 2 and the number of pointer
levels goes on top of the stack.

```forth excerpt=cc/060-cc-types.fth lines=53-54
: ty-make
  swap [lit] 65536 *  swap +  ;               \ (base << 16) | ptr-depth
```

For `int *` start with `2 1`. After `swap` the stack is `1 2`.
Multiplying the 2 by 65,536 moves it sixteen bits to the left. The
last `swap +` adds 1, giving `0x00020001`. With no stars the code for
`int` is `0x00020000`. Both codes describe four-byte objects here.

Predict the code for `int **`. If we made its base type `long long`
instead, would the pointer need more space?

<details>
<summary>Check the two decisions</summary>

The two stars give `0x00020002`. The low byte is nonzero, so
`ty-size` returns four before it has to examine the base type. The
object at the far end of two dereferences can grow to eight bytes
while each pointer stays four.

</details>

A struct also needs a **descriptor**, a record of its layout. The
descriptor's address stays fixed in the arena. Its table of fields
can grow and move. After an append, look up a field again through
`cc-sd-field-rec` to get its current address.

## Find the visible declaration

A name like `main` reaches the lexer as a slice of source text. To
remember that it names a function returning `int`, the compiler assigns
it a symbol ID. The same ID indexes the name, kind, type and value in
separate arrays. For a defined function that value is its address in
the future program.

A hash selects a short list of candidates. `cc-sym-find` checks the
length and bytes of each live candidate, newest first. This order matters
when two declarations have exactly the same name.

```c example=compiler status=7
int main(void) {
    int x = 42;
    if (x) { int x = 7; return x; }
    return x;
}
```

Which `x` does each `return` read? Separate what the compiler sees
from the branch the program takes.

<details>
<summary>Trace the two scopes</summary>

At `if (x)` the outer `x` is visible. Entering the block saves the symbol
count. The next declaration adds a newer `x`, so the first `return` reads
the inner one. At `}`, `cc-scope-pop` unlinks the new entry, exposing the
outer `x` for the last `return`. The compiler emits both returns. At run
time 42 is nonzero, so the first one runs and the status is 7.

</details>

The parser now has a type for `42`. The next question is how to
[put that value into the executable](cc-output.md#carry-a-value-in-two-registers).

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
\ Depends on 010-lib.fth: constant, variable, [lit], if,/then,/else,, exit,,
\   begin,/while,/repeat,, +, -, *, /, =, dup, swap, drop, and, or, >, 1+,
\   @, !, c!, over; 020-cc-arena.fth: cc-check-cap, cc-alloc.

[lit] 0 constant ty-void
[lit] 1 constant ty-char
[lit] 2 constant ty-int
[lit] 3 constant ty-struct
[lit] 4 constant ty-func
[lit] 5 constant ty-short
[lit] 6 constant ty-long
[lit] 7 constant ty-float
[lit] 8 constant ty-double
[lit] 9 constant ty-uchar
[lit] 10 constant ty-ushort
[lit] 11 constant ty-uint
[lit] 12 constant ty-ulong
[lit] 13 constant ty-ldouble
[lit] 14 constant ty-array
\ The long long kinds rank above long.
[lit] 15 constant ty-llong
[lit] 16 constant ty-ullong
\ C99 _Bool: one byte holding 0 or 1, an unsigned type of lowest rank.
\ Conversion to it tests for nonzero; storage and loads are a byte's.
[lit] 17 constant ty-bool

\ Array nodes carry element type/descriptor, dimensions, size and alignment.
\ The last cell is the elements' qualifier set (110's cc-qualifier-bit:
\ const 1, volatile 2, restrict 4), 0 when unqualified: a pointer to the
\ node then points to qualified elements, as a pointer to const T would.
: cc-ad-type @ ;
: cc-ad-desc [lit] 8 + @ ;
: cc-ad-count [lit] 16 + @ ;
: cc-ad-inner [lit] 24 + @ ;
: cc-ad-size [lit] 32 + @ ;
: cc-ad-align [lit] 40 + @ ;

\ ty-make ( base ptrdepth -- ty )  Pack base and ptr-depth into one word.
: ty-make
  swap [lit] 65536 *  swap +  ;               \ (base << 16) | ptr-depth

\ ty-base ( ty -- base )  Extract the base kind (bits 16..31).
: ty-base
  [lit] 65536 /  [lit] 65535 and ;            \ shift right 16, mask low 16

\ ty-ptr ( ty -- depth )  Extract pointer depth (bits 0..7).
: ty-ptr
  [lit] 255 and ;

\ ty-size ( ty -- bytes )  Scalar/pointer storage size, not aggregate size.
\ The caller resolves struct descriptors before asking their size/alignment.
\ The model is ILP32: int, long and pointers are 4 bytes, long long is 8.
\ A float, double or long double travels as its bits in an 8-byte cell;
\ there is no floating-point arithmetic.  Every other size, struct layout,
\ sizeof and pointer step in the compiler comes from here and ty-align.
: ty-size
  dup ty-ptr if, drop [lit] 4 exit, then,
  ty-base
  dup ty-void = if, drop [lit] 0 exit, then,
  dup ty-char = over ty-uchar = or over ty-bool = or if, drop [lit] 1 exit, then,
  dup ty-short = over ty-ushort = or if, drop [lit] 2 exit, then,
  dup ty-int = over ty-uint = or over ty-long = or over ty-ulong = or if,
    drop [lit] 4 exit,
  then,
  drop [lit] 8 ;

\ ty-unsigned? ( ty -- flag )  Pointers compare as unsigned addresses.
\ Plain char is signed.
: ty-unsigned?
  dup ty-ptr [lit] 0 > if, drop true exit, then,
  ty-base
  dup ty-uchar = over ty-ushort = or
  over ty-uint = or over ty-ulong = or over ty-ullong = or
  swap ty-bool = or ;

\ ty-long-long? ( ty -- flag )  Scalar long long, signed or unsigned.
: ty-long-long?
  dup ty-ptr if, drop [lit] 0 exit, then,
  ty-base dup ty-llong = swap ty-ullong = or ;

\ ty-align ( ty -- bytes )  The i386 System V alignment inside a struct:
\ the size, but never more than 4, so long long and double sit on 4-byte
\ boundaries; void uses 1.  Struct/union alignment is cc-sd-align, not the
\ type word's fallback.
: ty-align
  ty-size
  dup 0= if, drop [lit] 1 then,
  dup [lit] 4 > if, drop [lit] 4 then, ;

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
  [lit] 1 cc-literal-long !
  over c@ >r swap 1+ swap 1-                      ( addr' len' ; R: letter )
  dup if,
    over c@ r@ = if, [lit] 2 cc-literal-long ! swap 1+ swap 1- then,
  then,
  r> drop ;
: cc-integer-suffix ( addr len -- flag )
  [lit] 0 cc-literal-unsigned ! [lit] 0 cc-literal-long !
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
  cc-integer-suffix 0= if, [lit] 240 cc-die then, ;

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
  tok-num @ 2^63 / if, ty-ullong [lit] 0 ty-make exit, then,
  cc-literal-long @ [lit] 1 > tok-num @ [lit] 4294967296 / or if,
    cc-literal-unsigned @ if, ty-ullong else, ty-llong then,
    [lit] 0 ty-make exit,
  then,
  cc-literal-unsigned @ 0= if,
    tok-num @ [lit] 2147483648 / 0= if,
      cc-literal-long @ if, ty-long else, ty-int then,
      [lit] 0 ty-make exit,
    then,
    tok-str-addr @ c@ [char] 0 <> if,
      ty-llong [lit] 0 ty-make exit,
    then,
  then,
  cc-literal-long @ if, ty-ulong else, ty-uint then,
  [lit] 0 ty-make ;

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

[lit] 1023 constant cc-sd-field-cap
[lit] 56 constant cc-sd-header-bytes
[lit] 8 constant cc-sd-initial-fields

: cc-sd-record-bytes
  [lit] 48 ;

\ cc-zalloc ( bytes -- addr )  Arena storage cleared to zero, so cells a
\ target adds read as 0 even where the arena reuses mapped memory.
: cc-zalloc
  dup cc-alloc                                   ( bytes addr )
  dup >r swap over +                             ( start end ; R: addr )
  begin, over over < while,
    swap [lit] 0 over c! 1+ swap
  repeat,
  drop drop r> ;

\ cc-sd-alloc ( -- desc )  A zeroed header with no field table yet.
: cc-sd-alloc  cc-sd-header-bytes cc-zalloc ;

: cc-sd-total-size      @ ;                            \ ( desc -- size )
: cc-sd-field-count     [lit] 8 + @ ;                  \ ( desc -- n )
: cc-sd-align           [lit] 16 + @ ;                 \ ( desc -- align )
: cc-sd-union?          [lit] 24 + @ ;                 \ ( desc -- flag )
: cc-sd-set-total-size  ! ;                            \ ( v desc -- )
: cc-sd-set-field-count [lit] 8 + ! ;                  \ ( v desc -- )
: cc-sd-set-align       [lit] 16 + ! ;                 \ ( v desc -- )
: cc-sd-set-union       [lit] 24 + ! ;                 \ ( v desc -- )
: cc-sd-table           [lit] 40 + @ ;                 \ ( desc -- addr )
: cc-sd-table-cap       [lit] 48 + @ ;                 \ ( desc -- n )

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
  cc-sd-grow-desc @ cc-sd-table-cap [lit] 2 *    ( need cap )
  dup cc-sd-initial-fields < if, drop cc-sd-initial-fields then,
  begin, over over > while, [lit] 2 * repeat,
  nip dup cc-sd-field-cap > if, drop cc-sd-field-cap then,
  dup cc-sd-record-bytes * cc-zalloc             ( cap new )
  cc-sd-grow-desc @ cc-sd-table over             ( cap new old new )
  cc-sd-grow-desc @ cc-sd-table-cap cc-sd-record-bytes *
  begin, dup while,                              ( cap new src dst n )
    >r over c@ over c! 1+ swap 1+ swap r> 1-
  repeat, drop 2drop                             ( cap new )
  cc-sd-grow-desc @ cc-sd-table over
  cc-sd-grow-desc @ cc-sd-table-cap cc-sd-record-bytes * cc-sd-table-moved
  cc-sd-grow-desc @ [lit] 40 + !
  cc-sd-grow-desc @ [lit] 48 + ! ;

\ cc-sd-field-rec ( desc i -- rec-addr )  Error 50 if record i would exceed
\ the target's member cap; grow the table when i is past its capacity.
: cc-sd-field-rec
  dup 1+ cc-sd-field-cap [lit] 50 cc-check-cap
  over cc-sd-table-cap over > 0= if, over over 1+ cc-sd-grow then,
  cc-sd-record-bytes * swap cc-sd-table + ;

\ Field-record accessors / mutators.  Each takes rec-addr on TOS.
: cc-sf-name-addr       @ ;                            \ ( rec -- a )
: cc-sf-name-len        [lit]  8 + @ ;                 \ ( rec -- u )
: cc-sf-type            [lit] 16 + @ ;                 \ ( rec -- ty )
: cc-sf-offset          [lit] 24 + @ ;                 \ ( rec -- off )
: cc-sf-desc            [lit] 32 + @ ;                 \ ( rec -- desc )
: cc-sf-array-len       [lit] 40 + @ ;                 \ ( rec -- n )

: cc-sf-set-name-addr   ! ;                            \ ( a rec -- )
: cc-sf-set-name-len    [lit]  8 + ! ;                 \ ( u rec -- )
: cc-sf-set-type        [lit] 16 + ! ;                 \ ( ty rec -- )
: cc-sf-set-offset      [lit] 24 + ! ;                 \ ( off rec -- )
: cc-sf-set-desc        [lit] 32 + ! ;                 \ ( desc rec -- )
: cc-sf-set-array-len   [lit] 40 + ! ;                 \ ( n rec -- )

\ A member that is an array of arrays is refused (213): a record has no
\ cell for the inner length.
: cc-sf-set-array-inner ( n rec -- )
  drop if, [lit] 213 cc-die then, ;
```

</details>

</details>

<details>
<summary>cc/070-cc-sym.fth · Symbols, name lookup and scopes</summary>

```forth file=cc/070-cc-sym.fth
\ 070-cc-sym.fth — symbol table for the C-subset compiler.
\
\ Ten parallel arrays indexed by symbol id (cell[], 030-cc-io.fth):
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
\ Depends on 010-lib.fth (constant, variable, create, allot, [lit], if,/then,,
\   0=, 1+, !, @, +!, -!, drop, swap, >r, r@, r>), 020-cc-arena.fth (cc-die,
\   cc-check-cap) and 030-cc-io.fth (cell[], cc-name-find).

[lit] 8192 constant cc-sym-cap

create cc-sym-name-addr  cc-sym-cap [lit] 8 * allot
create cc-sym-name-len   cc-sym-cap [lit] 8 * allot
create cc-sym-kind       cc-sym-cap [lit] 8 * allot
create cc-sym-type       cc-sym-cap [lit] 8 * allot
create cc-sym-val        cc-sym-cap [lit] 8 * allot
create cc-sym-extra      cc-sym-cap [lit] 8 * allot
create cc-sym-extra2     cc-sym-cap [lit] 8 * allot
create cc-sym-desc        cc-sym-cap [lit] 8 * allot
create cc-sym-inner       cc-sym-cap [lit] 8 * allot
\ Qualification provenance is separate from the encoded C type.
create cc-sym-qualified cc-sym-cap [lit] 8 * allot
variable cc-qualified-fields
\ A field's qualifier set (110's cc-qualifier-bit) lives in a list of
\ { next, record, set } nodes; the newest node for a record wins.
: cc-field-qualified ( record -- set )
  cc-qualified-fields @ begin, dup while,
    2dup [lit] 8 + @ = if, nip [lit] 16 + @ exit, then, @
  repeat, 2drop [lit] 0 ;
: cc-field-set-qualified ( set record -- )
  over if,
    [lit] 24 cc-alloc dup >r [lit] 8 + ! r@ [lit] 16 + !
    cc-qualified-fields @ r@ ! r> cc-qualified-fields !
  else, 2drop then, ;
variable cc-sym-count

\ Lookup by name goes through a hash table, as the preprocessor's macros
\ do (040): cc-sym-bucket holds, per cc-name-hash bucket (030), one more
\ than the id of the newest live symbol there (0 for none), and
\ cc-sym-hnext links each symbol to the next older one in its bucket (-1
\ at the end).  cc-scope-pop unlinks what it discards.
create cc-sym-bucket  cc-name-buckets [lit] 8 * allot
create cc-sym-hnext   cc-sym-cap [lit] 8 * allot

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

[lit] 64 constant cc-scope-cap
create cc-scope-stack  cc-scope-cap [lit] 8 * allot
variable cc-scope-depth

\ Symbol kinds.
[lit] 0 constant sk-global
[lit] 1 constant sk-local
[lit] 2 constant sk-func
[lit] 3 constant sk-struct
[lit] 4 constant sk-enum
[lit] 5 constant sk-typedef

\ ===========================================================================
\ Add / lookup
\ ===========================================================================

\ cc-sym-add ( name-addr name-len kind type val -- id )
\ Append a new symbol; return its id.  Dies with code 60 if the table
\ already holds cc-sym-cap symbols.
\ Stores fields by parking the new id on the return stack so each store
\ has a fresh copy to compute the slot address.
: cc-sym-add
  cc-sym-count @ 1+ cc-sym-cap [lit] 60 cc-check-cap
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
  [lit] 0 r@ cc-sym-extra  cell[] !
  [lit] 0 r@ cc-sym-extra2 cell[] !
  [lit] 0 r@ cc-sym-desc cell[] !
  [lit] 0 r@ cc-sym-inner cell[] !
  [lit] 0 r@ cc-sym-qualified cell[] !
  [lit] 1 cc-sym-count +!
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
  cc-scope-depth @ 1+ cc-scope-cap [lit] 61 cc-check-cap
  cc-sym-count @
  cc-scope-depth @ cc-scope-stack cell[] !
  [lit] 1 cc-scope-depth +! ;

\ cc-scope-pop ( -- )  Discard any symbols added since the matching push;
\ pops the marker off cc-scope-stack.  A pop with no push to match is a
\ parser bug: die with code 62.
: cc-scope-pop
  cc-scope-depth @ 0= if, [lit] 62 cc-die then,
  [lit] 1 cc-scope-depth -!
  cc-scope-depth @ cc-scope-stack cell[] @       ( mark )
  begin, cc-sym-count @ over > while,
    [lit] 1 cc-sym-count -!  cc-sym-count @ cc-sym-unlink
  repeat, drop ;
```

</details>
