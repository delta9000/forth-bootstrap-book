# A cell on a 32-bit machine

How many times do you need to type `21` to add it to itself? In
`21 dup +`, once. A **word** is an operation you can name. The word
`dup` copies the top number on the data stack and `+` adds the top two
numbers. Read the stack from left to right, newest value at the right.

| After | Data stack | What changed |
|---|---|---|
| `21` | `21` | Push one number |
| `dup` | `21 21` | Keep two copies |
| `+` | `42` | Replace both by their sum |

Each stack item is a **cell** of eight bytes. The general-purpose
registers, where the processor does its work, hold four bytes each on i386.
What stops `dup` from losing half the number?

## One value in two places

**Every word that leaves a value on top must supply both halves.**
The low 32 bits are in `eax`, the high 32 in `edx`. The pair is written
`edx:eax`.
The register `esi` points to the next cell down, if there is one.
Square brackets mean memory at an address, so `[esi]` holds that
cell's low half and `[esi+4]` its high half. Each half is little-endian,
with its least significant byte first.

Let `S` stand for the value of `esi` just after reading `21`.
Here is the same calculation one level down. The halves are decimal.

| After | `edx:eax` | `esi` | Second cell, low then high |
|---|---|---|---|
| `21` | `0:21` | `S` | none |
| `dup` | `0:21` | `S − 8` | `21 0` |
| `+` | `0:42` | `S` | none |

The helper `dpush` in `seed/000-seed.hex0` makes the copy. Each pair
of hexadecimal digits in the left column is one byte. Hexadecimal is
base 16, with `A` through `F` standing for 10 through 15. The first
comment on an instruction line gives its assembly spelling. Read
`mov destination, source` as a copy into the destination.

```hex0 chunk=seed-dpush
;; ----- dpush @ 0x183  push TOS onto the data stack in memory
;; edx:eax keeps its value, so this is all of dup; and after it a routine
;; loads a new TOS into edx:eax.  A compiled literal calls it too.
83 EE 08                    ; sub esi, 8
89 06                       ; mov [esi], eax
89 56 04                    ; mov [esi+4], edx
C3                          ; ret

```

Subtracting eight reserves space. The two stores copy both halves
and leave `edx:eax` intact. To push a new number, the seed calls this
same helper, then replaces `edx:eax` with the number. When the stack
starts empty, that first save writes meaningless register contents.
Those bytes never count as a Forth value. The seed checks neither
stack underflow nor overflow.

<details>
<summary>Source for the dictionary entries from dup through swap</summary>

Each entry starts with a header containing its name. For now, skip to
the line with the stack effect. Read `( a -- a a )` as one input and two
copies on return. The word `!` stores a cell, while `c!` stores only the
low byte. Both consume the value and address.

