# A cell on a 32-bit machine

How many times do you need to type `21` to add it to itself? In
`21 dup +`, once. The word `dup` copies the top value on the data
stack. Start with an empty stack and put the newest value on the right.

| After | Data stack | What changed |
|---|---|---|
| `21` | `21` | Push one number |
| `dup` | `21 21` | Keep two copies |
| `+` | `42` | Replace both by their sum |

Read the **stack effect** `dup ( a -- a a )` as “take one value and
leave two copies.” The inputs go before `--`, the outputs after it.
Values farther down stay put. The parentheses are notes for us.
Leave them out of a seed program.

Trace `21 9 swap drop`. The word `swap ( a b -- b a )` exchanges the
top two values, giving `9 21`. Then `drop ( a -- )` removes the top
value, leaving `9`. Without `swap`, we'd drop the 9 and keep the 21.

## One value in two places

Each stack item is a **cell** of eight bytes, or 64 bits. The general-purpose
registers, where the processor does its work, hold four bytes each on
i386. How can `dup` copy the whole cell?

**Every word that leaves a value on top must supply both halves.**
The low 32 bits are in `eax`, the high 32 in `edx`. The pair is written
`edx:eax`. The register `esi` holds the **address** of the next cell
down, if there is one. An address is the number of a byte in memory.
Square brackets mean “look in memory here.” So `[esi]` holds that
cell's low half and `[esi+4]` its high half. Each half is
**little-endian**, with its least significant byte first.

Let `S` stand for the value of `esi` just after reading `21`.
Here is the same calculation one level down. The halves are decimal.

| After | `edx:eax` | `esi` | Second cell, low then high |
|---|---|---|---|
| `21` | `0:21` | `S` | none |
| `dup` | `0:21` | `S − 8` | `21 0` |
| `+` | `0:42` | `S` | none |

The helper `dpush` in `seed/000-seed.hex0` copies the top of the stack
(`TOS`). Each pair of hexadecimal digits on the left is one byte.
Hexadecimal is base 16, with `A` through `F` standing for 10 through
15. The comment on the right gives the instruction. Read
`mov destination, source` as a copy into the destination.

```hex0 chunk=seed-dpush
;; ----- dpush @ 0x165  push TOS onto the data stack in memory
;; edx:eax keeps its value, so this is all of dup; and after it a routine
;; loads a new TOS into edx:eax.  A compiled literal calls it too.
83 EE 08                    ; sub esi, 8
89 06                       ; mov [esi], eax
89 56 04                    ; mov [esi+4], edx
C3                          ; ret

```

Subtracting eight reserves space. The two stores copy both halves
and leave `edx:eax` intact. To push a new number, the seed can make
the same copy and then replace `edx:eax` with the number. When the
stack starts empty, that first save writes meaningless register
contents. Those bytes never count as a Forth value. The seed doesn't
check whether a word has enough inputs or the stack has room to grow.

<details>
<summary>Source for the dictionary entries from dup through swap</summary>

Each entry starts with a header containing its name. Look for the
stack effects of `dup`, `drop` and `swap`.

