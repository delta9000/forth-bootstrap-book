# Writing an i386 executable

The compiler builds one executable in memory, including the headers the
kernel will read. To check its work, follow two numbers in the original
`return 42;` program. Where does execution start? Where does the call to
`main` land?

## Move between file offsets and addresses

`cc-out-pos` counts bytes already emitted into `cc-out-buf`. In this
single loadable segment the byte at file offset `p` will appear at
address `0x08048000 + p`. That address belongs to the future program.
The Forth process edits the byte at `cc-out-buf + p`.

The ELF header occupies 52 bytes and the program header another 32. That
puts the first instruction at offset 84 (`0x54`) and the entry address
at `0x08048054`. This instruction begins a small routine that will call
`main`.

## Finish a call after writing it

The compiler emits the call before it knows the function's address.
A **fixup** remembers where to fill in the missing number. For an i386
`call rel32` that number is the signed distance in bytes from the end of
the instruction to its target.

Here are the file offsets in hexadecimal for our test job.

| Offset | What goes there |
|---|---|
| `0x90` | `e8`, the call opcode |
| `0x91` | Start of the four-byte field to patch |
| `0x95` | First byte after the call |
| `0xc0` | First instruction of `main` |

Subtracting addresses cancels the common base. So `cc-patch-call-main`
can use `0xc0 − 0x95 = 0x2b`. The bytes are `e8 2b 00 00 00` in file
order. If you counted from the start of the field, where would the
processor land?

<details>
<summary>Check the destination</summary>

The mistaken distance would be `0x2f`. Adding it to `0x95` lands at
`0xc4`, four bytes into the function. The CPU always adds this distance
to the address **after** the call.

</details>

## Carry a value in two registers

An i386 register holds 32 bits. The compiler uses pairs, written high
half first. The current result lives in `edx:eax`. For a narrow integer
the unused high bits must agree with its type. An unsigned value extends
with zero bits. A signed value extends by repeating its sign bit.

Start with the simplest case. The parser has put 42 on the Forth
data stack. We want to write a load instruction into the output
buffer. Where should the four bytes of the number go?

```forth excerpt=cc/090-cc-emit.fth lines=245-247
: cc-emit-mov-edx:eax-imm32
  x{ b8 } cc-emit-4le                             \ mov eax, imm32
  x{ 99 } ;                                       \ cdq
```