```hex0 chunk=seed-stack
;; ===== The dictionary =====
;; 21 headers, each followed by its word's code, chained in file order.

;; --- dup @ 0x199 --- header
00 00 00 00 00 00 00 00     ; link  = 0 (end of chain)
00                          ; flags = 0
03                          ; nlen  = 3
64 75 70                    ; name  = "dup"
;; ----- dup @ 0x1A6  ( a -- a a )
E8 D8 FF FF FF              ; call dpush (rel32 = 0x183 - 0x1AB)
C2 04 00                    ; ret 4

;; --- drop @ 0x1AE --- header
99 81 04 08 00 00 00 00     ; link  = 0x08048199 (dup)
00                          ; flags = 0
04                          ; nlen  = 4
64 72 6F 70                 ; name  = "drop"
;; ----- drop @ 0x1BC  ( a -- )
;; The second item becomes TOS.  esi points at it, so lodsd pops it half
;; by half.  ! and c! and : end by jumping here.
AD                          ; lodsd                         ; eax = the low half; esi += 4
92                          ; xchg eax, edx                 ; park it in edx
AD                          ; lodsd                         ; eax = the high half; esi += 4
92                          ; xchg eax, edx                 ; eax = low, edx = high
C2 04 00                    ; ret 4

;; --- ! @ 0x1C3 --- header
AE 81 04 08 00 00 00 00     ; link  = 0x080481AE (drop)
00                          ; flags = 0
01                          ; nlen  = 1
21                          ; name  = "!"
;; ----- store @ 0x1CE  ( v addr -- )  store the cell v at addr
;; esi points at v on the data stack: two movsd copy its 8 bytes to
;; [edi] and step esi past it, which pops it.
97                          ; xchg eax, edi                 ; edi = addr
A5                          ; movsd                         ; the low half
A5                          ; movsd                         ; the high half
EB E9                       ; jmp drop (rel8 = 0x1BC - 0x1D3) ; the item under v becomes TOS

;; --- c! @ 0x1D3 --- header
C3 81 04 08 00 00 00 00     ; link  = 0x080481C3 (!)
00                          ; flags = 0
02                          ; nlen  = 2
63 21                       ; name  = "c!"
;; ----- cstore @ 0x1DF  ( b addr -- )  store the lowest byte of b at addr
97                          ; xchg eax, edi                 ; edi = addr
AD                          ; lodsd                         ; pop b's low half
AA                          ; stosb                         ; store its lowest byte, one byte only
AD                          ; lodsd                         ; pop b's high half, unused
EB D7                       ; jmp drop (rel8 = 0x1BC - 0x1E5) ; the item under b becomes TOS

;; --- swap @ 0x1E5 --- header
D3 81 04 08 00 00 00 00     ; link  = 0x080481D3 (c!)
00                          ; flags = 0
04                          ; nlen  = 4
73 77 61 70                 ; name  = "swap"
;; ----- swap @ 0x1F3  ( a b -- b a )
87 06                       ; xchg eax, [esi]
87 56 04                    ; xchg edx, [esi+4]
C2 04 00                    ; ret 4

```

</details>

### A test that a half-width copy would fail

In `21 dup +` all the high halves were zero. Try a value that makes the
low half wrap from its maximum back to zero. The word `/` divides the
second number from the top by the top one, dropping any remainder.
Predict the exit status of this whole file. The last six numbers and
`syscall6` ask the kernel to use the result as the status.

```forth example=seed status=3
4294967295 1 + dup + 4294967296 + 4294967296 /
0 0 0 0 0 1 syscall6
```

<details>
<summary>Hint and calculation</summary>

Let `B` be 2 to the power 32. Its decimal value is `4294967296`. What
does the first addition put in `edx`?

Adding one to `B − 1` produces `1:0`. The processor sets a carry when
the low half wraps. `adc` includes that carry in the high sum. Now
`dup +` gives `2 × B`, the next addition gives `3 × B` and unsigned
division by `B` gives 3. If `dup` alone lost the high half of the saved
copy, only `2 × B` would remain before division. The status would be 2.

</details>

<details>
<summary>Source for arithmetic and bit operations</summary>

Addition and multiplication keep the low 64 bits. Division drops the
remainder and requires a nonzero divisor. For a divisor at least
`4294967296`, the dividend's high half is smaller than the divisor.
The loop starts with that half as the remainder and brings in the bits
of the low half, most significant first. Doubling a remainder and
adding one bit gives less than twice the divisor, so one subtraction at
most restores the bound. That decision supplies one quotient bit per step.

`0=` considers both halves. It produces a cell of all ones for zero
and a cell of all zeros for any other input. `nand` works a bit at a
time, returning a zero bit wherever both input bits are one and a one
bit everywhere else.