```hex0 chunk=seed-stack
;; ===== The dictionary =====
;; 21 headers, each followed by its word's code, chained in file order.

;; --- dup @ 0x17D --- header
00 00 00 00                 ; link  = 0 (end of chain)
00                          ; flags = 0
03                          ; nlen  = 3
64 75 70                    ; name  = "dup"
;; ----- dup @ 0x186  ( a -- a a )
E8 DA FF FF FF              ; call dpush (rel32 = 0x165 - 0x18B)
C2 04 00                    ; ret 4

;; --- drop @ 0x18E --- header
7D 81 04 08                 ; link  = 0x0804817D (dup)
00                          ; flags = 0
04                          ; nlen  = 4
64 72 6F 70                 ; name  = "drop"
;; ----- drop @ 0x198  ( a -- )
;; The second item becomes TOS.  esi points at it, so lodsd pops it half
;; by half.  !, c!, >r and : end by jumping here.
AD                          ; lodsd                         ; eax = the low half; esi += 4
92                          ; xchg eax, edx                 ; park it in edx
AD                          ; lodsd                         ; eax = the high half; esi += 4
92                          ; xchg eax, edx                 ; eax = low, edx = high
C2 04 00                    ; ret 4

;; --- ! @ 0x19F --- header
8E 81 04 08                 ; link  = 0x0804818E (drop)
00                          ; flags = 0
01                          ; nlen  = 1
21                          ; name  = "!"
;; ----- store @ 0x1A6  ( v addr -- )  store the cell v at addr
;; esi points at v on the data stack: two movsd copy its 8 bytes to
;; [edi] and step esi past it, which pops it.
97                          ; xchg eax, edi                 ; edi = addr
A5                          ; movsd                         ; the low half
A5                          ; movsd                         ; the high half
EB ED                       ; jmp drop (rel8 = 0x198 - 0x1AB) ; the item under v becomes TOS

;; --- c! @ 0x1AB --- header
9F 81 04 08                 ; link  = 0x0804819F (!)
00                          ; flags = 0
02                          ; nlen  = 2
63 21                       ; name  = "c!"
;; ----- cstore @ 0x1B3  ( b addr -- )  store the lowest byte of b at addr
97                          ; xchg eax, edi                 ; edi = addr
AD                          ; lodsd                         ; pop b's low half
AA                          ; stosb                         ; store its lowest byte, one byte only
AD                          ; lodsd                         ; pop b's high half, unused
EB DF                       ; jmp drop (rel8 = 0x198 - 0x1B9) ; the item under b becomes TOS

;; --- swap @ 0x1B9 --- header
AB 81 04 08                 ; link  = 0x080481AB (c!)
00                          ; flags = 0
04                          ; nlen  = 4
73 77 61 70                 ; name  = "swap"
;; ----- swap @ 0x1C3  ( a b -- b a )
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

Call `4294967296` (2³²) `B`. The first addition gives `B`, or
`1:0` in the two registers. The low half wraps and carries one into
the high half. Now `dup +` gives `2 × B`, the next addition gives
`3 × B` and unsigned division by `B` gives **exit status 3**. If
`dup` had saved a zero in place of the high half, the copy would
have been worth zero. The status would be 2.

<details>
<summary>Source for arithmetic and bit operations</summary>

Addition and multiplication keep the low 64 bits. Division drops the
remainder and requires a nonzero divisor. For a divisor at least
`4294967296`, the dividend's high half is smaller than the divisor.
The loop starts with that half as the remainder and brings in the bits
of the low half, most significant first. Doubling a remainder and
adding one bit gives less than twice the divisor, so one subtraction at
most restores the bound. That decision supplies one quotient bit per step.

Could the shift lose a bit? After the first step the seed has read
33 bits of the dividend. After the last it has read 64. The running
remainder never exceeds the part read so far, even just before the
subtraction. Both halves together have enough room.

`0=` considers both halves. It produces a cell of all ones for zero
and a cell of all zeros for any other input. `nand` works a bit at a
time, returning a zero bit wherever both input bits are one and a one
bit everywhere else.

```hex0 chunk=seed-arithmetic
;; --- + @ 0x20F --- header
00 82 04 08                 ; link  = 0x08048200 (c@)
00                          ; flags = 0
01                          ; nlen  = 1
2B                          ; name  = "+"
;; ----- plus @ 0x216  ( a b -- a+b )  modulo 2^64
03 06                       ; add eax, [esi]
13 56 04                    ; adc edx, [esi+4]              ; with the carry out of the low halves
EB 18                       ; jmp star.consume (rel8 = 0x235 - 0x21D)

;; --- * @ 0x21D --- header
0F 82 04 08                 ; link  = 0x0804820F (+)
00                          ; flags = 0
01                          ; nlen  = 1
2A                          ; name  = "*"
;; ----- star @ 0x224  ( a b -- a*b )  the low 64 bits of the product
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
;; .consume:
;; +, *, / and nand all consume the second cell and leave the result on top.
83 C6 08                    ; add esi, 8
C2 04 00                    ; ret 4