The word `x{` uses the [same hex reader as `c{`](control.md#where-the-bytes-go).
It sends each byte to `cc-emit-byte`. That word stores the byte at
`cc-out-buf + cc-out-pos` and advances the position by one.

Read this definition at three different times.

1. **Loading the compiler.** The Forth reader sees `x{ b8 }`. It
   compiles code that will append the byte `b8` when this word runs.
2. **Compiling C.** The word runs. It appends `b8` at offset `0xcc`.
   `cc-emit-4le` consumes 42 and writes its four low bytes, least
   significant first. Finally the word appends `99`.
3. **Running the result.** The processor reads `b8 2a 00 00 00` as
   “load 42 into `eax`.” It reads `99` as `cdq`, which copies the sign
   bit of `eax` across `edx`. The pair is now `00000000:0000002a`.

The Forth word has finished after six bytes. In the
[bytes we inspected](load.md#follow-42-from-text-to-exit-status)
there are **two** copies of `99`. Who wrote the second? Keep that
question open until we reach the return statement.

### When is the short load safe?

The two digits of `42` give us a nonnegative value. So does the
decimal spelling `2147483648`. If we put the latter into `eax` and
ran `cdq`, the high half would become `ffffffff` because bit 31
is set. We need a second load to put the correct high half in `edx`.

```forth excerpt=cc/090-cc-emit.fth lines=258-263
: cc-emit-mov-edx:eax-int
  dup [lit] 2147483648 / if,
    cc-emit-mov-edx:eax-imm64
  else,
    cc-emit-mov-edx:eax-imm32
  then, ;
```

The division tests the value. For 42, `dup` keeps a copy for the
writer and the quotient is zero, so `if,` takes the second path.
Even `42LL` can use that short load. The C type and the number of
instructions needed to form a value are separate decisions.

An operation has to preserve this representation. To add two pairs,
`cc-emit-add-edx:eax-ebx:ecx` adds the low halves first. If the sum
overflows 32 bits, the processor sets its carry flag. The next instruction
adds both high halves and that carry. Try adding one to
`00000000:ffffffff` as a `long long`. The low half becomes zero and the
carry makes the high half one.

We've met the word that emits a load. Now find
[the parser decision that calls it](cc-expressions.md#one-number-and-a-semicolon).

## Source for the executable format and instructions

<details>
<summary>cc/080-cc-elf.fth · ELF headers and size fields</summary>

```forth file=cc/080-cc-elf.fth
\ 080-cc-elf.fth — ELF32 header + program header of the output.
\
\ Layout: 52-byte Elf32_Ehdr + 32-byte Elf32_Phdr (one PT_LOAD) = 84 bytes.
\ Code begins at vaddr 0x08048054, file offset 84.  0x08048000 is where
\ builder-hex0 puts a process and where Linux i386 programs traditionally
\ load.
\
\ Depends on 030-cc-io.fth (x{, cc-emit-4le, cc-out-pos, cc-out-patch-4le).

[lit] 134512640 constant cc-base-vaddr           \ 0x08048000
[lit] 134512724 constant cc-entry-vaddr          \ 0x08048054

\ cc-here-vaddr ( -- vaddr )  The address the next emitted byte will have
\ when the output runs: its file offset (cc-out-pos) plus the load address.
: cc-here-vaddr  cc-base-vaddr cc-out-pos @ + ;

\ p_filesz lives at file offset 68, 4 bytes LE; p_memsz at 72.
[lit] 68 constant cc-filesz-offset
[lit] 72 constant cc-memsz-offset

\ cc-emit-elf-header ( -- )  Emit the 84-byte header at start of cc-out-buf.
\ p_filesz and p_memsz are left 0 (patched in cc-finalize-elf).
: cc-emit-elf-header
  x{ 7f 45 4c 46 }                                \ e_ident: magic
  x{ 01 01 01 00 }                                \ 32-bit, little-endian, version 1, System V
  x{ 00 00 00 00 00 00 00 00 }                    \ e_ident padding
  x{ 02 00 }                                      \ e_type = ET_EXEC
  x{ 03 00 }                                      \ e_machine = EM_386
  [lit] 1 cc-emit-4le                             \ e_version
  cc-entry-vaddr cc-emit-4le                      \ e_entry = 0x08048054
  [lit] 52 cc-emit-4le                            \ e_phoff
  [lit] 0 cc-emit-4le                             \ e_shoff
  [lit] 0 cc-emit-4le                             \ e_flags
  x{ 34 00 }                                      \ e_ehsize = 52
  x{ 20 00 }                                      \ e_phentsize = 32
  x{ 01 00 }                                      \ e_phnum = 1
  x{ 00 00 00 00 00 00 }                          \ e_shentsize, e_shnum, e_shstrndx
  \ Program header (32 bytes, one PT_LOAD):
  [lit] 1 cc-emit-4le                             \ p_type = PT_LOAD
  [lit] 0 cc-emit-4le                             \ p_offset
  cc-base-vaddr cc-emit-4le                       \ p_vaddr = 0x08048000
  cc-base-vaddr cc-emit-4le                       \ p_paddr
  [lit] 0 cc-emit-4le                             \ p_filesz (patched later)
  [lit] 0 cc-emit-4le                             \ p_memsz (patched later)
  [lit] 7 cc-emit-4le                             \ p_flags = R|W|X
  [lit] 4096 cc-emit-4le ;                        \ p_align = 0x1000

\ cc-bss-size ( -- a )  Bytes of zeroed memory the program needs after its
\ file image (its bss, 090-cc-emit.fth); cc-finalize-globals sets it.
variable cc-bss-size

\ cc-bss-end-patch ( -- a )  File offset of the imm32 in the entry stub
\ (117-cc-native-program.fth) that holds the address just past the bss.
variable cc-bss-end-patch

\ cc-finalize-elf ( -- )  After codegen: p_filesz is the file's length,
\ p_memsz adds the bss, and the entry stub learns where the bss ends.
: cc-finalize-elf
  cc-out-pos @ cc-filesz-offset cc-out-patch-4le
  cc-out-pos @ cc-bss-size @ + cc-memsz-offset cc-out-patch-4le
  cc-here-vaddr cc-bss-size @ + cc-bss-end-patch @ cc-out-patch-4le ;
```

</details>

<details>
<summary>cc/090-cc-emit.fth · Instruction writers</summary>

<details>
<summary>Register pairs, branches, strings and global storage · lines 1–216</summary>

```forth file=cc/090-cc-emit.fth
\ 090-cc-emit.fth — code emission: branches and fixups, the globals' two
\ areas, and the i386 instruction encoders.
\
\ All output goes to cc-out-buf through cc-emit-byte and cc-emit-4le
\ (030-cc-io.fth); nothing here touches the seed's HERE pointer.
\
\ Values are 64 bits wide, in the compiler and in the code it emits, and
\ the processor's registers are 32.  So a value is held in a pair of
\ registers, written high:low:
\
\   edx:eax  the current expression result, and a function's result
\   ebx:ecx  the right operand of a binary operation
\   edi:esi  the old value of a postfix ++ or --, and the scrutinee of a
\            switch
\
\ and esi alone is the source address of a copy, ebp the frame base.
\
\ Names.  An encoder is named cc-emit-, the operation, then its operands
\ as the instructions have them, destination first: a pair where the
\ word works on both halves (cc-emit-add-edx:eax-ebx:ecx is add eax, ecx
\ and adc edx, ebx), one register where it reads or writes only that
\ (cc-emit-load-via-eax loads through the address in eax;
\ cc-emit-extend-eax fills edx from eax).  The comments of the layers
\ above use the pair names the same way, and write an instruction on a
\ pair as one line (`push edi:esi`, `test edx:eax`).  In this file's
\ comments "the pair" alone is edx:eax.
\
\ An instruction on a pair is an instruction on each half.  The layers
\ above rely on edx:eax holding every value extended to 64 bits from its
\ C type (cc-emit-convert-edx:eax restores that after each operation):
\ edx is the sign or zero extension of eax for every type of 4 bytes or
\ less, and the high half of a long long.  Loads, stores, add, subtract,
\ multiply, shifts, the logic operations, comparisons and the test for
\ zero therefore work on the whole pair for every type.  Division works
\ on the low halves only; 100-cc-expr.fth refuses it for an 8-byte type.
\
\ Stack slots are 8 bytes: a local, an argument and a pushed temporary
\ each hold a whole pair, low half at the lower address.
\
\ Every byte line carries its instruction as a comment;
\ tests/cc/asm-check.py assembles the comments with GNU as and
\ compares.
\
\ Depends on 020 (cc-die, cc-check-cap, cc-alloc), 030 (cc-emit-byte,
\ cc-emit-4le, cell[]), 050 (cc-decode-escape) and 060 (ty-size,
\ ty-unsigned?).

\ ===========================================================================
\ Conditional / unconditional branches with rel32 fixups.
\ ===========================================================================

\ cc-emit-jz-rel32-placeholder ( -- patch-offset )
\ Emits `0F 84 00 00 00 00`; returns the file-offset of the rel32 cell
\ so the caller can later patch it with cc-patch-rel32-to-here.
: cc-emit-jz-rel32-placeholder
  x{ 0f 84 } cc-out-pos @ 0 cc-emit-4le ;         \ jz rel32

\ cc-emit-jmp-rel32-placeholder ( -- patch-offset )
\ Emits `E9 00 00 00 00`; returns the rel32 file-offset.
: cc-emit-jmp-rel32-placeholder
  x{ e9 } cc-out-pos @ 0 cc-emit-4le ;            \ jmp rel32

\ cc-emit-call-rel32-placeholder ( -- patch-offset )
\ Emits `E8 00 00 00 00`; returns the rel32 file-offset.  Used for forward
\ function calls whose target vaddr is not yet known.  The caller threads the
\ patch offset onto a fixup list attached to the callee's prototype symbol;
\ the list is walked and patched when the function is later defined.
: cc-emit-call-rel32-placeholder
  x{ e8 } cc-out-pos @ 0 cc-emit-4le ;            \ call rel32

\ cc-emit-jnz-rel32-placeholder ( -- patch-offset )
\ Emits `0F 85 00 00 00 00`; returns the rel32 file-offset.  Used by `||`'s
\ short-circuit fast-path: if LHS is non-zero, skip RHS and produce 1.
: cc-emit-jnz-rel32-placeholder
  x{ 0f 85 } cc-out-pos @ 0 cc-emit-4le ;         \ jnz rel32

\ cc-patch-rel32-to-here ( patch-offset -- )
\ rel32 = current cc-out-pos - (patch-offset + 4).
: cc-patch-rel32-to-here
  cc-out-pos @                                    ( patch-off target-off )
  over [lit] 4 + -                                ( patch-off rel32 )
  swap cc-out-patch-4le ;

\ cc-emit-call-eax ( -- )  Call the function whose address is in eax.
: cc-emit-call-eax
  x{ ff d0 } ;                                    \ call eax

\ cc-add-fixup-to-list ( fixup-offset list-var -- )  Allocate a 16-byte node
\ and prepend it to the linked list rooted at list-var.  Defined here so
\ 100-cc-expr.fth (loaded before 112-cc-stmt.fth) can reference it from the
\ forward-function-rvalue path in cc-parse-primary.
: cc-add-fixup-to-list                            ( off var -- )
  [lit] 16 cc-alloc                               ( off var node )
  >r                                              ( off var ; R: node )
  swap r@ !                                       ( var ; R: node )
  dup @ r@ [lit] 8 + !                            ( var ; R: node )
  r> swap ! ;                                     ( -- )

\ ===========================================================================
\ String-literal byte emission with C-escape decoding.
\ ===========================================================================
\ Walks ( src-addr src-len ) and copies bytes into cc-out-buf, decoding each
\ escape with cc-decode-escape (050), the same table character literals
\ use.  Appends a trailing NUL byte.
\
\ Stack convention inside the loop: ( src len ).

: cc-emit-string-bytes                            ( src-addr src-len -- )
  begin,
    dup [lit] 0 >
  while,
    over c@ backslash = if,
      dup [lit] 2 >= if,
        \ Have at least one more byte for the escape.
        over 1+ cc-decode-escape                  ( src len byte n )
        swap cc-emit-byte 1+                      ( src len k )
        \ Advance src by k (the backslash and the escape), len by -k.
        >r swap r@ + swap r> -
      else,
        \ Trailing backslash with no follow-up char: emit literally.
        over c@ cc-emit-byte
        swap 1+ swap 1-
      then,
    else,
      over c@ cc-emit-byte
      swap 1+ swap 1-
    then,
  repeat,
  drop drop
  0 cc-emit-byte ;                                \ trailing NUL terminator

\ ===========================================================================
\ File-scope global variables.
\ ===========================================================================
\ Globals live in two areas placed after the code, in the same PT_LOAD
\ segment:
\   data  cc-nobject (115) reserves a fresh slot here for an object
\         declared with an initializer. The file carries zeroed storage.
\         Code from 118 runs the static initializers before main.
\   bss   fresh slots without initializers, including scalars, and
\         enlarged objects. The loader supplies the space beyond p_filesz
\         up to p_memsz. Each byte there starts at zero.
\ Each global gets a SLOT: its offset in the data area, or cc-bss-flag
\ plus its offset in the bss.
\
\ At codegen time, an IDENT referring to a sk-global emits
\     mov eax, <imm32 placeholder = 0>             ; 5 bytes
\     xor edx, edx
\ and records (patch-offset-in-cc-out-buf, slot) into the cc-gfixup arrays.
\
\ At cc-finalize-globals (called after parsing, before cc-finalize-elf):
\   1. cc-globals-base-vaddr := cc-here-vaddr (080); the bss starts at
\      the first 8-aligned address after the data.
\   2. Append cc-globals-buf bytes to cc-out-buf.
\   3. For each fixup, compute the slot's vaddr and patch the placeholder
\      imm32 in cc-out-buf at the recorded patch-offset.

[lit] 65536 constant cc-globals-cap                \ data area: 64 KiB
create cc-globals-buf  cc-globals-cap allot
variable cc-globals-pos

[lit] 268435456 constant cc-bss-cap                \ bss: 256 MiB
variable cc-bss-pos
[lit] 1099511627776 constant cc-bss-flag           \ 2^40: "this slot is in the bss"

\ Capacity for deferred global-vaddr fixups (each use of a global's name
\ is one).
[lit] 16384 constant cc-gfixup-cap
create cc-gfixup-out-pos cc-gfixup-cap [lit] 8 * allot
create cc-gfixup-slot cc-gfixup-cap [lit] 8 * allot
variable cc-gfixup-count

variable cc-globals-base-vaddr                   \ set by cc-finalize-globals
variable cc-bss-base-vaddr                       \ set by cc-finalize-globals

\ cc-globals-init ( -- )  Reset globals + fixup state at the start of compile.
: cc-globals-init
  [lit] 0 cc-globals-pos !
  [lit] 0 cc-bss-pos !
  [lit] 0 cc-gfixup-count !
  [lit] 0 cc-globals-base-vaddr !
  \ Zero the globals buffer so uninitialized globals are guaranteed zero
  \ even if a previous run left bytes in there.  Loop walks i = 0..cap-1.
  [lit] 0
  begin, dup cc-globals-cap < while,
    [lit] 0 over cc-globals-buf + c!
    1+
  repeat, drop ;

\ cc-globals-alloc ( bytes -- slot )  Reserve `bytes` bytes of the data
\ area; return the offset of the first reserved byte.  Dies with 80 if
\ cc-globals-buf would overflow.
: cc-globals-alloc                                 ( bytes -- slot )
  dup cc-globals-pos @ + cc-globals-cap [lit] 80 cc-check-cap
  cc-globals-pos @                                 ( bytes slot )
  swap                                              ( slot bytes )
  cc-globals-pos +! ;

\ cc-bss-alloc ( bytes -- slot )  Reserve `bytes` zeroed bytes in the bss;
\ return the slot (cc-bss-flag + offset).  Dies with 82 past cc-bss-cap.
: cc-bss-alloc                                     ( bytes -- slot )
  dup cc-bss-pos @ + cc-bss-cap [lit] 82 cc-check-cap
  cc-bss-pos @ cc-bss-flag +                       ( bytes slot )
  swap cc-bss-pos +! ;

\ cc-gfixup-add ( patch-offset slot -- )  Record a deferred global-vaddr fixup.
\ Indexes its two parallel arrays with cell[] (030-cc-io.fth).
: cc-gfixup-add                                    ( patch-off slot -- )
  cc-gfixup-count @ 1+ cc-gfixup-cap [lit] 81 cc-check-cap
  cc-gfixup-count @                                 ( patch-off slot i )
  >r                                                \ park i on rstack
  r@ cc-gfixup-slot     cell[] !                   \ store slot
  r@ cc-gfixup-out-pos  cell[] !                   \ store patch-off
  r> drop
  [lit] 1 cc-gfixup-count +! ;

```

</details>

<details>
<summary>Immediate loads, stack operations, memory access and conversions · lines 217–426</summary>

```forth file=cc/090-cc-emit.fth
\ ===========================================================================
\ Extending the low half
\ ===========================================================================

\ cc-emit-extend-eax ( unsigned? -- )  edx := the zero or sign extension of
\ eax.
: cc-emit-extend-eax
  if,
    x{ 31 d2 }                                    \ xor edx, edx
  else,
    x{ 99 }                                       \ cdq
  then, ;

\ cc-emit-extend-ecx ( unsigned? -- )  ebx := the zero or sign extension of
\ ecx.
: cc-emit-extend-ecx
  if,
    x{ 31 db }                                    \ xor ebx, ebx
  else,
    x{ 89 cb }                                    \ mov ebx, ecx
    x{ c1 fb 1f }                                 \ sar ebx, 31
  then, ;

\ ===========================================================================
\ Immediate loads
\ ===========================================================================

\ cc-emit-mov-edx:eax-imm32 ( v -- )  The pair := v, a signed 32-bit value.
: cc-emit-mov-edx:eax-imm32
  x{ b8 } cc-emit-4le                             \ mov eax, imm32
  x{ 99 } ;                                       \ cdq

\ cc-emit-mov-edx:eax-imm64 ( v -- )  The pair := v, all 64 bits: the low
\ four bytes of v, then v divided by 2^32.
: cc-emit-mov-edx:eax-imm64
  x{ b8 } dup cc-emit-4le                         \ mov eax, imm32
  x{ ba } [lit] 4294967296 / cc-emit-4le ;        \ mov edx, imm32

\ cc-emit-mov-edx:eax-int ( v -- )  Load an integer literal by the shorter
\ of the two.  Literals are never negative (a leading `-` is unary minus), so
\ one unsigned division finds those that fit a signed 32-bit immediate.
: cc-emit-mov-edx:eax-int
  dup [lit] 2147483648 / if,
    cc-emit-mov-edx:eax-imm64
  else,
    cc-emit-mov-edx:eax-imm32
  then, ;

\ cc-emit-mov-edx:eax-address-placeholder ( -- patch-offset )  The pair :=
\ an address not known yet.  An address is 4 bytes; patch-offset is where they
\ go (cc-out-patch-address).
: cc-emit-mov-edx:eax-address-placeholder
  x{ b8 } cc-out-pos @ [lit] 0 cc-emit-4le        \ mov eax, imm32
  x{ 31 d2 } ;                                    \ xor edx, edx

\ cc-out-patch-address ( vaddr offset -- )  Fill in such a placeholder.
: cc-out-patch-address  cc-out-patch-4le ;

\ ===========================================================================
\ Stack ops
\ ===========================================================================
\ A push stores the high half first, so the low half lies at the lower
\ address, as it does in memory.

: cc-emit-push-edx:eax
  x{ 52 }                                         \ push edx
  x{ 50 } ;                                       \ push eax

: cc-emit-pop-edx:eax
  x{ 58 }                                         \ pop eax
  x{ 5a } ;                                       \ pop edx

: cc-emit-pop-ebx:ecx
  x{ 59 }                                         \ pop ecx
  x{ 5b } ;                                       \ pop ebx

\ A switch saves the outer scrutinee around itself; a postfix ++ or --
\ pops the old value it pushed from edx:eax.
: cc-emit-push-edi:esi
  x{ 57 }                                         \ push edi
  x{ 56 } ;                                       \ push esi

: cc-emit-pop-edi:esi
  x{ 5e }                                         \ pop esi
  x{ 5f } ;                                       \ pop edi

\ ===========================================================================
\ Local-variable access
\ ===========================================================================
\ Locals live at [ebp - 8*(slot+1)], the high half 4 bytes above the low.
\
\ cc-emit-half-ea ( slot half modrm8 -- )  Emit the ModR/M byte and the
\ displacement for [ebp - 8*(slot+1) + half]; half is 0 or 4.  modrm8 is
\ the mod=01 (disp8) form.  A displacement of -128..127 is emitted that
\ way; any other switches to mod=10 (modrm8 + 0x40) and a disp32.  The
\ range test adds 128 and divides, unsigned, by 256.
: cc-emit-half-ea
  >r swap 1+ [lit] 8 * -                          ( disp ; R: modrm8 )
  dup [lit] 128 + [lit] 256 / if,
    r> $40 + cc-emit-byte
    cc-emit-4le
  else,
    r> cc-emit-byte
    $ff and cc-emit-byte
  then, ;

: cc-emit-load-local                              ( slot -- )
  dup
  x{ 8b } [lit] 0 $45 cc-emit-half-ea             \ mov eax, dword [ebp+disp]
  x{ 8b } [lit] 4 $55 cc-emit-half-ea ;           \ mov edx, dword [ebp+disp+4]

\ The address of a local.  A pointer is 4 bytes, so its high half is 0.
: cc-emit-lea-edx:eax-local                       ( slot -- )
  x{ 8d } [lit] 0 $45 cc-emit-half-ea             \ lea eax, [ebp+disp]
  x{ 31 d2 } ;                                    \ xor edx, edx

\ ===========================================================================
\ Loads and stores through an address
\ ===========================================================================
\ The address is the low half: eax for a load, ecx for a store.

: cc-emit-load-via-eax
  x{ 8b 50 04 }                                   \ mov edx, dword [eax+4]
  x{ 8b 00 } ;                                    \ mov eax, dword [eax]

: cc-emit-store-via-ecx
  x{ 89 01 }                                      \ mov dword [ecx], eax
  x{ 89 51 04 } ;                                 \ mov dword [ecx+4], edx

: cc-emit-store-byte-via-ecx
  x{ 88 01 } ;                                    \ mov byte [ecx], al

\ cc-emit-load-typed-via-eax ( ty -- )  The pair := *(T *)eax, extended.
: cc-emit-load-typed-via-eax
  dup ty-size [lit] 1 = if,
    x{ 0f }
    dup ty-unsigned? if, $b6 else, $be then, cc-emit-byte
    x{ 00 }                                       \ movzx/movsx eax, byte [eax]
    ty-unsigned? cc-emit-extend-eax exit,
  then,
  dup ty-size [lit] 2 = if,
    x{ 0f }
    dup ty-unsigned? if, $b7 else, $bf then, cc-emit-byte
    x{ 00 }                                       \ movzx/movsx eax, word [eax]
    ty-unsigned? cc-emit-extend-eax exit,
  then,
  dup ty-size [lit] 4 = if,
    x{ 8b 00 }                                    \ mov eax, dword [eax]
    ty-unsigned? cc-emit-extend-eax exit,
  then,
  drop cc-emit-load-via-eax ;

\ cc-emit-store-typed-via-ecx ( ty -- )  *(T *)ecx := the pair, as wide as T.
: cc-emit-store-typed-via-ecx
  ty-size
  dup [lit] 1 = if, drop cc-emit-store-byte-via-ecx exit, then,
  dup [lit] 2 = if,
    drop x{ 66 89 01 } exit,                      \ mov word [ecx], ax
  then,
  [lit] 4 = if,
    x{ 89 01 }                                    \ mov dword [ecx], eax
  else, cc-emit-store-via-ecx then, ;

\ cc-emit-load-local-typed ( slot ty -- )
: cc-emit-load-local-typed
  swap cc-emit-lea-edx:eax-local cc-emit-load-typed-via-eax ;

\ ===========================================================================
\ Conversions
\ ===========================================================================

\ cc-emit-convert-edx:eax ( ty -- )  Truncate the pair to T and extend it
\ again.  An 8-byte type needs nothing.
: cc-emit-convert-edx:eax
  dup ty-size [lit] 1 = if,
    x{ 0f }
    dup ty-unsigned? if, $b6 else, $be then, cc-emit-byte
    x{ c0 }                                       \ movzx/movsx eax, al
    ty-unsigned? cc-emit-extend-eax exit,
  then,
  dup ty-size [lit] 2 = if,
    x{ 0f }
    dup ty-unsigned? if, $b7 else, $bf then, cc-emit-byte
    x{ c0 }                                       \ movzx/movsx eax, ax
    ty-unsigned? cc-emit-extend-eax exit,
  then,
  dup ty-size [lit] 4 = if,
    ty-unsigned? cc-emit-extend-eax exit,
  then,
  drop ;

\ cc-emit-convert-ebx:ecx ( ty -- )  Same conversion for the right operand.
: cc-emit-convert-ebx:ecx
  dup ty-size [lit] 1 = if,
    x{ 0f }
    dup ty-unsigned? if, $b6 else, $be then, cc-emit-byte
    x{ c9 }                                       \ movzx/movsx ecx, cl
    ty-unsigned? cc-emit-extend-ecx exit,
  then,
  dup ty-size [lit] 2 = if,
    x{ 0f }
    dup ty-unsigned? if, $b7 else, $bf then, cc-emit-byte
    x{ c9 }                                       \ movzx/movsx ecx, cx
    ty-unsigned? cc-emit-extend-ecx exit,
  then,
  dup ty-size [lit] 4 = if,
    ty-unsigned? cc-emit-extend-ecx exit,
  then,
  drop ;

```

</details>

<details>
<summary>Register moves, arithmetic and division · lines 427–585</summary>

```forth file=cc/090-cc-emit.fth
\ ===========================================================================
\ Register-to-register moves
\ ===========================================================================

: cc-emit-mov-ebx:ecx-edx:eax
  x{ 89 c1 }                                      \ mov ecx, eax
  x{ 89 d3 } ;                                    \ mov ebx, edx

\ A function returns its value in edx:eax, where expressions keep theirs,
\ so a call's result and a return's value need no move.

: cc-emit-zero-edx:eax
  x{ 31 c0 }                                      \ xor eax, eax
  x{ 31 d2 } ;                                    \ xor edx, edx

: cc-emit-mov-edi:esi-edx:eax
  x{ 89 c6 }                                      \ mov esi, eax
  x{ 89 d7 } ;                                    \ mov edi, edx

: cc-emit-mov-edx:eax-edi:esi
  x{ 89 f0 }                                      \ mov eax, esi
  x{ 89 fa } ;                                    \ mov edx, edi

: cc-emit-mov-esi-eax
  x{ 89 c6 } ;                                    \ mov esi, eax

\ ===========================================================================
\ Switch dispatch
\ ===========================================================================
\ The pair edx:eax is free during dispatch.  cc-emit-cmp-edi:esi-edx:eax
\ sets ZF when the scrutinee in edi:esi equals it, and destroys it.
: cc-emit-cmp-edi:esi-edx:eax
  x{ 31 f0 }                                      \ xor eax, esi
  x{ 31 fa }                                      \ xor edx, edi
  x{ 09 d0 } ;                                    \ or eax, edx

: cc-emit-cmp-edi:esi-imm32                       ( v -- )
  cc-emit-mov-edx:eax-imm32 cc-emit-cmp-edi:esi-edx:eax ;

\ ===========================================================================
\ Arithmetic and logic on the pair, with ebx:ecx as the right operand
\ ===========================================================================

: cc-emit-add-edx:eax-ebx:ecx
  x{ 01 c8 }                                      \ add eax, ecx
  x{ 11 da } ;                                    \ adc edx, ebx

: cc-emit-sub-edx:eax-ebx:ecx
  x{ 29 c8 }                                      \ sub eax, ecx
  x{ 19 da } ;                                    \ sbb edx, ebx

: cc-emit-and-edx:eax-ebx:ecx
  x{ 21 c8 }                                      \ and eax, ecx
  x{ 21 da } ;                                    \ and edx, ebx

: cc-emit-or-edx:eax-ebx:ecx
  x{ 09 c8 }                                      \ or eax, ecx
  x{ 09 da } ;                                    \ or edx, ebx

: cc-emit-xor-edx:eax-ebx:ecx
  x{ 31 c8 }                                      \ xor eax, ecx
  x{ 31 da } ;                                    \ xor edx, ebx

: cc-emit-not-edx:eax
  x{ f7 d0 }                                      \ not eax
  x{ f7 d2 } ;                                    \ not edx

\ Negating the low half borrows from the high one unless it was 0.
: cc-emit-neg-edx:eax
  x{ f7 d8 }                                      \ neg eax
  x{ 83 d2 00 }                                   \ adc edx, 0
  x{ f7 da } ;                                    \ neg edx

\ cc-emit-add-edx:eax-imm32 ( imm32 -- )  Add a signed 32-bit constant: its
\ high half is 0 or -1.
: cc-emit-add-edx:eax-imm32
  x{ 05 } dup cc-emit-4le                         \ add eax, imm32
  x{ 83 d2 } 0< $ff and cc-emit-byte ;            \ adc edx, 0 or -1

\ The low 64 bits of a product: the product of the low halves, plus both
\ cross products in the high half.
: cc-emit-imul-edx:eax-ebx:ecx
  x{ 0f af d1 }                                   \ imul edx, ecx
  x{ 0f af d8 }                                   \ imul ebx, eax
  x{ 01 d3 }                                      \ add ebx, edx
  x{ f7 e1 }                                      \ mul ecx
  x{ 01 da } ;                                    \ add edx, ebx

\ An index times an element size is a signed 32-bit offset.
: cc-emit-shl-eax-3
  x{ c1 e0 03 }                                   \ shl eax, 3
  x{ 99 } ;                                       \ cdq

: cc-emit-scale-eax                               ( bytes -- )
  dup [lit] 1 = if, drop exit, then,
  dup [lit] 8 = if, drop cc-emit-shl-eax-3 exit, then,
  x{ 69 c0 } cc-emit-4le                          \ imul eax, eax, imm32
  x{ 99 } ;                                       \ cdq

\ ===========================================================================
\ Shifts of the pair by cl
\ ===========================================================================
\ The processor takes a 32-bit shift count modulo 32.  shld and shrd move
\ bits across the halves for counts 0..31; for 32..63 the half that was
\ shifted by (count - 32) moves over and the other is filled.

: cc-emit-shl-edx:eax-cl
  x{ 0f a5 c2 }                                   \ shld edx, eax, cl
  x{ d3 e0 }                                      \ shl eax, cl
  x{ f6 c1 20 }                                   \ test cl, 32
  x{ 74 04 }                                      \ jz +4
  x{ 89 c2 }                                      \ mov edx, eax
  x{ 31 c0 } ;                                    \ xor eax, eax

: cc-emit-shr-edx:eax-cl
  x{ 0f ad d0 }                                   \ shrd eax, edx, cl
  x{ d3 ea }                                      \ shr edx, cl
  x{ f6 c1 20 }                                   \ test cl, 32
  x{ 74 04 }                                      \ jz +4
  x{ 89 d0 }                                      \ mov eax, edx
  x{ 31 d2 } ;                                    \ xor edx, edx

: cc-emit-sar-edx:eax-cl
  x{ 0f ad d0 }                                   \ shrd eax, edx, cl
  x{ d3 fa }                                      \ sar edx, cl
  x{ f6 c1 20 }                                   \ test cl, 32
  x{ 74 05 }                                      \ jz +5
  x{ 89 d0 }                                      \ mov eax, edx
  x{ c1 fa 1f } ;                                 \ sar edx, 31

\ ===========================================================================
\ Division of the low halves
\ ===========================================================================
\ idiv and div divide edx:eax by ecx, leaving the quotient in eax and the
\ remainder in edx.  Both operands are 4 bytes wide, so the dividend's high
\ half is the extension of eax, and the result is extended again.

: cc-emit-idiv-quotient
  x{ 99 }                                         \ cdq
  x{ f7 f9 }                                      \ idiv ecx
  x{ 99 } ;                                       \ cdq

: cc-emit-idiv-remainder
  x{ 99 }                                         \ cdq
  x{ f7 f9 }                                      \ idiv ecx
  x{ 89 d0 }                                      \ mov eax, edx
  x{ 99 } ;                                       \ cdq

: cc-emit-udiv-quotient
  x{ 31 d2 }                                      \ xor edx, edx
  x{ f7 f1 }                                      \ div ecx
  x{ 31 d2 } ;                                    \ xor edx, edx

: cc-emit-udiv-remainder
  x{ 31 d2 }                                      \ xor edx, edx
  x{ f7 f1 }                                      \ div ecx
  x{ 89 d0 }                                      \ mov eax, edx
  x{ 31 d2 } ;                                    \ xor edx, edx

```

</details>

<details>
<summary>Comparisons, calls and function entry and return · lines 586–719</summary>

```forth file=cc/090-cc-emit.fth
\ ===========================================================================
\ Comparisons of the pairs: the pair := 0 or 1.
\ ===========================================================================
\ cc-emit-set-edx:eax ( setX-opcode -- )  The common tail; the
\ caller passes the second byte of the setcc opcode.
: cc-emit-set-edx:eax
  x{ 0f } cc-emit-byte x{ c0 }                    \ setX al  (X: the opcode byte passed in)
  x{ 0f b6 c0 }                                   \ movzx eax, al
  x{ 31 d2 } ;                                    \ xor edx, edx

\ Equal pairs differ in no bit of either half.
: cc-emit-cmp-equal                               ( setX-opcode -- )
  x{ 31 c8 }                                      \ xor eax, ecx
  x{ 31 da }                                      \ xor edx, ebx
  x{ 09 d0 }                                      \ or eax, edx
  cc-emit-set-edx:eax ;

\ Subtracting the low halves and then, with the borrow, the high ones
\ leaves the sign, overflow and carry flags of the 64-bit difference
\ left - right, which is all that "less" and "not less" read.
: cc-emit-cmp-less                                ( setX-opcode -- )
  x{ 39 c8 }                                      \ cmp eax, ecx
  x{ 19 da }                                      \ sbb edx, ebx
  cc-emit-set-edx:eax ;

\ The zero flag is not that of the whole difference, so "greater" is
\ "less" with the operands exchanged: right - left.
: cc-emit-cmp-greater                             ( setX-opcode -- )
  x{ 39 c1 }                                      \ cmp ecx, eax
  x{ 19 d3 }                                      \ sbb ebx, edx
  cc-emit-set-edx:eax ;

: cc-emit-cmp-eq  $94 cc-emit-cmp-equal ;         \ sete al
: cc-emit-cmp-ne  $95 cc-emit-cmp-equal ;         \ setne al
: cc-emit-cmp-lt  $9c cc-emit-cmp-less ;          \ setl al
: cc-emit-cmp-ge  $9d cc-emit-cmp-less ;          \ setge al
: cc-emit-cmp-gt  $9c cc-emit-cmp-greater ;       \ setl al
: cc-emit-cmp-le  $9d cc-emit-cmp-greater ;       \ setge al
: cc-emit-cmp-ult $92 cc-emit-cmp-less ;          \ setb al
: cc-emit-cmp-uge $93 cc-emit-cmp-less ;          \ setae al
: cc-emit-cmp-ugt $92 cc-emit-cmp-greater ;       \ setb al
: cc-emit-cmp-ule $93 cc-emit-cmp-greater ;       \ setae al

\ ===========================================================================
\ Tests for zero, on the whole pair
\ ===========================================================================

\ ZF := the pair is 0.  The pair is preserved.
: cc-emit-test-edx:eax
  x{ 85 c0 }                                      \ test eax, eax
  x{ 75 02 }                                      \ jnz +2
  x{ 85 d2 } ;                                    \ test edx, edx

\ The pair := (the pair == 0).  Used by unary '!'.
: cc-emit-not-zero-flag
  x{ 09 d0 }                                      \ or eax, edx
  x{ 0f 94 c0 }                                   \ sete al
  x{ 0f b6 c0 }                                   \ movzx eax, al
  x{ 31 d2 } ;                                    \ xor edx, edx

\ ===========================================================================
\ Function prologue / epilogue
\ ===========================================================================
\ A call pushes a 4-byte return address and the prologue a 4-byte ebp, half
\ a slot each.  The layers above number the parameters as
\ slots below zero: slot -3 is the first, at [ebp+16].  Eight more bytes
\ under the saved ebp put it there.
\
\   [ebp+16]  the first argument (slot -3)
\   [ebp+12]  the return address
\   [ebp+8]   the caller's ebp
\   [ebp]     8 unused bytes
\   [ebp-8]   the first local (slot 0)

: cc-emit-prologue                                ( frame-bytes -- )
  x{ 55 }                                         \ push ebp
  x{ 83 ec 08 }                                   \ sub esp, 8
  x{ 89 e5 }                                      \ mov ebp, esp
  x{ 81 ec } cc-emit-4le ;                        \ sub esp, imm32

: cc-emit-epilogue
  x{ 8d 65 08 }                                   \ lea esp, [ebp+8]
  x{ 5d }                                         \ pop ebp
  x{ c3 } ;                                       \ ret

\ ===========================================================================
\ Global references
\ ===========================================================================

\ cc-emit-global-ref ( slot -- )  The pair := the global's address, through
\ a placeholder that cc-finalize-globals (110) patches.
: cc-emit-global-ref
  x{ b8 } cc-out-pos @ [lit] 0 cc-emit-4le        \ mov eax, imm32
  swap cc-gfixup-add
  x{ 31 d2 } ;                                    \ xor edx, edx

\ ===========================================================================
\ Sequences of the native call ABI and of struct copies
\ ===========================================================================

\ cc-native-swap-args ( off1 off2 -- )  Exchange the 8-byte slots at two
\ offsets from esp, a half at a time.
: cc-native-swap-halves                           ( off1 off2 -- )
  >r
  dup x{ 8b 84 24 } cc-emit-4le                   \ mov eax, dword [esp+off1]
  r@ x{ 8b 8c 24 } cc-emit-4le                    \ mov ecx, dword [esp+off2]
  x{ 89 8c 24 } cc-emit-4le                       \ mov dword [esp+off1], ecx
  r> x{ 89 84 24 } cc-emit-4le ;                  \ mov dword [esp+off2], eax
: cc-native-swap-args
  2dup cc-native-swap-halves
  [lit] 4 + swap [lit] 4 + swap cc-native-swap-halves ;

: cc-native-drop-args                             ( n -- )
  dup if,
    x{ 81 c4 } [lit] 8 * cc-emit-4le              \ add esp, n*8
  else, drop then, ;

\ The function address pushed before a call's n arguments, for call eax.
: cc-native-load-call-target                      ( n -- )
  x{ 8b 84 24 } [lit] 8 * cc-emit-4le ;           \ mov eax, dword [esp+n*8]

\ cc-emit-exit-125 ( -- )  exit (125): where a compiled program ends up if
\ it reaches a division the compiler has no code for (100-cc-expr.fth).
: cc-emit-exit-125
  x{ b8 } [lit] 1 cc-emit-4le                     \ mov eax, 1  (exit)
  x{ bb } [lit] 125 cc-emit-4le                   \ mov ebx, 125
  x{ cd 80 } ;                                    \ int 0x80

\ cc-emit-rep-count ( n -- )  ecx := n, the byte count of the rep movsb or
\ rep stosb that follows.  Those write through edi, and the destination is
\ in eax, so it moves over first.
: cc-emit-rep-count
  x{ 89 c7 }                                      \ mov edi, eax
  x{ b9 } cc-emit-4le ;                           \ mov ecx, imm32
```

</details>

</details>