```hex0 chunk=seed-arithmetic
;; --- + @ 0x255 --- header
41 82 04 08 00 00 00 00     ; link  = 0x08048241 (c@)
00                          ; flags = 0
01                          ; nlen  = 1
2B                          ; name  = "+"
;; ----- plus @ 0x260  ( a b -- a+b )  modulo 2^64
03 06                       ; add eax, [esi]
13 56 04                    ; adc edx, [esi+4]              ; with the carry out of the low halves
83 C6 08                    ; add esi, 8
C2 04 00                    ; ret 4

;; --- * @ 0x26B --- header
55 82 04 08 00 00 00 00     ; link  = 0x08048255 (+)
00                          ; flags = 0
01                          ; nlen  = 1
2A                          ; name  = "*"
;; ----- star @ 0x276  ( a b -- a*b )  the low 64 bits of the product
;; With a = aH:aL in memory and b = bH:bL in edx:eax, the low half of the
;; result is the low word of aL*bL, and the high half is the high word of
;; aL*bL plus the low words of aL*bH and aH*bL.  aH*bH lies above bit 64.
8B 0E                       ; mov ecx, [esi]                ; aL
0F AF D1                    ; imul edx, ecx                 ; edx = bH * aL
8B 5E 04                    ; mov ebx, [esi+4]              ; aH
0F AF D8                    ; imul ebx, eax                 ; ebx = aH * bL
01 D3                       ; add ebx, edx                  ; the two cross products
F7 E1                       ; mul ecx                       ; edx:eax = bL * aL, 64 bits
01 DA                       ; add edx, ebx
83 C6 08                    ; add esi, 8
C2 04 00                    ; ret 4

;; --- / @ 0x28D --- header
6B 82 04 08 00 00 00 00     ; link  = 0x0804826B (*)
00                          ; flags = 0
01                          ; nlen  = 1
2F                          ; name  = "/"
;; ----- slash @ 0x298  ( a b -- q )  unsigned 64-bit a / b, truncated
;; The dividend a = aH:aL is in memory and the divisor b in edx:eax.
;; Dividing by 0 faults in the div instruction below.
;;
;; A divisor below 2^32 is the common case, and two div instructions do
;; it, as in long division with 32-bit digits: aH / b gives the quotient's
;; high half, and its remainder is the high part of the second dividend.
89 C1                       ; mov ecx, eax                  ; ecx = the divisor's low half
85 D2                       ; test edx, edx
75 12                       ; jnz .wide (rel8 = 0x2B0 - 0x29E) ; the divisor is 2^32 or more
8B 46 04                    ; mov eax, [esi+4]              ; edx:eax = 0:aH
F7 F1                       ; div ecx                       ; eax = the quotient's high half, edx = remainder
93                          ; xchg eax, ebx                 ; ebx = the quotient's high half
8B 06                       ; mov eax, [esi]                ; edx:eax = remainder:aL
F7 F1                       ; div ecx                       ; eax = the quotient's low half
;; .done:
89 DA                       ; mov edx, ebx                  ; edx:eax = the quotient
83 C6 08                    ; add esi, 8
C2 04 00                    ; ret 4
;; .wide:
;; A divisor of 2^32 or more: the quotient is below 2^32, so 32 steps of
;; shift and subtract find it.  ebp:ecx is the divisor and edx:ebx the
;; remainder, which starts as aH (less than the divisor).  Each step
;; shifts the remainder left and brings in the next bit of aL from the top
;; of eax, and the quotient's bit enters eax at the bottom.
89 D5                       ; mov ebp, edx                  ; ebp:ecx = the divisor
8B 5E 04                    ; mov ebx, [esi+4]              ; edx:ebx = aH
31 D2                       ; xor edx, edx
8B 06                       ; mov eax, [esi]                ; eax = aL
6A 20                       ; push 32
5F                          ; pop edi                       ; 32 steps
;; .step:
01 C0                       ; add eax, eax                  ; the top bit of eax goes into the carry,
11 DB                       ; adc ebx, ebx                  ;   from there into the remainder,
11 D2                       ; adc edx, edx                  ;   whose top bit goes into the carry
72 0A                       ; jc .subtract (rel8 = 0x2CE - 0x2C4) ; 2^64 or more: above any divisor
39 EA                       ; cmp edx, ebp                  ; compare the high halves, unsigned
72 0B                       ; jb .keep (rel8 = 0x2D3 - 0x2C8)
77 04                       ; ja .subtract (rel8 = 0x2CE - 0x2CA)
39 CB                       ; cmp ebx, ecx                  ; equal: the low halves decide
72 05                       ; jb .keep (rel8 = 0x2D3 - 0x2CE)
;; .subtract:
29 CB                       ; sub ebx, ecx                  ; remainder -= divisor, modulo 2^64
19 EA                       ; sbb edx, ebp
40                          ; inc eax                       ; the quotient's bit is 1
;; .keep:
4F                          ; dec edi
75 E6                       ; jnz .step (rel8 = 0x2BC - 0x2D6)
31 DB                       ; xor ebx, ebx                  ; the quotient's high half is 0
EB CE                       ; jmp .done (rel8 = 0x2A8 - 0x2DA)

;; --- nand @ 0x2DA --- header
8D 82 04 08 00 00 00 00     ; link  = 0x0804828D (/)
00                          ; flags = 0
04                          ; nlen  = 4
6E 61 6E 64                 ; name  = "nand"
;; ----- nand @ 0x2E8  ( a b -- ~(a&b) )
23 06                       ; and eax, [esi]
23 56 04                    ; and edx, [esi+4]
F7 D0                       ; not eax
F7 D2                       ; not edx
83 C6 08                    ; add esi, 8
C2 04 00                    ; ret 4

;; --- 0= @ 0x2F7 --- header
DA 82 04 08 00 00 00 00     ; link  = 0x080482DA (nand)
00                          ; flags = 0
02                          ; nlen  = 2
30 3D                       ; name  = "0="
;; ----- zero_equal @ 0x303  ( n -- f )  all 64 bits set if n is 0, else 0
09 D0                       ; or eax, edx                   ; 0 only if both halves are 0
83 F8 01                    ; cmp eax, 1                    ; borrows only from 0
19 C0                       ; sbb eax, eax                  ; eax = -1 after a borrow, else 0
99                          ; cdq                           ; edx = eax's sign bit, 32 times
C2 04 00                    ; ret 4

```