;; --- / @ 0x23B --- header
1D 82 04 08                 ; link  = 0x0804821D (*)
00                          ; flags = 0
01                          ; nlen  = 1
2F                          ; name  = "/"
;; ----- slash @ 0x242  ( a b -- q )  unsigned 64-bit a / b, truncated
;; The dividend a = aH:aL is in memory and the divisor b in edx:eax.
;; Dividing by 0 faults in the div instruction below.
;;
;; A divisor below 2^32 is the common case, and two div instructions do
;; it, as in long division with 32-bit digits: aH / b gives the quotient's
;; high half, and its remainder is the high part of the second dividend.
91                          ; xchg eax, ecx                 ; ecx = the divisor's low half
85 D2                       ; test edx, edx
75 0E                       ; jnz .wide (rel8 = 0x255 - 0x247) ; the divisor is 2^32 or more
8B 46 04                    ; mov eax, [esi+4]              ; edx:eax = 0:aH
F7 F1                       ; div ecx                       ; eax = the quotient's high half, edx = remainder
93                          ; xchg eax, ebx                 ; ebx = the quotient's high half
8B 06                       ; mov eax, [esi]                ; edx:eax = remainder:aL
F7 F1                       ; div ecx                       ; eax = the quotient's low half
;; .done:
89 DA                       ; mov edx, ebx                  ; edx:eax = the quotient
EB E0                       ; jmp star.consume (rel8 = 0x235 - 0x255)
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
11 D2                       ; adc edx, edx                  ;   then into its high half
;; After k shifts the partial dividend has at most 32+k bits. Subtraction
;; only reduces it. With k <= 32 the shifted remainder always fits.
39 EA                       ; cmp edx, ebp                  ; compare the high halves, unsigned
72 0B                       ; jb .keep (rel8 = 0x276 - 0x26B)
77 04                       ; ja .subtract (rel8 = 0x271 - 0x26D)
39 CB                       ; cmp ebx, ecx                  ; equal: the low halves decide
72 05                       ; jb .keep (rel8 = 0x276 - 0x271)
;; .subtract:
29 CB                       ; sub ebx, ecx                  ; remainder -= divisor, modulo 2^64
19 EA                       ; sbb edx, ebp
40                          ; inc eax                       ; the quotient's bit is 1
;; .keep:
4F                          ; dec edi
75 E8                       ; jnz .step (rel8 = 0x261 - 0x279)
31 DB                       ; xor ebx, ebx                  ; the quotient's high half is 0
EB D4                       ; jmp .done (rel8 = 0x251 - 0x27D)

;; --- nand @ 0x27D --- header
3B 82 04 08                 ; link  = 0x0804823B (/)
00                          ; flags = 0
04                          ; nlen  = 4
6E 61 6E 64                 ; name  = "nand"
;; ----- nand @ 0x287  ( a b -- ~(a&b) )
23 06                       ; and eax, [esi]
23 56 04                    ; and edx, [esi+4]
F7 D0                       ; not eax
F7 D2                       ; not edx
EB A3                       ; jmp star.consume (rel8 = 0x235 - 0x292)

;; --- 0= @ 0x292 --- header
7D 82 04 08                 ; link  = 0x0804827D (nand)
00                          ; flags = 0
02                          ; nlen  = 2
30 3D                       ; name  = "0="
;; ----- zero_equal @ 0x29A  ( n -- f )  all 64 bits set if n is 0, else 0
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

The word `>r` moves a cell from the data stack to the return stack.
Its partner `r>` moves one back. Suppose a word calls `>r` with 21 on
the data stack. How does `>r` get back past the 21? Let `A` be the
word's own return address and `B` the address just after the call to
`>r`.

| Moment | Return stack, top at right |
|---|---|
| Upon entering `>r` | `A B` |
| After setting `B` aside in registers | `A` |
| After moving 21 and putting `B` back | `A 21 B` |
| Back in the definition | `A 21` |

The caller must remove the saved 21 with `r>` before its ordinary
return. Otherwise `ret 4` would try to run code at address 21.

<details>
<summary>Source for the return stack and fetching cells and bytes</summary>

```hex0 chunk=seed-return
;; --- >r @ 0x1CB --- header
B9 81 04 08                 ; link  = 0x080481B9 (swap)
00                          ; flags = 0
02                          ; nlen  = 2
3E 72                       ; name  = ">r"
;; ----- to_r @ 0x1D3  ( n -- ; R: -- n )  move n to the return stack
;; n goes underneath this word's own return cell, so that the caller finds
;; n on top of the return stack afterwards.
5B                          ; pop ebx                       ; the return address
59                          ; pop ecx                       ; and its high half, 0
52                          ; push edx                      ; n: the high half first,
50                          ; push eax                      ;   so the low half is at the lower address
51                          ; push ecx                      ; the return cell again
53                          ; push ebx
EB BD                       ; jmp drop (rel8 = 0x198 - 0x1DB) ; finish popping n

;; --- r> @ 0x1DB --- header
CB 81 04 08                 ; link  = 0x080481CB (>r)
00                          ; flags = 0
02                          ; nlen  = 2
72 3E                       ; name  = "r>"
;; ----- r_from @ 0x1E3  ( -- n ; R: n -- )  take n back from the return stack
;; n is the cell underneath this word's own return cell.
E8 7D FF FF FF              ; call dpush (rel32 = 0x165 - 0x1E8)
5B                          ; pop ebx                       ; the return address
59                          ; pop ecx                       ; and its high half, 0
58                          ; pop eax                       ; n's low half
5A                          ; pop edx                       ; n's high half
51                          ; push ecx                      ; the return cell again
53                          ; push ebx
C2 04 00                    ; ret 4

;; --- @ @ 0x1F1 --- header
DB 81 04 08                 ; link  = 0x080481DB (r>)
00                          ; flags = 0
01                          ; nlen  = 1
40                          ; name  = "@"
;; ----- fetch @ 0x1F8  ( addr -- v )  the cell at addr
8B 50 04                    ; mov edx, [eax+4]              ; the high half first: eax is the address
8B 00                       ; mov eax, [eax]
C2 04 00                    ; ret 4

;; --- c@ @ 0x200 --- header
F1 81 04 08                 ; link  = 0x080481F1 (@)
00                          ; flags = 0
02                          ; nlen  = 2
63 40                       ; name  = "c@"
;; ----- cfetch @ 0x208  ( addr -- b )  the byte at addr, zero-extended
0F B6 00                    ; movzx eax, byte [eax]         ; reads one byte only
99                          ; cdq                           ; a byte has its sign bit clear in eax
C2 04 00                    ; ret 4

```

