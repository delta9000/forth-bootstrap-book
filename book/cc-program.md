# From declarations to a running program

We have seen the code for `return 42;`. To find out how it reaches
the shell, follow the original test job twice. First follow the compiler
as it discovers `main`. Then follow the processor from the entry address.

## Compile the definition

In `int main(void)`, `int` supplies the base type. The rest is a
**declarator**. It names `main` and tells us this is a function.
`cc-nfunction-suffix` saves the lexer state at the opening parenthesis
and skips over the parameter list. The next token matters. A semicolon
would end a declaration. The opening brace starts the definition.

`cc-native-function` records the function address and returns to the
saved parameter list. Here `void` followed by `)` means there are no
parameters. An automatic local variable would get space in the
**frame**, the stack area reserved for this call. The compiler can count
the slots only as it reads the body. It leaves a field in the first
instructions and fills in the frame allocation after the closing brace.

`cc-native-program` emits the entry routine first, then a system call
helper, then the code for the C source. After the declarations it
finishes the initializer code and checks for unresolved functions.
`cc-check-fns-defined` refuses a pending function reference with error
206 and a missing `main` with error 207. On success `cc-patch-call-main`
can finish the [call we calculated](cc-output.md#finish-a-call-after-writing-it).

A useful check is to find where the first byte of `return 42;`
can go. `main` starts at `0xc0`. Before the body the compiler writes
a **prologue**, twelve bytes that save the caller's frame pointer
and set up this call's frame. Even with no local variables, the
instruction that reserves their space has a four-byte field filled
with zero. Add twelve to `0xc0` and you get `0xcc`, exactly where
[the load starts](load.md#follow-42-from-text-to-exit-status).

## Start the executable

The file order lets us find an instruction. To find the next one
executed, follow the branches. In the original test program these
are the key file offsets.

| Offset | What runs |
|---|---|
| `0x54` | The entry routine checks the program break and clears space below the initial stack pointer. |
| `0x7e` | A call reaches `0xe1`. There are no static initializers, so a single `ret` brings us back to `0x83`. |
| `0x90` | The routine has supplied the argument count and argument vector in eight-byte slots. It calls `main` at `0xc0`, which ignores those arguments. |
| `0xcc` | The instructions for `42` put the result in `edx:eax`. The return from `main` resumes at `0x95`. |
| `0x95` | The routine copies `eax` into `ebx`, sets `eax` to the exit call number 1 and executes `int 0x80`. The shell sees status 42. |

At `0xd7` the last byte of the epilogue is `c3`, a plain `ret`.
The generated C call saved a four-byte address. The extra four
bytes in a Forth return cell belong to the seed's calling convention.
Here the next instruction runs at `0x95`. Why does the file still
have room for more code after `0xd7`?

<details>
<summary>What if control reached the closing brace?</summary>

The compiler always writes a fallback return after the body. At
`0xd8` it clears both halves of the result and then emits another
epilogue. Our explicit return skips that code. The byte at
`0xe1` is the separate return for the empty initializer routine.

</details>

The program break marks the end of the process's data allocation.
Under builder-hex0 a later request to grow it can clear memory holding
globals. The entry routine requests a higher break first if necessary,
before any initializer writes a value there. It also clears one MiB
below the initial stack pointer to avoid carrying bytes between programs
on that kernel.

Why is there code for `__native_syscall` at `0x9e` even though `main`
never calls it?

<details>
<summary>Find the call that runs during compilation</summary>

The Forth word `cc-native-program` invokes `cc-native-runtime-fwd`
unconditionally. Its definition emits that helper into every executable.
A C library can call it to request a kernel service. Our example uses
the exit instruction sequence in the entry routine and never enters
the helper.

</details>

## One byte the shell cannot see

The opening chapter warned that the shell sees only the low eight
bits of a normal exit status. Keep the spacing of our original
program and change just the literal.

```c example=compiler status=42
int main(void) { return 298; }
```

Before compiling, predict the file size, the first byte that will
change in the executable and the status the shell will report. Which
of these observations could distinguish the programs?

<details>
<summary>Hint about the instruction</summary>

298 is 42 + 256. Both numbers fit the short load. The byte at
`0xcc` names the instruction, and its four-byte operand begins at
`0xcd`, least significant byte first.

</details>

<details>
<summary>Build the variant and compare the two files</summary>

Start with the [original job](load.md#try-it) in the same shell.
Use `qemu-i386` before the seed and the new executable if needed.

```sh
(
  set -eu
  printf '%s\n' 'int main(void) { return 298; }' > "$work/other.c"
  ./seed-forth forth/010-lib.fth tests/cc/job.fth "$work/other" "$work/other.c"
  wc -c < "$work/other"
  od -An -tx1 -j204 -N12 "$work/other"
  status=0
  "$work/other" || status=$?
  printf 'exit %s\n' "$status"
)
```

```text
226
b8 2a 01 00 00 99 99 8d 65 08 5d c3
exit 42
```

The operand changes from `2a 00 00 00` to `2a 01 00 00`. The low
byte remains `2a`, so the shell still sees 42. A compiler that always
returned the first file would pass a test that checked only these
two exits.

Did anything else change? If you have `cmp`, try
`cmp -l "$work/answer" "$work/other"`. Expect one line, `207 0 1`,
and status 1 because the files differ. The first column counts
bytes from **one**. Byte 207 has offset 206, or `0xce`. The other
columns give the old and new byte values in octal. The book's
executable check compares both files in full.

</details>

## Check the boundary

`tinycc/tool-compile.fth` appends the global data, finishes the ELF
sizes and writes the file. In our test job the last byte is at `0xe1`,
so the file occupies `0xe2` bytes, or 226 in decimal. No additional
zero-filled storage is needed. Both the file size and memory size in
the program header are 226.

That trace accounts for one program. The compiler targets the C in
the pinned bootstrap sources. It can also emit executables for invalid
input, including a call through an ordinary `int` variable. The
implementation lists examples in `cc/README.md`. Check a successful
compile by running the intended program and comparing an observable
result, and check a refusal by its diagnostic, exit status and absence
of a new output file.

We have been giving the compiler one small C file. Now give it
[the source of another compiler](tinycc.md). We will need a way to
compare much more than twelve bytes.

## Source for declarations, entry and startup

<details>
<summary>cc/115-cc-native.fth · Declarations</summary>

<details>
<summary>Declaration state and type keywords · lines 1–155</summary>

```forth file=cc/115-cc-native.fth
\ 115-cc-native.fth — the declaration parser: specifiers, declarators,
\ structs and unions, enums, typedefs and locals.
\ Objects are laid out by ty-size and ty-align (060).  Calls use an
\ all-stack ABI that is private: it binds only code compiled together into
\ one image.

: cc-npick ( x_n ... x_0 n -- x_n ... x_0 x_n )
  dup 0= if, drop dup exit, then,
  1- swap >r cc-npick r> swap ;
: cc-nmax 2dup < if, swap then, drop ;
: cc-ncopy ( src dst n -- )
  begin, dup while,
    1- >r over r@ + c@ over r@ + c! r>
  repeat, drop 2drop ;

variable cc-nctx
[lit] 232 constant cc-nctx-bytes
: nc-ty     cc-nctx @ ;
: nc-desc   cc-nctx @ [lit] 8 + ;
: nc-name   cc-nctx @ [lit] 16 + ;
: nc-nlen   cc-nctx @ [lit] 24 + ;
: nc-array  cc-nctx @ [lit] 32 + ;
: nc-inner  cc-nctx @ [lit] 40 + ;
: nc-func   cc-nctx @ [lit] 48 + ;
: nc-params cc-nctx @ [lit] 56 + ;
: nc-td     cc-nctx @ [lit] 120 + ;
: nc-static cc-nctx @ [lit] 128 + ;
: nc-top    cc-nctx @ [lit] 136 + ;
: nc-base   cc-nctx @ [lit] 144 + ;
: nc-sdesc  cc-nctx @ [lit] 152 + ;
: nc-id     cc-nctx @ [lit] 160 + ;
: nc-slot   cc-nctx @ [lit] 168 + ;
: nc-extern cc-nctx @ [lit] 176 + ;
: nc-bound-mask cc-nctx @ [lit] 184 + ;
: nc-base-array cc-nctx @ [lit] 192 + ;
: nc-base-inner cc-nctx @ [lit] 200 + ;
: nc-qualified cc-nctx @ [lit] 208 + ;
: nc-base-qualified cc-nctx @ [lit] 216 + ;
: nc-prefix-qualified cc-nctx @ [lit] 224 + ;
: cc-native-qual-note
  cc-nctx @ if, cc-qualifier-bit nc-qualified @ or nc-qualified ! then, ;
' cc-native-qual-note is cc-qual-note
\ cc-nzero ( a n -- )  Zero n bytes at a.  Its callers zero 64, 80 or 232
\ bytes at a time.
: cc-nzero
  begin, dup while,
    over [lit] 0 swap c!
    1- swap 1+ swap
  repeat,
  2drop ;
: cc-ncontext
  cc-nctx-bytes cc-alloc dup cc-nctx ! cc-nctx-bytes cc-nzero ;
: cc-nalign ( n alignment -- n' )
  dup [lit] 0 <= if, drop [lit] 1 then,
  dup >r 1- + r@ / r> * ;
: cc-nsize ( ty desc -- n )
  over ty-base ty-array = over [lit] 0 <> and if,
    over ty-ptr 0= if, nip cc-ad-size exit, then,
  then,
  over ty-base ty-struct = [lit] 2 cc-npick ty-ptr 0= and if,
    dup 0= if, [lit] 210 cc-die then, nip cc-sd-total-size
  else, drop ty-size then, ;
: cc-nalignment ( ty desc -- n )
  over ty-base ty-array = over [lit] 0 <> and if,
    over ty-ptr 0= if, nip cc-ad-align exit, then,
  then,
  over ty-base ty-struct = [lit] 2 cc-npick ty-ptr 0= and if,
    nip cc-sd-align
  else, drop ty-align then, ;

\ Tags live in their own namespace, so typedef struct T T is unambiguous.
variable cc-ntag-a
variable cc-ntag-u
: cc-nfind-tag ( a u -- id|-1 )
  cc-ntag-u ! cc-ntag-a !
  cc-sym-count @
  begin, dup while,
    1-
    dup cc-sym-kind-of sk-struct = if,
      dup cc-sym-name-len cell[] @ cc-ntag-u @ = if,
        dup cc-sym-name-addr cell[] @ cc-ntag-a @ cc-ntag-u @ bytes-eq if,
          exit,
        then,
      then,
    then,
  repeat, drop true ;

: cc-native-type-start
  cc-tok-is-basic-type-kw? cc-qualifier? or
  kw-struct cc-tok-kw? or kw-union cc-tok-kw? or kw-enum cc-tok-kw? or
  kw-float cc-tok-kw? or kw-double cc-tok-kw? or kw-bool cc-tok-kw? or
  tok-kind @ tk-ident = if,
    tok-str-addr @ tok-str-len @ cc-sym-find
    dup 0< if, drop else, cc-sym-kind-of sk-typedef = or then,
  then, ;
' cc-native-type-start is cc-type-start?


defer cc-naggregate-fwd

\ Read an enum type and optionally install its enumerators.
: cc-nenum
  cc-next-token-keep
  tok-kind @ tk-ident = if, cc-next-token-keep then,
  [char] { cc-tok-punct? if,
    [lit] 0
    begin,
      cc-next-token-keep
      [char] } cc-tok-punct? 0= while,
      tok-kind @ tk-ident <> if, [lit] 190 cc-die then,
      tok-str-addr @ tok-str-len @ rot
      cc-next-token-keep
      [char] = cc-tok-punct? if, drop cc-parse-const else, cc-putback-token then,
      dup >r sk-enum swap ty-int [lit] 0 ty-make swap cc-sym-add drop
      r> 1+
      cc-next-token-keep
      [char] , cc-tok-punct? 0= if,
        [char] } cc-tok-punct? 0= if, [lit] 192 cc-die then,
        cc-putback-token
      then,
    repeat,
    drop
  else, cc-putback-token then,
  ty-int [lit] 0 ty-make [lit] 0 ;                ( -- ty desc )


\ C90 lets qualifiers and target specifiers appear between type keywords:
\ `unsigned const char` and `long volatile int` name the same type as their
\ qualifier-first spellings. Read past them into the next type keyword.
\ Qualifiers keep their existing flag; they never change the base type.
: cc-nbase-next-specifier
  begin,
    cc-qualifier? while, cc-qual-note cc-next-token-keep
  repeat, ;

\ Type keywords are counted per spelling: int .. signed use their keyword
\ numbers 0-6 as slots; float, double and _Bool have named slots after them.
\ The counts are not checked against each other: `int int` is accepted.
[lit] 7 constant cc-nspec-float
[lit] 8 constant cc-nspec-double
[lit] 9 constant cc-nspec-bool
[lit] 10 constant cc-nspec-slots
create cc-nspec-counts cc-nspec-slots [lit] 8 * allot
: cc-nspec-count ( slot -- n ) cc-nspec-counts cell[] @ ;
: cc-nspec-keyword? ( -- flag )
  cc-tok-is-basic-type-kw? kw-float cc-tok-kw? or kw-double cc-tok-kw? or
  kw-bool cc-tok-kw? or ;
: cc-nspec-note
  cc-nspec-keyword? 0= if, exit, then,
  tok-kw-id @
  dup kw-float = if, drop cc-nspec-float then,
  dup kw-double = if, drop cc-nspec-double then,
  dup kw-bool = if, drop cc-nspec-bool then,
  cc-nspec-counts cell[] dup @ 1+ swap ! ;

```

</details>

<details>
<summary>Base types and declarators · lines 156–337</summary>

```forth file=cc/115-cc-native.fth
\ The base comes from the counted keywords. In native mode an invalid set
\ still selects one base: the first of void, _Bool, float, double, char,
\ short and long that occurs, otherwise int. Long double is double with a long.
\ Two longs name long long.
: cc-nspec-base ( -- base )
  kw-void cc-nspec-count if, ty-void exit, then,
  cc-nspec-bool cc-nspec-count if, ty-bool exit, then,
  cc-nspec-float cc-nspec-count if, ty-float exit, then,
  cc-nspec-double cc-nspec-count if,
    kw-long cc-nspec-count if, ty-ldouble else, ty-double then, exit,
  then,
  kw-char cc-nspec-count if, ty-char exit, then,
  kw-short cc-nspec-count if, ty-short exit, then,
  kw-long cc-nspec-count if,
    kw-long cc-nspec-count [lit] 1 > if,
      ty-llong
    else, ty-long then, exit,
  then,
  ty-int ;


\ The current token is a base type. Return encoded type and descriptor.
: cc-nbase-raw
  cc-nctx @ 0= if, cc-ncontext then,
  [lit] 0 nc-base-array ! [lit] 0 nc-base-inner !
  cc-nbase-next-specifier
  kw-struct cc-tok-kw? kw-union cc-tok-kw? or if,
    cc-naggregate-fwd exit,
  then,
  kw-enum cc-tok-kw? if, cc-nenum exit, then,
  tok-kind @ tk-ident = if,
    tok-str-addr @ tok-str-len @ cc-sym-find
    dup 0< if, [lit] 194 cc-die then,
    dup cc-sym-kind-of sk-typedef <> if, [lit] 195 cc-die then,
    dup cc-sym-val-of swap cc-sym-struct-desc-of exit,
  then,
  \ Count every keyword first, so the spelling order cannot matter.
  cc-nspec-counts cc-nspec-slots [lit] 8 * cc-nzero
  begin,
    cc-nspec-note
    cc-next-token-keep cc-nbase-next-specifier
    cc-nspec-keyword?
  while, repeat,
  cc-putback-token
  cc-nspec-base kw-unsigned cc-nspec-count
  if,
    dup ty-char = if, drop ty-uchar else,
    dup ty-short = if, drop ty-ushort else,
    dup ty-long = if, drop ty-ulong else,
    dup ty-llong = if, drop ty-ullong else,
    drop ty-uint then, then, then, then,
  then,
  [lit] 0 ty-make [lit] 0 ;
 : cc-nbase
  cc-nctx @ 0= if, cc-ncontext then,
  nc-prefix-qualified @ nc-qualified ! [lit] 0 nc-prefix-qualified !
  cc-nbase-raw nc-qualified @ nc-base-qualified ! ;

\ The optional ABI layer records function-pointer signatures at this seam.
: cc-nfnptr ( extra-stars -- )
  drop cc-skip-fnptr-params ty-func [lit] 1 ty-make nc-ty ! ;

\ A named declarator is the bootstrap default. Prototype parameters may
\ opt into an abstract function-pointer declarator with no identifier.
: cc-nfnptr-name
  cc-expect-ident
  tok-str-addr @ nc-name ! tok-str-len @ nc-nlen ! ;


\ Parse array suffixes with the current '[' already read. The count and
\ element type are independent, including arrays of function pointers.
: cc-narray-suffix
  [char] [ cc-tok-punct? if,
    cc-next-token-keep
    [char] ] cc-tok-punct? if, true nc-array ! else,
      [lit] 1 nc-bound-mask !
      cc-putback-token cc-parse-const nc-array ! [char] ] cc-expect-punct-c
    then,
    cc-next-token-keep
    [char] [ cc-tok-punct? if,
      [lit] 2 nc-bound-mask +!
      cc-parse-const nc-inner ! [char] ] cc-expect-punct-c
      cc-next-token-keep
    then,
  then, ;

: cc-nfunction-suffix
  \ An array may contain pointers to functions, never functions themselves.
  nc-array @ if, [lit] 238 cc-die then,
  true nc-func !
  nc-params cc-lex-mark
  cc-skip-fnptr-params
  cc-next-token-keep ;

\ A grouped declarator distinguishes (*f()) (function returning a pointer)
\ from (*f)() and (*f[N])() (a pointer or array of pointers to functions).
\ Stars inside the group belong to the object only when no outer function
\ suffix follows. General pointers to arrays still lack a representation.
: cc-npointer-array drop [lit] 238 cc-die ;
\ Parentheses around a starless direct declarator only group: (*(s[2]))()
\ declares what (*s[2])() does.  The name and its array suffixes are read
\ here; the outer group sees the token after the inner ')' as if it had
\ followed the name.  Pointer groups nested inside a group stay outside.
: cc-ngroup-name
  cc-next-token-keep
  lparen cc-tok-punct? 0= if, cc-putback-token cc-nfnptr-name exit, then,
  cc-next-token-keep
  [char] * cc-tok-punct? if, [lit] 238 cc-die then,
  tok-kind @ tk-ident <> if, [lit] 203 cc-die then,
  tok-str-addr @ tok-str-len @ cc-sym-find
  dup 0< 0= if,
    cc-sym-kind-of sk-typedef = if, [lit] 203 cc-die then,
  else, drop then,
  tok-str-addr @ nc-name ! tok-str-len @ nc-nlen !
  cc-next-token-keep
  cc-narray-suffix
  [char] ) cc-tok-punct? 0= if, [lit] 143 cc-die then,
  cc-next-token-keep
  [char] [ cc-tok-punct? nc-array @ and if, [lit] 238 cc-die then,
  cc-putback-token ;
: cc-ngrouped-declarator
  cc-count-stars >r
  cc-ngroup-name
  cc-next-token-keep
  lparen cc-tok-punct? if,
    nc-nlen @ 0= if, [lit] 203 cc-die then,
    r> nc-ty +!
    cc-nfunction-suffix
    [char] ) cc-tok-punct? 0= if, [lit] 143 cc-die then,
    cc-next-token-keep
    lparen cc-tok-punct? [char] [ cc-tok-punct? or if, [lit] 238 cc-die then,
    exit,
  then,
  cc-narray-suffix
  \ A later grouped pointer/function constructor cannot replace ranked
  \ element metadata. Keep that complex declarator outside this profile.
  nc-array @ nc-ty @ ty-base ty-array = and
  nc-ty @ ty-ptr 0= and if, [lit] 238 cc-die then,
  [char] ) cc-tok-punct? 0= if, [lit] 143 cc-die then,
  cc-next-token-keep
  lparen cc-tok-punct? if,
    r@ 0= if,
      r> drop
      nc-array @ if, [lit] 238 cc-die then,
      cc-nfunction-suffix
    else,
      r> 1- cc-nfnptr
      cc-next-token-keep
      lparen cc-tok-punct? [char] [ cc-tok-punct? or if, [lit] 238 cc-die then,
    then,
  else,
    r@ [char] [ cc-tok-punct? and if,
      r> cc-npointer-array exit,
    then,
    nc-array @ [char] [ cc-tok-punct? and if, [lit] 238 cc-die then,
    r> nc-ty +!
  then, ;

\ Declarator after nc-base/nc-sdesc. Function parameter tokens are saved
\ so a definition can return and install parameter names after classification.
: cc-ndeclarator
  nc-base-qualified @ nc-qualified !
  cc-skip-qualifiers
  nc-qualified @ nc-base-qualified !
  nc-base @ cc-count-stars + nc-ty !
  nc-sdesc @ nc-desc !
  [lit] 0 nc-name ! [lit] 0 nc-nlen !
  [lit] 0 nc-array ! [lit] 0 nc-inner ! [lit] 0 nc-func !
  [lit] 0 nc-bound-mask !
  cc-next-token-keep
  lparen cc-tok-punct? if,
    cc-ngrouped-declarator
  else,
    tok-kind @ tk-ident = if,
      tok-str-addr @ nc-name ! tok-str-len @ nc-nlen !
      cc-next-token-keep
    then,
  then,
  cc-narray-suffix
  lparen cc-tok-punct? if, cc-nfunction-suffix then,
  ;

```

</details>

<details>
<summary>Fields, object storage and declaration dispatch · lines 338–541</summary>

```forth file=cc/115-cc-native.fth
\ Field qualification (070) is keyed by record address, and a growing
\ field table (060) moves its records: re-key the entries that moved.
variable cc-nmove-old
variable cc-nmove-new
variable cc-nmove-bytes
: cc-nqualified-move ( old new bytes -- )
  cc-nmove-bytes ! cc-nmove-new ! cc-nmove-old !
  cc-qualified-fields @ begin, dup while,
    dup [lit] 8 + @ cc-nmove-old @ -             ( entry offset )
    dup 0< 0= over cc-nmove-bytes @ < and if,
      cc-nmove-new @ + over [lit] 8 + !
    else, drop then,
    @
  repeat, drop ;
' cc-nqualified-move is cc-sd-table-moved

\ Add a field, including flattened anonymous aggregate members.
: cc-nadd-field ( desc -- )
  dup cc-sd-field-count over swap cc-sd-field-rec >r
  nc-qualified @ r@ cc-field-set-qualified
  nc-name @ r@ cc-sf-set-name-addr
  nc-nlen @ r@ cc-sf-set-name-len
  nc-ty @ r@ cc-sf-set-type
  nc-desc @ r@ cc-sf-set-desc
  nc-array @ r@ cc-sf-set-array-len
  nc-inner @ r@ cc-sf-set-array-inner
  nc-ty @ nc-desc @ cc-nalignment
  over cc-sd-align over < if, dup [lit] 2 cc-npick cc-sd-set-align then,
  over cc-sd-total-size swap cc-nalign
  over cc-sd-union? if, drop [lit] 0 then,
  dup r> cc-sf-set-offset
  nc-ty @ nc-desc @ cc-nsize
  nc-array @ [lit] 0 > if, nc-array @ * then,
  nc-inner @ [lit] 0 > if, nc-inner @ * then,
  + over cc-sd-total-size cc-nmax over cc-sd-set-total-size
  dup cc-sd-field-count 1+ swap cc-sd-set-field-count ;

\ Anonymous aggregate promotion copies records and adds the enclosing offset.
: cc-npromote-fields ( child parent -- )
  dup cc-sd-field-count 1- over swap cc-sd-field-rec cc-sf-offset >r
  dup cc-sd-field-count 1- over cc-sd-set-field-count
  over cc-sd-field-count [lit] 0
  begin, 2dup > while,
    dup [lit] 4 cc-npick swap cc-sd-field-rec
    [lit] 3 cc-npick dup cc-sd-field-count swap over cc-sd-field-rec
    swap drop
    2dup swap cc-field-qualified nc-qualified @ or swap cc-field-set-qualified
    cc-sd-record-bytes cc-ncopy
    [lit] 2 cc-npick dup cc-sd-field-count cc-sd-field-rec
    dup cc-sf-offset r@ + swap cc-sf-set-offset
    [lit] 2 cc-npick dup cc-sd-field-count 1+ swap cc-sd-set-field-count
    1+
  repeat, 2drop 2drop r> drop ;

\ A member with no name is an anonymous struct or union, whose fields are
\ promoted; any other type with no name ("int ;") is error 152.
: cc-nmember ( desc -- )
  nc-func @ if, [lit] 238 cc-die then,
  nc-nlen @ 0= nc-ty @ ty-struct [lit] 0 ty-make <> and if, [lit] 152 cc-die then,
  dup cc-nadd-field
  nc-nlen @ 0= if, nc-desc @ swap cc-npromote-fields else, drop then, ;

: cc-naggregate
  kw-union cc-tok-kw? >r
  cc-next-token-keep
  tok-kind @ tk-ident = if,
    tok-str-addr @ tok-str-len @ 2dup cc-nfind-tag
    dup 0< if,
      drop cc-sd-alloc dup >r
      sk-struct swap [lit] 0 swap cc-sym-add drop r>
    else, nip nip cc-sym-val-of then,
    cc-next-token-keep
  else, cc-sd-alloc then,
  r> over cc-sd-set-union
  [char] { cc-tok-punct? if,
    [lit] 1 over cc-sd-set-align
    cc-nctx @ >r cc-ncontext
    begin,
      cc-next-token-keep
      [char] } cc-tok-punct? 0= while,
      cc-nbase nc-sdesc ! nc-base !
      begin,
        cc-ndeclarator
        dup cc-nmember
        [char] , cc-tok-punct?
      while, repeat,
      [char] ; cc-tok-punct? 0= if, [lit] 58 cc-die then,
    repeat,
    dup cc-sd-total-size over cc-sd-align cc-nalign over cc-sd-set-total-size
    r> cc-nctx !
  else, cc-putback-token then,
  ty-struct [lit] 0 ty-make swap ;
' cc-naggregate is cc-naggregate-fwd

\ Type queries preserve the enclosing declaration's array base shape.
: cc-native-type-name
  cc-nctx @ 0= if, cc-ncontext then,
  nc-base-qualified @ >r nc-qualified @ >r
  nc-base-array @ >r nc-base-inner @ >r
  cc-nbase cc-cast-desc ! cc-skip-qualifiers cc-count-stars +
  nc-qualified @ cc-type-name-qualified !
  r> nc-base-inner ! r> nc-base-array !
  r> nc-qualified ! r> nc-base-qualified ! ;
' cc-native-type-name is cc-parse-type-name

defer cc-native-function-fwd

: cc-nobject-size
  nc-ty @ nc-desc @ cc-nsize
  nc-array @ [lit] 0 > if, nc-array @ * then,
  nc-inner @ [lit] 0 > if, nc-inner @ * then, ;

: cc-ninstall-symbol ( kind slot -- id )
  >r >r nc-name @ nc-nlen @ r> nc-ty @ r> cc-sym-add
  nc-desc @ over cc-sym-set-struct-desc
  nc-array @ over cc-sym-set-array-len
  nc-inner @ over cc-sym-set-array-inner
  nc-qualified @ over cc-sym-qualified cell[] ! ;

\ Initializers are 118-cc-native-init.fth's; it fills these four in.
defer cc-native-init-prepare-fwd
defer cc-native-init-fwd
defer cc-native-init-entry-fwd
defer cc-native-init-finish-fwd

: cc-native-local-layout ( -- slots slot )
  cc-nobject-size [lit] 7 + [lit] 8 / dup cc-fn-local-count @ + 1- ;

: cc-nobject
  [char] = cc-tok-punct? if, cc-native-init-prepare-fwd then,
  nc-name @ nc-nlen @ cc-sym-find nc-id !
  nc-top @ nc-static @ or if,
    nc-top @ 0= if, true nc-id ! then,
    nc-id @ 0< 0= if,
      nc-id @ cc-sym-kind-of sk-global = if,
        nc-id @ cc-sym-val-of nc-slot !
      else, true nc-id ! then,
    then,
    nc-id @ 0< if,
      [char] = cc-tok-punct? if,
        cc-globals-pos @ nc-ty @ nc-desc @ cc-nalignment cc-nalign cc-globals-pos !
        cc-nobject-size cc-globals-alloc
      else,
        cc-bss-pos @ nc-ty @ nc-desc @ cc-nalignment cc-nalign cc-bss-pos !
        cc-nobject-size cc-bss-alloc
      then,
      dup nc-slot ! sk-global swap cc-ninstall-symbol nc-id !
      cc-nobject-size nc-id @ cc-sym-set-object-size
    else,
      cc-nobject-size nc-id @ cc-sym-object-size-of > if,
        cc-bss-pos @ nc-ty @ nc-desc @ cc-nalignment cc-nalign cc-bss-pos !
        cc-nobject-size cc-bss-alloc
        [lit] 0
        begin, dup cc-gfixup-count @ < while,
          dup cc-gfixup-slot cell[] @ nc-slot @ = if,
            over over cc-gfixup-slot cell[] !
          then, 1+
        repeat, drop
        dup nc-id @ cc-sym-val cell[] ! nc-slot !
        cc-nobject-size nc-id @ cc-sym-set-object-size
      then,
      nc-ty @ nc-id @ cc-sym-type cell[] !
      nc-desc @ nc-id @ cc-sym-set-struct-desc
      nc-array @ nc-id @ cc-sym-set-array-len
      nc-inner @ nc-id @ cc-sym-set-array-inner
    then,
  else,
    cc-native-local-layout dup nc-slot !
    sk-local swap cc-ninstall-symbol nc-id !
    cc-fn-add-slots
  then,
  [char] = cc-tok-punct? if, cc-native-init-fwd then, ;


: cc-native-declaration ( top? -- )
  cc-nctx @ >r cc-ncontext nc-top !
  cc-prefix-qualified @ nc-prefix-qualified ! [lit] 0 cc-prefix-qualified !
  cc-decl-static @ nc-static ! cc-decl-extern @ nc-extern !
  kw-typedef cc-tok-kw? if, true nc-td ! cc-next-token-keep then,
  cc-nbase nc-sdesc ! nc-base !
  cc-next-token-keep
  [char] ; cc-tok-punct? if, r> cc-nctx ! exit, then,
  cc-putback-token
  begin,
    cc-ndeclarator
    nc-nlen @ 0= if, [lit] 203 cc-die then,
    nc-td @ if,
      nc-name @ nc-nlen @ sk-typedef [lit] 0 nc-ty @ cc-sym-add
      nc-qualified @ over cc-sym-qualified cell[] !
      nc-desc @ over cc-sym-set-struct-desc
      nc-array @ over cc-sym-set-array-len
      nc-inner @ swap cc-sym-set-array-inner
    else,
      nc-func @ if,
        cc-native-function-fwd
        [char] } cc-tok-punct? if, r> cc-nctx ! exit, then,
      else, cc-nobject then,
    then,
    [char] , cc-tok-punct?
  while, repeat,
  [char] ; cc-tok-punct? 0= if, [lit] 205 cc-die then,
  r> cc-nctx ! ;
: cc-native-local-declaration [lit] 0 cc-native-declaration ;
' cc-native-local-declaration is cc-native-decl-fwd
```

</details>

</details>

<details>
<summary>cc/117-cc-native-program.fth · Parameters, functions and program entry</summary>

```forth file=cc/117-cc-native-program.fth
\ 117-cc-native-program.fth — functions, the entry stub and the program.
\ All linked code is generated together. No system libc or host object is used.
variable cc-native-param-count
variable cc-native-frame-patch

: cc-native-params
  [lit] 0 cc-native-param-count !
  begin,
    cc-next-token-keep
    [char] ) cc-tok-punct? if, exit, then,
    pt-ellipsis cc-tok-punct? if, [char] ) cc-expect-punct-c exit, then,
    kw-void cc-tok-kw? if,
      cc-peek-mark cc-lex-mark cc-next-token-keep
      [char] ) cc-tok-punct? if, exit, then,
      cc-peek-mark cc-lex-reset
    then,
    cc-nbase nc-sdesc ! nc-base !
    cc-ndeclarator
    nc-array @ if, [lit] 1 nc-ty +! [lit] 0 nc-array ! then,
    nc-ty @ dup ty-base ty-struct = swap ty-ptr 0= and if, [lit] 212 cc-die then,
    nc-nlen @ if,
      sk-local [lit] 0 cc-native-param-count @ [lit] 3 + -
      cc-ninstall-symbol drop
    then,
    [lit] 1 cc-native-param-count +!
    [char] , cc-tok-punct? 0= if,
      [char] ) cc-tok-punct? 0= if, [lit] 184 cc-die then,
      exit,
    then,
  again, ;

: cc-native-function
  nc-ty @ dup ty-base ty-struct = swap ty-ptr 0= and if, [lit] 212 cc-die then,
  nc-name @ nc-nlen @ cc-sym-find
  dup 0< 0= if,
    dup cc-sym-kind-of sk-func <> if, drop true then,
  then,
  dup 0< if,
    drop nc-name @ nc-nlen @ sk-func nc-ty @ [lit] 0 cc-sym-add
    nc-desc @ over cc-sym-set-struct-desc
  then,
  nc-id !
  nc-ty @ nc-id @ cc-sym-type cell[] !
  nc-desc @ nc-id @ cc-sym-set-struct-desc
  [char] { cc-tok-punct? 0= if, exit, then,
  nc-id @ cc-sym-val-of if, [lit] 211 cc-die then,
  cc-here-vaddr nc-id @ cc-sym-val cell[] !
  nc-id @ cc-sym-call-fixups @ cc-here-vaddr cc-walk-and-patch-to-vaddr
  [lit] 0 nc-id @ cc-sym-call-fixups !
  nc-id @ cc-sym-addr-fixups @ cc-here-vaddr cc-walk-and-patch-address
  [lit] 0 nc-id @ cc-sym-addr-fixups !
  nc-name @ nc-nlen @ cc-is-main? if, cc-here-vaddr cc-main-vaddr ! then,
  nc-ty @ cc-native-return-type !
  nc-params cc-lex-reset
  cc-nctx @ >r cc-ncontext
  cc-scope-push
  [lit] 0 cc-fn-local-count !
  [lit] 0 cc-label-count !
  [lit] 0 cc-break-stack-head ! [lit] 0 cc-continue-stack-head !
  [lit] 0 cc-switch-depth ! [lit] 0 cc-loop-switch-depth !
  cc-native-params
  [char] { cc-expect-punct-c
  [lit] 0 cc-emit-prologue
  cc-out-pos @ [lit] 4 - cc-native-frame-patch !
  begin,
    cc-next-token-keep [char] } cc-tok-punct? 0= while,
    cc-putback-token cc-parse-stmt
  repeat,
  cc-emit-zero-edx:eax cc-emit-epilogue
  cc-native-finish-gotos
  cc-fn-local-count @ [lit] 8 * [lit] 16 cc-nalign
  cc-native-frame-patch @ cc-out-patch-4le
  cc-scope-pop r> cc-nctx ! ;
' cc-native-function is cc-native-function-fwd

\ cc-native-entry ( -- )  Emit the entry stub of the program.
\
\ The stub runs first, at cc-entry-vaddr.  Linux needs none of its first
\ two steps; builder-hex0, the kernel these programs are also for, does:
\
\ 1. The break.  builder-hex0 starts a program's break 0x20000 bytes past
\    its file image, whatever the bss needs, and zeroes memory whenever
\    the break grows.  A larger bss would be wiped by the C library's first
\    allocation, so the stub moves the break to the end of the bss first.
\    Only upwards: builder-hex0 answers a request below the break by
\    zeroing all memory above it, files included.
\ 2. The stack.  builder-hex0 leaves the previous program's bytes below
\    esp, and a program that reads an uninitialized local (tcc's getcwd
\    buffer, which ends up in its debug output) would depend on them.  The
\    stub zeroes cc-entry-stack-zero bytes below esp, after the two system
\    calls, which write there themselves.  The first tcc needs far less:
\    the whole junction replay passes with a 48 KiB stack limit.
\ 3. The initializers of globals run (118), then main (argc, argv), each
\    argument in an 8-byte slot, argc nearest the return address.  The
\    kernel left argc at [esp] and argv's first element at [esp+4].
\ 4. exit with main's result.

[lit] 1048576 constant cc-entry-stack-zero       \ 1 MiB

: cc-native-entry
  x{ 31 db }                                      \ xor ebx, ebx
  x{ b8 } [lit] 45 cc-emit-4le                    \ mov eax, 45  (brk)
  x{ cd 80 }                                      \ int 0x80  (eax := the break)
  cc-out-pos @ 1+ cc-bss-end-patch !
  x{ bb } [lit] 0 cc-emit-4le                     \ mov ebx, imm32  (the end of the bss)
  x{ 39 d8 }                                      \ cmp eax, ebx
  x{ 73 07 }                                      \ jae +7
  x{ b8 } [lit] 45 cc-emit-4le                    \ mov eax, 45  (brk)
  x{ cd 80 }                                      \ int 0x80
  x{ 89 e7 }                                      \ mov edi, esp
  x{ 81 ef } cc-entry-stack-zero cc-emit-4le      \ sub edi, imm32
  x{ b9 } cc-entry-stack-zero cc-emit-4le         \ mov ecx, imm32
  x{ 31 c0 }                                      \ xor eax, eax
  x{ f3 aa }                                      \ rep stosb
  cc-native-init-entry-fwd
  x{ 8b 04 24 }                                   \ mov eax, dword [esp]  (argc)
  x{ 8d 4c 24 04 }                                \ lea ecx, [esp+4]  (argv)
  x{ 6a 00 }                                      \ push 0
  x{ 51 }                                         \ push ecx
  x{ 6a 00 }                                      \ push 0
  x{ 50 }                                         \ push eax
  cc-emit-call-rel32-placeholder cc-call-main-patch !
  x{ 89 c3 }                                      \ mov ebx, eax
  x{ b8 } [lit] 1 cc-emit-4le                     \ mov eax, 1  (exit)
  x{ cd 80 } ;                                    \ int 0x80

defer cc-native-runtime-fwd

: cc-native-program
  cc-native-entry
  cc-native-runtime-fwd
  begin,
    cc-skip-storage-quals cc-next-token-keep
    tok-kind @ tk-eof = 0= while,
    true cc-native-declaration
  repeat,
  cc-native-init-finish-fwd
  cc-check-fns-defined cc-patch-call-main ;
```

</details>

<details>
<summary>cc/118-cc-native-init.fth · Initializers</summary>

<details>
<summary>Initializer state, strings and scalar values · lines 1–162</summary>

```forth file=cc/118-cc-native-init.fth
\ 118-cc-native-init.fth — initializers.
\ Scalar stores, brace lists, nested arrays/aggregates and character strings
\ are lowered by the Forth compiler. Static expressions use the expression
\ parser's constant-category guard; they run once before main. This avoids
\ a second relocation engine: ordinary global/function fixups serve both
\ executable expressions and initializers. No host compiler is involved.
\ Designators and more than two array dimensions are outside this profile.

variable cc-ni-frame
variable cc-ni-static
variable cc-ni-head
variable cc-ni-tail
variable cc-ni-entry-patch

: ni-type   cc-ni-frame @ ;
: ni-desc   cc-ni-frame @ [lit] 8 + ;
: ni-array  cc-ni-frame @ [lit] 16 + ;
: ni-inner  cc-ni-frame @ [lit] 24 + ;
: ni-offset cc-ni-frame @ [lit] 32 + ;
: ni-index  cc-ni-frame @ [lit] 40 + ;
: ni-brace  cc-ni-frame @ [lit] 48 + ;
: ni-nested cc-ni-frame @ [lit] 56 + ;

\ cc-ni-aggregate? ( -- f )  The object being initialized is a struct or
\ union itself, not a pointer to one.
: cc-ni-aggregate?
  ni-type @ ty-base ty-struct = ni-type @ ty-ptr 0= and ;
: cc-ni-address ( offset -- )
  cc-ni-static @ if,
    nc-slot @ cc-emit-global-ref
  else, nc-slot @ cc-emit-lea-edx:eax-local then,
  dup if, cc-emit-add-edx:eax-imm32 else, drop then, ;
: cc-ni-copy-bytes ( n -- )
  cc-emit-rep-count [lit] 243 cc-emit-byte [lit] 164 cc-emit-byte ;
: cc-ni-zero-object
  [lit] 0 cc-ni-address
  cc-nobject-size cc-emit-rep-count
  cc-emit-zero-edx:eax
  [lit] 243 cc-emit-byte [lit] 170 cc-emit-byte ;

\ The literal lexer retains escapes. Count exactly their decoded bytes.
: cc-ni-string-size ( a u -- n )
  [lit] 0 >r
  begin, dup [lit] 0 > while,
    over c@ backslash = over [lit] 1 > and if,
      over 1+ cc-decode-escape nip 1+
    else, [lit] 1 then,
    >r swap r@ + swap r> -
    r> 1+ >r
  repeat, 2drop r> ;

\ Before allocating an inferred array, count its outer brace elements.
\ Nested aggregates in inferred arrays require their own braces. Known-size
\ arrays additionally accept the ordinary brace-elided nested form.
variable cc-ni-scan-mark
variable cc-ni-scan-count
variable cc-ni-scan-depth
variable cc-ni-scan-have
variable cc-ni-scan-brace
: cc-ni-infer
  nc-array @ [lit] 0 < 0= if, exit, then,
  cc-lex-state-size cc-alloc dup cc-ni-scan-mark ! cc-lex-mark
  cc-next-token-keep
  [lit] 0 cc-ni-scan-brace !
  nc-inner @ 0= nc-ty @ ty-ptr 0= and
  nc-ty @ ty-size [lit] 1 = and [char] { cc-tok-punct? and if,
    cc-lex-state-size cc-alloc dup >r cc-lex-mark
    cc-next-token-keep
    tok-kind @ tk-str = if,
      true cc-ni-scan-brace ! r> drop
    else, r> cc-lex-reset then,
  then,
  tok-kind @ tk-str = if,
    nc-ty @ ty-ptr if, [lit] 220 cc-die then,
    nc-ty @ ty-size [lit] 1 <> if, [lit] 220 cc-die then,
    [lit] 0
    begin, tok-kind @ tk-str = while,
      tok-str-addr @ tok-str-len @ cc-ni-string-size +
      cc-next-token-keep
    repeat, 1+ nc-array !
    cc-ni-scan-brace @ if,
      [char] , cc-tok-punct? if, cc-next-token-keep then,
      [char] } cc-tok-punct? 0= if, [lit] 223 cc-die then,
    then,
  else,
    [char] { cc-tok-punct? 0= if, [lit] 220 cc-die then,
    [lit] 0 cc-ni-scan-count ! [lit] 0 cc-ni-scan-depth !
    [lit] 0 cc-ni-scan-have !
    begin,
      cc-next-token-keep
      tok-kind @ tk-eof = if, [lit] 221 cc-die then,
      [char] } cc-tok-punct? cc-ni-scan-depth @ 0= and if,
        cc-ni-scan-have @ if, [lit] 1 cc-ni-scan-count +! then,
        cc-ni-scan-count @ dup 0= if, [lit] 220 cc-die then, nc-array !
        cc-ni-scan-mark @ cc-lex-reset exit,
      then,
      [char] , cc-tok-punct? cc-ni-scan-depth @ 0= and if,
        cc-ni-scan-have @ 0= if, [lit] 221 cc-die then,
        [lit] 1 cc-ni-scan-count +! [lit] 0 cc-ni-scan-have !
      else,
        cc-ni-scan-have @ 0= if,
          nc-ty @ ty-base dup ty-struct = swap ty-array = or
          nc-ty @ ty-ptr 0= and if,
            [char] { cc-tok-punct? 0= if, [lit] 222 cc-die then,
          then,
          nc-inner @ if,
            [char] { cc-tok-punct? 0= if,
              tok-kind @ tk-str = nc-ty @ ty-ptr 0= and
              nc-ty @ ty-size [lit] 1 = and 0= if, [lit] 222 cc-die then,
            then,
          then,
        then,
        true cc-ni-scan-have !
        [char] { cc-tok-punct? lparen cc-tok-punct? or
        [char] [ cc-tok-punct? or if, [lit] 1 cc-ni-scan-depth +! then,
        [char] } cc-tok-punct? [char] ) cc-tok-punct? or
        [char] ] cc-tok-punct? or if, true cc-ni-scan-depth +! then,
        cc-ni-scan-depth @ [lit] 0 < if, [lit] 221 cc-die then,
      then,
    again,
  then,
  cc-ni-scan-mark @ cc-lex-reset ;
' cc-ni-infer is cc-native-init-prepare-fwd

defer cc-ni-value-fwd

\ Emit one complete (possibly concatenated) character string and copy its
\ decoded bytes. C permits a fixed char[N] string of exactly N non-NUL bytes.
: cc-ni-string
  cc-emit-jmp-rel32-placeholder >r
  cc-here-vaddr cc-out-pos @
  begin, tok-kind @ tk-str = while,
    tok-str-addr @ tok-str-len @ cc-emit-string-bytes
    true cc-out-pos +!
    cc-next-token-keep
  repeat,
  cc-out-pos @ swap -
  dup ni-array @ > if, [lit] 223 cc-die then,
  [lit] 0 cc-emit-byte
  1+ dup ni-array @ > if, drop ni-array @ then,
  r> cc-patch-rel32-to-here
  swap cc-emit-mov-edx:eax-imm64 cc-emit-mov-esi-eax
  ni-offset @ cc-ni-address cc-ni-copy-bytes ;

: cc-ni-scalar
  cc-ni-aggregate? cc-ni-static @ and if, [lit] 219 cc-die then,
  ni-offset @ cc-ni-address cc-emit-push-edx:eax
  cc-putback-token cc-parse-assign
  cc-ni-aggregate? if,
    cc-last-expr-type @ ty-base ty-struct <>
    cc-last-expr-type @ ty-ptr [lit] 0 <> or
    cc-last-struct-desc @ ni-desc @ <> or if, [lit] 224 cc-die then,
    cc-emit-mov-esi-eax
    cc-emit-pop-edx:eax
    ni-type @ ni-desc @ cc-nsize cc-ni-copy-bytes
  else,
    cc-emit-materialize
    cc-emit-pop-ebx:ecx ni-type @ cc-emit-store-typed-via-ecx
  then,
  cc-next-token-keep ;


```

</details>

<details>
<summary>Nested initializers and startup calls · lines 163–300</summary>

```forth file=cc/118-cc-native-init.fth
: cc-ni-child-count
  ni-array @ if, ni-array @ exit, then,
  ni-desc @ cc-sd-union? if, [lit] 1 else, ni-desc @ cc-sd-field-count then, ;

: cc-ni-child
  ni-array @ if,
    ni-type @ ni-desc @ ni-inner @ [lit] 0
    ni-type @ ni-desc @ cc-nsize
    ni-inner @ if, ni-inner @ * then,
    ni-index @ * ni-offset @ + true cc-ni-value-fwd
  else,
    ni-desc @ ni-index @ cc-sd-field-rec
    dup cc-sf-type over cc-sf-desc
    [lit] 2 cc-npick cc-sf-array-len
    [lit] 0                                       \ a member's elements are not arrays
    [lit] 4 cc-npick cc-sf-offset ni-offset @ +
    true cc-ni-value-fwd drop
  then, ;

: cc-ni-list
  [char] { cc-tok-punct? ni-brace !
  ni-brace @ if, cc-next-token-keep then,
  [lit] 0 ni-index !
  begin,
    [char] } cc-tok-punct? 0=
    ni-index @ cc-ni-child-count < and
  while,
    cc-ni-child [lit] 1 ni-index +!
    [char] , cc-tok-punct? if,
      ni-brace @ ni-index @ cc-ni-child-count < or if,
        cc-next-token-keep
      else, exit, then,
    else,
      ni-brace @ if,
        [char] } cc-tok-punct? 0= if, [lit] 225 cc-die then,
      else, exit, then,
    then,
  repeat,
  ni-brace @ if,
    [char] } cc-tok-punct? 0= if, [lit] 226 cc-die then,
    cc-next-token-keep
  then, ;

\ Character-array strings may optionally have a single pair of braces.
: cc-ni-char-array
  tok-kind @ tk-str = if, cc-ni-string exit, then,
  [char] { cc-tok-punct? if,
    cc-lex-state-size cc-alloc dup >r cc-lex-mark
    cc-next-token-keep
    tok-kind @ tk-str = if,
      r> drop cc-ni-string
      [char] , cc-tok-punct? if, cc-next-token-keep then,
      [char] } cc-tok-punct? 0= if, [lit] 223 cc-die then,
      cc-next-token-keep exit,
    then,
    r> cc-lex-reset
  then,
  [char] { cc-tok-punct? ni-nested @ or 0= if, [lit] 225 cc-die then,
  cc-ni-list ;

: cc-ni-value ( ty desc array inner offset nested? -- )
  cc-ni-frame @ >r
  [lit] 64 cc-alloc dup cc-ni-frame ! [lit] 64 cc-nzero
  ni-nested ! ni-offset ! ni-inner ! ni-array ! ni-desc ! ni-type !
  \ Re-enter the existing array traversal for a recursively typed element.
  ni-array @ 0= ni-type @ ty-base ty-array = and
  ni-type @ ty-ptr 0= and if,
    ni-desc @ dup cc-ad-type ni-type !
    dup cc-ad-count ni-array ! dup cc-ad-inner ni-inner !
    cc-ad-desc ni-desc !
  then,
  ni-array @ [lit] 0 > if,
    ni-inner @ 0= ni-type @ ty-ptr 0= and
    ni-type @ ty-size [lit] 1 = and if,
      cc-ni-char-array
    else,
      [char] { cc-tok-punct? ni-nested @ or 0= if, [lit] 225 cc-die then,
      cc-ni-list
    then,
  else,
    cc-ni-aggregate? if,
      [char] { cc-tok-punct? ni-nested @ or if,
        cc-ni-list
      else, cc-ni-scalar then,
    else,
      [char] { cc-tok-punct? if,
        cc-next-token-keep
        ni-type @ ni-desc @ [lit] 0 [lit] 0 ni-offset @ true cc-ni-value-fwd
        [char] , cc-tok-punct? if, cc-next-token-keep then,
        [char] } cc-tok-punct? 0= if, [lit] 227 cc-die then,
        cc-next-token-keep
      else, cc-ni-scalar then,
    then,
  then,
  r> cc-ni-frame ! ;
' cc-ni-value is cc-ni-value-fwd

: cc-ni-queue ( vaddr -- )
  [lit] 16 cc-alloc dup >r !
  [lit] 0 r@ [lit] 8 + !
  cc-ni-tail @ if, r@ cc-ni-tail @ [lit] 8 + ! else, r@ cc-ni-head ! then,
  r> cc-ni-tail ! ;

: cc-native-initializer
  nc-top @ nc-static @ or cc-ni-static !
  cc-ni-static @ if,
    cc-emit-jmp-rel32-placeholder >r
    cc-here-vaddr cc-ni-queue
    true cc-native-static-init !
  else,
    nc-array @ nc-ty @ ty-base ty-struct = nc-ty @ ty-ptr 0= and or if,
      cc-ni-zero-object
    then,
  then,
  cc-next-token-keep
  nc-ty @ nc-desc @ nc-array @ nc-inner @ [lit] 0 [lit] 0 cc-ni-value
  cc-ni-static @ if,
    [lit] 0 cc-native-static-init !
    [lit] 195 cc-emit-byte
    r> cc-patch-rel32-to-here
  then, ;
' cc-native-initializer is cc-native-init-fwd

: cc-ni-entry
  [lit] 0 cc-ni-head ! [lit] 0 cc-ni-tail !
  cc-emit-call-rel32-placeholder cc-ni-entry-patch ! ;
' cc-ni-entry is cc-native-init-entry-fwd

: cc-ni-finish
  cc-ni-entry-patch @ cc-patch-rel32-to-here
  cc-ni-head @
  begin, dup while,
    [lit] 232 cc-emit-byte
    dup @ cc-here-vaddr [lit] 4 + - cc-emit-4le
    [lit] 8 + @
  repeat, drop
  [lit] 195 cc-emit-byte ;
' cc-ni-finish is cc-native-init-finish-fwd
```

</details>

</details>

<details>
<summary>cc/119-cc-runtime.fth · System call helper</summary>

```forth file=cc/119-cc-runtime.fth
\ 119-cc-runtime.fth — the one kernel primitive of a compiled program.
\
\ It emits
\ __native_syscall (n, a1, a2, a3, a4, a5, a6): Linux i386 call n through
\ int 0x80, returning eax as the kernel gives it (-errno on failure),
\ sign-extended into edx.  A C library defines read, exit and the rest on
\ it (tinycc/mes-libc-native.c, tinycc/m2libc-native.c).
\
\ It is a leaf function with no frame.  Every argument occupies an 8-byte
\ caller-owned stack slot, and after the push below the first is at
\ [esp+8].  The sixth argument travels in ebp, the caller's frame base, so
\ that is saved.  The other registers hold nothing across a call, which
\ builder-hex0 needs: some of its calls return with ebx or esi changed.
\ Nothing lives below esp either, where the kernel's own frame may land.

create cc-native-name-syscall s, __native_syscall

: cc-native-runtime
  cc-native-name-syscall [lit] 16 ty-long [lit] 0 ty-make
  sk-func swap cc-here-vaddr cc-sym-add drop
  x{ 55 }                                         \ push ebp
  x{ 8b 44 24 08 }                                \ mov eax, dword [esp+8]
  x{ 8b 5c 24 10 }                                \ mov ebx, dword [esp+16]
  x{ 8b 4c 24 18 }                                \ mov ecx, dword [esp+24]
  x{ 8b 54 24 20 }                                \ mov edx, dword [esp+32]
  x{ 8b 74 24 28 }                                \ mov esi, dword [esp+40]
  x{ 8b 7c 24 30 }                                \ mov edi, dword [esp+48]
  x{ 8b 6c 24 38 }                                \ mov ebp, dword [esp+56]
  x{ cd 80 }                                      \ int 0x80
  x{ 5d }                                         \ pop ebp
  x{ 99 }                                         \ cdq
  x{ c3 } ;                                       \ ret
' cc-native-runtime is cc-native-runtime-fwd
```

</details>