</details>

## A return address has a high half too

The processor has a separate stack at `esp`. A `call` saves the address
of the next instruction there, so `ret` can resume the caller.
An i386 address takes four bytes. The library will move return
addresses between the two stacks as ordinary cells. To make that work,
a caller pushes four zero bytes before calling a dictionary word. The
call puts its four-byte return address below them in memory. Together
they form a cell. The word returns via `ret 4`, which takes the address and
discards **four more bytes**. Private helpers like `dpush` can pair a
plain `call` with a plain `ret`.

Suppose a definition uses `>r` to put 21 on this return stack. How
does `>r` get back? Let `A` be the definition's own return address
and `B` the address just after the call to `>r`.

| Moment | Return stack, top at right |
|---|---|
| Upon entering `>r` | `A B` |
| After setting `B` aside in registers | `A` |
| After moving 21 and putting `B` back | `A 21 B` |
| Back in the definition | `A 21` |

The definition must remove the saved 21 with `r>` before its ordinary
return. Otherwise `ret 4` would try to run code at address 21.

<details>
<summary>Source for the return stack and fetching cells and bytes</summary>

Use `@` to read a whole cell from the address on top of the stack.
`c@` reads a single byte there, filling the other seven bytes of its
result with zeros.

```hex0 chunk=seed-return
;; --- >r @ 0x1FB --- header
E5 81 04 08 00 00 00 00     ; link  = 0x080481E5 (swap)
00                          ; flags = 0
02                          ; nlen  = 2
3E 72                       ; name  = ">r"
;; ----- to_r @ 0x207  ( n -- ; R: -- n )  move n to the return stack
;; n goes underneath this word's own return cell, so that the caller finds
;; n on top of the return stack afterwards.
5B                          ; pop ebx                       ; the return address
59                          ; pop ecx                       ; and its high half, 0
52                          ; push edx                      ; n: the high half first,
50                          ; push eax                      ;   so the low half is at the lower address
51                          ; push ecx                      ; the return cell again
53                          ; push ebx
AD                          ; lodsd                         ; drop n from the data stack
92                          ; xchg eax, edx
AD                          ; lodsd
92                          ; xchg eax, edx
C2 04 00                    ; ret 4

;; --- r> @ 0x214 --- header
FB 81 04 08 00 00 00 00     ; link  = 0x080481FB (>r)
00                          ; flags = 0
02                          ; nlen  = 2
72 3E                       ; name  = "r>"
;; ----- r_from @ 0x220  ( -- n ; R: n -- )  take n back from the return stack
;; n is the cell underneath this word's own return cell.
E8 5E FF FF FF              ; call dpush (rel32 = 0x183 - 0x225)
5B                          ; pop ebx                       ; the return address
59                          ; pop ecx                       ; and its high half, 0
58                          ; pop eax                       ; n's low half
5A                          ; pop edx                       ; n's high half
51                          ; push ecx                      ; the return cell again
53                          ; push ebx
C2 04 00                    ; ret 4

;; --- @ @ 0x22E --- header
14 82 04 08 00 00 00 00     ; link  = 0x08048214 (r>)
00                          ; flags = 0
01                          ; nlen  = 1
40                          ; name  = "@"
;; ----- fetch @ 0x239  ( addr -- v )  the cell at addr
8B 50 04                    ; mov edx, [eax+4]              ; the high half first: eax is the address
8B 00                       ; mov eax, [eax]
C2 04 00                    ; ret 4

;; --- c@ @ 0x241 --- header
2E 82 04 08 00 00 00 00     ; link  = 0x0804822E (@)
00                          ; flags = 0
02                          ; nlen  = 2
63 40                       ; name  = "c@"
;; ----- cfetch @ 0x24D  ( addr -- b )  the byte at addr, zero-extended
0F B6 00                    ; movzx eax, byte [eax]         ; reads one byte only
31 D2                       ; xor edx, edx
C2 04 00                    ; ret 4

```