</details>

## Where the stacks come from

The kernel loads the seed at address `0x08048000` (the prefix `0x`
means hexadecimal). Add a byte's offset from the start of the file
to this address to find the same byte in memory. The file's 1,020
bytes include 84 for two ELF headers that tell the kernel how to
load it, 183 for the names and other dictionary information, and
753 for instructions.

<details>
<summary>Finding the first instruction in the file and program headers</summary>

The seed uses the 32-bit Executable and Linkable Format (ELF32).
Entry bytes `5B 80 04 08` encode `0x0804805B`, so execution starts at
offset `0x5B`, or 91. The first 84 bytes are headers, followed by
seven bytes that handle a missing file.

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
FC 03 00 00                 ; p_filesz = 1020 (the whole file)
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

<details>
<summary>Reserving memory on builder-hex0 and opening the input file</summary>

Linux maps the full 32 MiB segment. The builder-hex0 kernel copies
only the file's 1,020 bytes into zeroed memory. Its **break**, the
address up to which it saves a process's memory, begins inside the
space reserved for definitions. Growing the break clears the added
region. Doing that late could erase live words. The seed queries
the break and raises it if necessary before creating any definitions.
On builder-hex0 a request to shrink the break would never return.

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
6A 05                       ; push 5
58                          ; pop eax                       ; eax = 5: open
99                          ; cdq                           ; edx = 0: mode
CD 80                       ; int 0x80
85 C0                       ; test eax, eax
78 C5                       ; js no_file (rel8 = 0x54 - 0x8F) ; negative: Linux's errno, builder-hex0's -1
BE 00 90 05 08              ; mov esi, STATE                ; the data stack is empty
89 46 20                    ; mov [esi+32], eax             ; INPUT = the descriptor key reads
C7 46 10 00 A0 05 08        ; mov dword [esi+16], 0x0805A000 ; initial HERE
C7 05 08 90 05 08 C4 83 04 08 ; mov dword [LATEST], 0x080483C4 (: header) ; the last header in this file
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
;;   link   4 bytes: an i386 pointer to the previous header; 0 ends the chain
;;   flags  1 byte: bit 0 is IMMEDIATE
;;   nlen   1 byte: the length of the name
;;   name   nlen bytes
;; and the word's code follows at once, so its execution token (xt) is the
;; header's address + 6 + nlen.  Each link is an i386 pointer.

```

</details>

## Keep a value in memory

The word `state` gives us the address of the shared page. The seed
leaves room for experiments starting 400 bytes into that page
(`seed/SPEC.md` section 3.3). Use `state 400 +` to get a free address.
Call it `A` on paper.

| Word | Stack effect | What happens in memory |
|---|---|---|
| `!` (store) | `( value addr -- )` | Write all eight bytes at the address |
| `@` (fetch) | `( addr -- value )` | Read all eight bytes there |

What remains on the data stack after the first line?

```forth example=seed status=42
21 state 400 + !
state 400 + @ dup +
0 0 0 0 0 1 syscall6
```

The first line builds `21 A`. The store consumes both, leaving an
empty stack. The second line computes `A` again. The fetch replaces
the address with `21`, so `dup +` gives 42 and the file exits with
that status. The order before `!` matters. The **address goes on top**.

For a single byte, `c!` stores only the low byte and `c@` reads one
byte into a cell, filling the rest with zeros. Next we'll see how
the seed turns [the bytes of a name](reader.md) into a code address.