</details>

## Where the stacks come from

The seed uses the 32-bit Executable and Linkable Format (ELF32).
Its headers tell the kernel which
bytes to load and where to begin. A file offset counts bytes from the
start of the file. Add that offset to `0x08048000` to get the address
of the same byte in memory. The prefix `0x` means hexadecimal. Entry bytes
`5B 80 04 08` encode `0x0804805B`, so execution starts at offset
`0x5B`, or 91. The first 84 bytes are headers, followed by seven bytes
that handle a missing file.

<details>
<summary>Source for the file and program headers</summary>

```hex0 chunk=seed-elf
;; ===== ELF32 header (52 bytes) =====

7F 45 4C 46                 ; e_ident[0..3] = magic "\x7fELF"
01                          ; e_ident[EI_CLASS] = ELFCLASS32
01                          ; e_ident[EI_DATA] = ELFDATA2LSB (little-endian)
01                          ; e_ident[EI_VERSION] = EV_CURRENT
00                          ; e_ident[EI_OSABI] = ELFOSABI_NONE (System V)
00                          ; e_ident[EI_ABIVERSION] = 0
00 00 00 00 00 00 00        ; e_ident padding (7 zero bytes)
02 00                       ; e_type = ET_EXEC
03 00                       ; e_machine = EM_386
01 00 00 00                 ; e_version = EV_CURRENT
5B 80 04 08                 ; e_entry = 0x0804805B (_start)
34 00 00 00                 ; e_phoff = 52
00 00 00 00                 ; e_shoff = 0 (no section headers)
00 00 00 00                 ; e_flags = 0
34 00                       ; e_ehsize = 52
20 00                       ; e_phentsize = 32
01 00                       ; e_phnum = 1
00 00                       ; e_shentsize = 0
00 00                       ; e_shnum = 0
00 00                       ; e_shstrndx = 0

;; ===== Program header (32 bytes) =====
;; One segment, readable, writable and executable: the dictionary is code
;; written at run time.  Linux maps p_memsz bytes, the file first and zeros
;; after.  builder-hex0 copies p_filesz bytes into memory it has zeroed and
;; ignores p_memsz.

01 00 00 00                 ; p_type = PT_LOAD
00 00 00 00                 ; p_offset = 0
00 80 04 08                 ; p_vaddr = 0x08048000
00 80 04 08                 ; p_paddr = 0x08048000
A7 04 00 00                 ; p_filesz = 1191 (the whole file)
00 00 00 02                 ; p_memsz = 0x02000000 (32 MiB: the file, the data stack, the sysvar page and the dictionary)
07 00 00 00                 ; p_flags = R|W|X
00 10 00 00                 ; p_align = 0x1000

```

</details>

The kernel supplies `esp`. The seed starts `esi` at `0x08059000`,
with 64 KiB below it for the data stack. The page starting at that
address holds shared variables. The **dictionary**, where names and
code go, can grow upward from the next page at `0x0805A000`. The new
code must be writable while the seed builds it and executable when a
word runs.

Linux maps the full 32 MiB segment. The builder-hex0 kernel copies
only the file's 1,191 bytes into zeroed memory. Its **break**, the
address up to which it saves a process's memory, begins inside the
space reserved for definitions. Growing the break clears the added
region. Doing that late could erase live words. The seed queries
the break and raises it if necessary before creating any definitions.
On builder-hex0 a request to shrink the break would never return.

<details>
<summary>Source for startup and opening the input file</summary>

```hex0 chunk=seed-entry
;; ----- no_file @ 0x54  exit with status 1: no FILE argument, or FILE does not open
;; It prints nothing.  It sits before _start so that both of _start's
;; tests reach it with a short jump.
31 C0                       ; xor eax, eax
40                          ; inc eax                       ; eax = 1: exit
89 C3                       ; mov ebx, eax                  ; status 1
CD 80                       ; int 0x80

;; ----- _start @ 0x5B  the entry point
;; esp points at the kernel's argument block: argc, then the pointers
;; argv[0], argv[1], ..., 4 bytes each.  The registers hold nothing.
;;
;; First the break is raised to the image's end.  builder-hex0 starts it
;; just above the file, inside the dictionary space, and zeroes memory when
;; the break grows; raising it now, while everything above is still zero,
;; costs nothing later.  A request below the current break never returns on
;; builder-hex0, so the current break is asked for and compared first.  On
;; Linux it is already at or above the image's end.
31 DB                       ; xor ebx, ebx                  ; brk(0) returns the current break
6A 2D                       ; push 45
58                          ; pop eax                       ; eax = 45: brk
CD 80                       ; int 0x80
BB 00 80 04 0A              ; mov ebx, 0x0A048000           ; the image's end
39 D8                       ; cmp eax, ebx
73 05                       ; jae .raised (rel8 = 0x70 - 0x6B) ; unsigned: already there
6A 2D                       ; push 45
58                          ; pop eax                       ; brk again, to the image's end
CD 80                       ; int 0x80
;; .raised:
8D 44 24 04                 ; lea eax, [esp+4]              ; the address of the argv[0] pointer
A3 28 90 05 08              ; mov [ARGV], eax               ; a low half: zero-extended
83 3C 24 02                 ; cmp dword [esp], 2            ; argc
72 D5                       ; jb no_file (rel8 = 0x54 - 0x7F) ; no FILE argument
8B 5C 24 08                 ; mov ebx, [esp+8]              ; argv[1]: the path
31 C9                       ; xor ecx, ecx                  ; flags 0: read only
31 D2                       ; xor edx, edx                  ; mode 0
6A 05                       ; push 5
58                          ; pop eax                       ; eax = 5: open
CD 80                       ; int 0x80
85 C0                       ; test eax, eax
78 C4                       ; js no_file (rel8 = 0x54 - 0x90) ; negative: Linux's errno, builder-hex0's -1
A3 20 90 05 08              ; mov [INPUT], eax              ; the descriptor key reads
BE 00 90 05 08              ; mov esi, 0x08059000           ; the data stack is empty
C7 05 10 90 05 08 00 A0 05 08 ; mov dword [HERE], 0x0805A000
C7 05 08 90 05 08 62 84 04 08 ; mov dword [LATEST], 0x08048462 (: header) ; the last header in this file
;; and into the outer loop.

```

</details>

<details>
<summary>How to reconstruct seed/000-seed.hex0 in file order</summary>

These names give the order of the source blocks across the three seed
chapters. The book's tangler replaces each name with the corresponding
block, including comments and blank lines. The source preamble follows.

```hex0 file=seed/000-seed.hex0
<<seed-preamble>>
<<seed-elf>>
<<seed-entry>>
<<seed-dispatch>>
<<seed-numbers>>
<<seed-dpush>>
<<seed-getc>>
<<seed-stack>>
<<seed-return>>
<<seed-arithmetic>>
<<seed-token>>
<<seed-find>>
<<seed-syscall>>
<<seed-defining>>
```

```hex0 chunk=seed-preamble
;; seed/000-seed.hex0 -- the Forth seed for builder-hex0 and Linux/i386.
;;
;; A static ELF32 executable, written by hand as commented hex0.  It is a
;; minimal Forth, specified by seed/SPEC.md:
;;
;;     seed-forth FILE [ARG ...]
;;
;; reads whitespace-separated tokens from FILE, executes or compiles the
;; words they name, and accepts unsigned decimal numbers.  It has 21 words:
;;
;;     dup drop swap >r r>   @ ! c@ c!   + * / nand 0=
;;     key token find   syscall6   state : ;
;;
;; Everything else is Forth text, loaded on top (forth/CONTRACT.md).
;;
;; How to read this file.  Every line with bytes is one ELF field, one
;; dictionary header field or one instruction, and the comment after the
;; first ';' says which, in Intel syntax.  tests/seed/asm-check.py
;; assembles the comments with GNU as and llvm-mc and compares the bytes.
;; A branch carries "(rel8 = TARGET - NEXT)": both are file offsets, and the
;; difference is the displacement in the line's last bytes.  Headings give
;; file offsets too; the address in memory is 0x08048000 plus the offset.
;; Text after a second ';' is explanation.
;;
;; ===== Cells =====
;;
;; A cell is 8 bytes although the processor runs in 32-bit mode: the low
;; half at the lower address, the high half above it.  Arithmetic is on all
;; 64 bits.  An address, a length or a byte is a cell with a high half of 0.
;;
;; ===== Registers =====
;;
;;   edx:eax = the top of the data stack (TOS): eax the low half, edx the
;;             high half
;;   esi     = the data-stack pointer.  [esi] and [esi+4] are the second
;;             item.  A push subtracts 8 (dpush); "lodsd" loads [esi] into
;;             eax and adds 4 to esi, so it pops half a cell
;;   esp     = the return stack, which is the processor's stack
;;   ebx, ecx, edi, ebp = scratch: free inside a routine, and not kept by
;;             any dictionary word or by the kernel
;;
;; The direction flag is clear on entry and never set, so lodsd, stosd,
;; movsd, cmpsb and movsb all move upward.  Nothing is kept below esp: on
;; builder-hex0 a system call writes there.
;;
;; ===== Calls and returns =====
;;
;; The return stack holds cells too.  A dictionary word is called with
;;
;;     push 0          ; the return cell's high half
;;     call WORD       ; its low half: the return address
;;
;; and returns with "ret 4", which takes the low half as the address and
;; discards the high half.  The seed calls key, token and find this way
;; itself, because the library replaces key and find.  Routines that are
;; not dictionary words (dpush, getc) use a plain call and ret.
;;
;; ===== Memory map =====
;;
;;   0x08048000 = the file image: ELF headers, code and the 21 headers
;;   0x08049000 = lowest address of the data stack's 64 KiB
;;   0x08059000 = data-stack base: esi starts here, first push lands at 0x08058FF8
;;   0x08059000 = sysvar page: the address `state` pushes; cells at
;;   STATE +0, LATEST +8, HERE +16, LAST_FOUND +24, INPUT +32, ARGV +40, TIB +48
;;   0x0805A000 = initial HERE: the dictionary grows upward from here
;;   0x0A048000 = image end: 32 MiB above the start; the break is raised to it
;;
;; The six sysvars are cells.  The seed writes only their low halves; the
;; high halves are 0 because the kernel hands the image over zeroed.
;;   STATE       0 interpreting, 1 compiling
;;   LATEST      the newest dictionary header
;;   HERE        the first free dictionary byte
;;   LAST_FOUND  the header find matched last
;;   INPUT       the file descriptor key reads
;;   ARGV        the address of the kernel's argv[0] pointer
;;   TIB         the token buffer, 258 bytes: 256 for the longest token the
;;               fatal message prints, 2 for the "?" and newline after it
;;
;; ===== A dictionary header =====
;;
;;   link   8 bytes: the previous header's address as a cell; 0 ends the chain
;;   flags  1 byte: bit 0 is IMMEDIATE
;;   nlen   1 byte: the length of the name
;;   name   nlen bytes
;; and the word's code follows at once, so its execution token (xt) is the
;; header's address + 10 + nlen.

```

</details>

For the register and memory contracts, see `seed/SPEC.md` sections
2–5. The next question is how [a name in a file](reader.md) selects
the code that obeys them.
