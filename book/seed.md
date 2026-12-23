# A cell on a 32-bit machine

We can replace the second `21` in `21 21 +` with `dup`, a word that
copies the top of the data stack. Start empty, with the top at the right.

| After | Data stack | What changed |
|---|---|---|
| `21` | `21` | Push one number |
| `dup` | `21 21` | Keep two copies |
| `+` | `42` | Replace both by their sum |

Read the **stack effect** `dup ( a -- a a )` as “take one value
and leave two copies.” Inputs go before `--` and outputs after it.
Values farther down stay put. Leave these notes out of seed programs.

Try `21 9 swap drop` on paper. The word `swap ( a b -- b a )`
exchanges the top two values, giving `9 21`. Then `drop ( a -- )`
removes the 21, leaving `9`.

## One value in two places

Each stack item is a **cell** of eight bytes, or 64 bits. The seed
keeps the top cell in two 32-bit registers inside the i386 processor.
We write the pair as `edx:eax`, high half first.

The next cell down lives in memory. The register `esi` holds its
**address**, the number of its first byte. Brackets mean “look in
memory here.” The low half sits at `[esi]`, the high half at
`[esi+4]`. The bytes run from least to most significant, an order
called **little-endian**.

Trace `21 dup +` again. The halves are decimal and `S` stands for
`esi` just after the seed reads `21`.

| After | `edx:eax` | `esi` | Second cell, low then high |
|---|---|---|---|
| `21` | `0:21` | `S` | none |
| `dup` | `0:21` | `S − 8` | `21 0` |
| `+` | `0:42` | `S` | none |

**A copy needs both halves.** Here is the helper `dpush` that
`dup` calls in `seed/000-seed.hex0`. Each pair of hexadecimal digits
on the left is one byte. In base 16, `A` through `F` stand for 10
through 15. On the right, `TOS` means top of stack and
`mov destination, source` copies into the destination.

```hex0 chunk=seed-dpush
;; ----- dpush @ 0x150  push TOS onto the data stack in memory
;; edx:eax keeps its value, so this is all of dup; and after it a routine
;; loads a new TOS into edx:eax.  A compiled literal calls it too.
83 EE 08                    ; sub esi, 8
89 06                       ; mov [esi], eax
89 56 04                    ; mov [esi+4], edx
C3                          ; ret

```

Subtracting eight from `esi` makes room. Two stores save the cell
and leave `edx:eax` intact. A compiled number calls the same
helper before loading its own two halves. On an empty stack the
saved bytes have no meaning. The seed never checks stack bounds.

<details>
<summary>Source for dup, stores, swap and drop</summary>

```hex0 chunk=seed-stack
;; ===== The dictionary =====
;; 21 headers, each followed by its word's code, chained in file order.

;; --- dup @ 0x159 --- header
00 00 00 00                 ; link  = 0 (end of chain)
00                          ; flags = 0
03                          ; nlen  = 3
64 75 70                    ; name  = "dup"
;; ----- dup @ 0x162  ( a -- a a )
E8 E9 FF FF FF              ; call dpush (rel32 = 0x150 - 0x167)
EB 6C                       ; jmp drop.return (rel8 = 0x1D5 - 0x169)

;; --- ! @ 0x169 --- header
59 81 04 08                 ; link  = 0x08048159 (dup)
00                          ; flags = 0
01                          ; nlen  = 1
21                          ; name  = "!"
;; ----- store @ 0x170  ( v addr -- )  store the cell v at addr
;; esi points at v on the data stack: two movsd copy its 8 bytes to
;; [edi] and step esi past it, which pops it.
97                          ; xchg eax, edi                 ; edi = addr
A5                          ; movsd                         ; the low half
A5                          ; movsd                         ; the high half
EB 5C                       ; jmp drop (rel8 = 0x1D1 - 0x175) ; the item under v becomes TOS

;; --- c! @ 0x175 --- header
69 81 04 08                 ; link  = 0x08048169 (!)
00                          ; flags = 0
02                          ; nlen  = 2
63 21                       ; name  = "c!"
;; ----- cstore @ 0x17D  ( b addr -- )  store the lowest byte of b at addr
97                          ; xchg eax, edi                 ; edi = addr
AD                          ; lodsd                         ; pop b's low half
AA                          ; stosb                         ; store its lowest byte, one byte only
AD                          ; lodsd                         ; pop b's high half, unused
EB 4E                       ; jmp drop (rel8 = 0x1D1 - 0x183) ; the item under b becomes TOS

;; --- swap @ 0x183 --- header
75 81 04 08                 ; link  = 0x08048175 (c!)
00                          ; flags = 0
04                          ; nlen  = 4
73 77 61 70                 ; name  = "swap"
;; ----- swap @ 0x18D  ( a b -- b a )
87 06                       ; xchg eax, [esi]
87 56 04                    ; xchg edx, [esi+4]
EB 41                       ; jmp drop.return (rel8 = 0x1D5 - 0x194)

```

Follow the two jumps in `21 dup +`. The word `dup` has its result
in `edx:eax` already. It jumps to `drop.return`, the last instruction
of `drop`. The word `+` writes 42 into the second cell. It jumps to
the **start** of `drop` to load that cell before returning.

```hex0 chunk=seed-drop
;; --- drop @ 0x1C7 --- header
B9 81 04 08                 ; link  = 0x080481B9 (@)
00                          ; flags = 0
04                          ; nlen  = 4
64 72 6F 70                 ; name  = "drop"
;; ----- drop @ 0x1D1  ( a -- )
;; The second item becomes TOS.  esi points at it, so lodsd pops it half
;; by half.  !, c!, >r and : end by jumping here.  Words that already
;; have their result can jump straight to the return.
AD                          ; lodsd                         ; eax = the low half; esi += 4
92                          ; xchg eax, edx                 ; park it in edx
AD                          ; lodsd                         ; eax = the high half; esi += 4
92                          ; xchg eax, edx                 ; eax = low, edx = high
;; .return:
C2 04 00                    ; ret 4

```

</details>

### A test that a half-width copy would fail

In `21 dup +` every high half is zero. Try doubling 2³² instead.
The shell sees only the low eight bits, so how can we make a
missing high half show up in the exit status?

The word `/` divides the second value by the top one, treating
both as unsigned and dropping the remainder. Predict the status.
Then suppose only `dup` goes wrong. It keeps the original intact
but clears the high half of the copy. Every other push still works.
What status would expose the mistake?

```forth example=seed status=3
4294967295 1 + dup + 4294967296 + 4294967296 /
0 0 0 0 0 1 syscall6
```

Call `4294967296` (2³²) `B`. Adding one to `B − 1` carries into
the high half, giving `1:0`. Now `dup +` gives `2 × B`. Adding
another `B` and dividing by `B` gives **exit status 3**. If the
copy has a zero high half, it contributes nothing and we get 2.
Dividing by 2³² brought the high half down where the shell can see it.

<details>
<summary>Source for arithmetic and bit operations</summary>

Addition and multiplication keep the low 64 bits. Division requires
a nonzero divisor. The test above takes the `.wide` path in `slash`,
which computes one quotient bit per step. Try the subtraction. If
it needs a borrow, the divisor was too large. Restore the remainder
and leave a zero bit in the quotient. Otherwise keep the difference
and a one bit. The `inc` instruction leaves the borrow flag alone,
so the branch can still test it.

```hex0 chunk=seed-arithmetic
;; --- + @ 0x1D8 --- header
C7 81 04 08                 ; link  = 0x080481C7 (drop)
00                          ; flags = 0
01                          ; nlen  = 1
2B                          ; name  = "+"
;; ----- plus @ 0x1DF  ( a b -- a+b )  modulo 2^64
01 06                       ; add [esi], eax                ; put the result in the second cell
11 56 04                    ; adc [esi+4], edx              ; carry from the low halves
EB EB                       ; jmp drop (rel8 = 0x1D1 - 0x1E6)   ; load the sum and pop the cell

;; --- * @ 0x1E6 --- header
D8 81 04 08                 ; link  = 0x080481D8 (+)
00                          ; flags = 0
01                          ; nlen  = 1
2A                          ; name  = "*"
;; ----- star @ 0x1ED  ( a b -- a*b )  the low 64 bits of the product
;; With a = aH:aL in memory and b = bH:bL in edx:eax, the low half of the
;; result is the low word of aL*bL, and the high half is the high word of
;; aL*bL plus the low words of aL*bH and aH*bL.  aH*bH lies above bit 64.
91                          ; xchg eax, ecx                 ; ecx = bL
AD                          ; lodsd
93                          ; xchg eax, ebx                 ; ebx = aL
AD                          ; lodsd                         ; eax = aH
0F AF C1                    ; imul eax, ecx                 ; aH * bL
0F AF D3                    ; imul edx, ebx                 ; bH * aL
01 D0                       ; add eax, edx                  ; sum of the cross products
91                          ; xchg eax, ecx                 ; save the sum and recover bL
F7 E3                       ; mul ebx                       ; edx:eax = bL * aL
01 CA                       ; add edx, ecx                  ; include the cross products in the high half
EB D5                       ; jmp drop.return (rel8 = 0x1D5 - 0x200)

;; --- / @ 0x200 --- header
E6 81 04 08                 ; link  = 0x080481E6 (*)
00                          ; flags = 0
01                          ; nlen  = 1
2F                          ; name  = "/"
;; ----- slash @ 0x207  ( a b -- q )  unsigned 64-bit a / b, truncated
;; The dividend a = aH:aL is in memory and the divisor b in edx:eax.
;; Dividing by 0 faults in the div instruction below.
;;
;; A divisor below 2^32 is the common case, and two div instructions do
;; it, as in long division with 32-bit digits: aH / b gives the quotient's
;; high half, and its remainder is the high part of the second dividend.
91                          ; xchg eax, ecx                 ; edx:ecx = divisor
AD                          ; lodsd
93                          ; xchg eax, ebx                 ; ebx = aL
AD                          ; lodsd                         ; eax = aH
85 D2                       ; test edx, edx
75 09                       ; jnz .wide (rel8 = 0x218 - 0x20F)  ; the divisor is at least 2^32
F7 F1                       ; div ecx                       ; eax = high quotient, edx = remainder
93                          ; xchg eax, ebx                 ; save high quotient and recover aL
F7 F1                       ; div ecx                       ; remainder:aL divided by b
89 DA                       ; mov edx, ebx                  ; edx:eax = quotient
EB BD                       ; jmp drop.return (rel8 = 0x1D5 - 0x218)
;; .wide:
;; The high half aH is smaller than the divisor. Start the remainder
;; there. Bring in the 32 bits of aL from the top of eax, one per step.
;; The quotient fits in 32 bits and enters eax at the bottom.
93                          ; xchg eax, ebx                 ; eax = aL, ebx = aH
31 FF                       ; xor edi, edi                  ; edi:ebx = remainder
6A 20                       ; push 32
5D                          ; pop ebp
;; .step:
01 C0                       ; add eax, eax                  ; next bit into carry, low bit now zero
11 DB                       ; adc ebx, ebx                  ; shift the bit into the remainder
11 FF                       ; adc edi, edi
;; After k shifts we have read 32+k bits. Even before subtraction the
;; remainder cannot exceed that prefix of the dividend, so it fits.
29 CB                       ; sub ebx, ecx                  ; try subtracting the divisor
19 D7                       ; sbb edi, edx
40                          ; inc eax                       ; set quotient bit to 1 without changing carry
73 05                       ; jnc .keep (rel8 = 0x230 - 0x22B)  ; no borrow: the divisor fit
48                          ; dec eax                       ; borrow: undo the bit and the subtraction
01 CB                       ; add ebx, ecx
11 D7                       ; adc edi, edx
;; .keep:
4D                          ; dec ebp
75 EB                       ; jnz .step (rel8 = 0x21E - 0x233)
31 D2                       ; xor edx, edx                  ; the quotient's high half is 0
EB 9E                       ; jmp drop.return (rel8 = 0x1D5 - 0x237)

;; --- nand @ 0x237 --- header
00 82 04 08                 ; link  = 0x08048200 (/)
00                          ; flags = 0
04                          ; nlen  = 4
6E 61 6E 64                 ; name  = "nand"
;; ----- nand @ 0x241  ( a b -- ~(a&b) )
21 06                       ; and [esi], eax
21 56 04                    ; and [esi+4], edx
F7 16                       ; not dword [esi]
F7 56 04                    ; not dword [esi+4]
EB 84                       ; jmp drop (rel8 = 0x1D1 - 0x24D)   ; load the result as in +

;; --- 0= @ 0x24D --- header
37 82 04 08                 ; link  = 0x08048237 (nand)
00                          ; flags = 0
02                          ; nlen  = 2
30 3D                       ; name  = "0="
;; ----- zero_equal @ 0x255  ( n -- f )  all 64 bits set if n is 0, else 0
09 D0                       ; or eax, edx                   ; 0 only if both halves are 0
83 F8 01                    ; cmp eax, 1                    ; borrows only from 0
19 C0                       ; sbb eax, eax                  ; eax = -1 after a borrow, else 0
EB 0B                       ; jmp cfetch.extend (rel8 = 0x269 - 0x25E)

```

</details>

## A return address has a high half too

When `dup` calls `dpush`, the processor saves the address of the
instruction after the `call` on a separate **return stack** at
`esp`. The helper's `ret` takes that address off the stack and
resumes `dup` there.

Forth moves return addresses between stacks as whole cells. Before
calling a Forth word, the caller pushes four zero bytes. The `call`
adds the four-byte return address, completing the cell. The word's
`ret 4` takes that address and discards **four more bytes**, the
zero high half. So `ret 4` consumes exactly one cell.

The word `>r` moves a cell from the data stack to the return stack.
`r>` moves one back. Suppose our word starts with 21 on the data
stack, runs `>r r>` and returns. Let `R` be the address where our
caller resumes. Each inner call saves a temporary address inside
our word, `T` after the call to `>r` and `U` after the call to `r>`.

Read each row with the top of each stack on the right. The bold
cell is the value we're saving. A dash means no cells from this
trace. Before each return, predict which instruction runs next.

<div class="stack-trace">

| After | Data stack | Return stack |
|---|---|---|
| Our word starts | **`21`** | `R` |
| The call to `>r` saves `T` | **`21`** | `R` `T` |
| `>r` moves 21 under `T` | — | `R` **`21`** `T` |
| `>r` returns to `T` | — | `R` **`21`** |
| The call to `r>` saves `U` | — | `R` **`21`** `U` |
| `r>` takes 21 from under `U` | **`21`** | `R` `U` |
| `r>` returns to `U` | **`21`** | `R` |
| Our word returns to `R` | **`21`** | — |

</div>

Both words briefly set their own return address aside in registers
and put it back on top. That leaves `R` untouched. Skip `r>` and
our word's final `ret 4` tries to run code at address 21.

<details>
<summary>Source for the return stack and fetching cells and bytes</summary>

```hex0 chunk=seed-return
;; --- >r @ 0x194 --- header
83 81 04 08                 ; link  = 0x08048183 (swap)
00                          ; flags = 0
02                          ; nlen  = 2
3E 72                       ; name  = ">r"
;; ----- to_r @ 0x19C  ( n -- ; R: -- n )  move n to the return stack
;; n goes underneath this word's own return cell, so that the caller finds
;; n on top of the return stack afterwards.
5B                          ; pop ebx                       ; the return address
59                          ; pop ecx                       ; and its high half, 0
52                          ; push edx                      ; n: the high half first,
50                          ; push eax                      ;   so the low half is at the lower address
51                          ; push ecx                      ; the return cell again
53                          ; push ebx
EB 2D                       ; jmp drop (rel8 = 0x1D1 - 0x1A4) ; finish popping n

;; --- r> @ 0x1A4 --- header
94 81 04 08                 ; link  = 0x08048194 (>r)
00                          ; flags = 0
02                          ; nlen  = 2
72 3E                       ; name  = "r>"
;; ----- r_from @ 0x1AC  ( -- n ; R: n -- )  take n back from the return stack
;; n is the cell underneath this word's own return cell.
E8 9F FF FF FF              ; call dpush (rel32 = 0x150 - 0x1B1)
5B                          ; pop ebx                       ; the return address
59                          ; pop ecx                       ; and its high half, 0
58                          ; pop eax                       ; n's low half
5A                          ; pop edx                       ; n's high half
51                          ; push ecx                      ; the return cell again
53                          ; push ebx
EB 1C                       ; jmp drop.return (rel8 = 0x1D5 - 0x1B9)

;; --- @ @ 0x1B9 --- header
A4 81 04 08                 ; link  = 0x080481A4 (r>)
00                          ; flags = 0
01                          ; nlen  = 1
40                          ; name  = "@"
;; ----- fetch @ 0x1C0  ( addr -- v )  the cell at addr
8B 50 04                    ; mov edx, [eax+4]              ; the high half first: eax is the address
8B 00                       ; mov eax, [eax]
EB 0E                       ; jmp drop.return (rel8 = 0x1D5 - 0x1C7)

```

```hex0 chunk=seed-byte
;; --- c@ @ 0x25E --- header
4D 82 04 08                 ; link  = 0x0804824D (0=)
00                          ; flags = 0
02                          ; nlen  = 2
63 40                       ; name  = "c@"
;; ----- cfetch @ 0x266  ( addr -- b )  the byte at addr, zero-extended
0F B6 00                    ; movzx eax, byte [eax]         ; reads one byte only
;; .extend:
99                          ; cdq                           ; sign-extend eax into edx:eax
C2 04 00                    ; ret 4

```

</details>

## Where the stacks come from

The kernel loads the seed at `0x08048000` (`0x` means hexadecimal).
Add a byte's offset from the start of the file to get its address.
The seed's 950 bytes include 84 for the executable headers, 183
for the dictionary headers and 683 for instructions.

The kernel supplies `esp`. The seed sets `esi` to `0x08059000` with
64 KiB below it for the data stack.

<details>
<summary>Finding the first instruction in the file and program headers</summary>

The two ELF32 headers occupy 84 bytes. The entry address
`54 80 04 08` reads as `0x08048054`. Subtract the load address
and you get `0x54`, or 84. The first instruction follows the
headers immediately.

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
54 80 04 08                 ; e_entry = 0x08048054 (_start)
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
B6 03 00 00                 ; p_filesz = 950 (the whole file)
00 00 00 02                 ; p_memsz = 0x02000000 (32 MiB: the file, the data stack, the sysvar page and the dictionary)
07 00 00 00                 ; p_flags = R|W|X
00 10 00 00                 ; p_align = 0x1000

```

</details>

The page at `0x08059000` holds shared variables. The **dictionary**
holds names and code. The seed adds new words starting at the next
page, `0x0805A000`. It needs to write the code there and then run it.

<details>
<summary>Reserving memory on builder-hex0 and opening the input file</summary>

On builder-hex0, growing the process's memory clears the new region.
The seed reserves space before writing any definitions there.

```hex0 chunk=seed-entry
;; ----- _start @ 0x54  the entry point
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
50                          ; push eax                      ; keep the call number across brk
CD 80                       ; int 0x80
BB 00 80 04 0A              ; mov ebx, 0x0A048000           ; the image's end
39 D8                       ; cmp eax, ebx
58                          ; pop eax                       ; restore 45 without changing the comparison
73 02                       ; jae .raised (rel8 = 0x68 - 0x66) ; unsigned: already there
CD 80                       ; int 0x80
;; .raised:
59                          ; pop ecx                       ; argc
89 25 28 90 05 08           ; mov [ARGV], esp               ; esp now points at the argv[0] slot
51                          ; push ecx                      ; put the argument block back
83 F9 02                    ; cmp ecx, 2
72 5E                       ; jb interpret.no_file (rel8 = 0xD3 - 0x75) ; no FILE argument
8B 5C 24 08                 ; mov ebx, [esp+8]              ; argv[1]: the path
31 C9                       ; xor ecx, ecx                  ; flags 0: read only
6A 05                       ; push 5
58                          ; pop eax                       ; eax = 5: open
99                          ; cdq                           ; edx = 0: mode
CD 80                       ; int 0x80
85 C0                       ; test eax, eax
78 4E                       ; js interpret.no_file (rel8 = 0xD3 - 0x85) ; negative: Linux's errno, builder-hex0's -1
BE 00 90 05 08              ; mov esi, STATE                ; the data stack is empty
C7 46 08 83 83 04 08        ; mov dword [esi+8], 0x08048383 (: header) ; LATEST
89 46 20                    ; mov [esi+32], eax             ; INPUT = the descriptor key reads
C7 46 10 00 A0 05 08        ; mov dword [esi+16], 0x0805A000 ; initial HERE
;; and into the outer loop.

```

</details>

<details>
<summary>How to reconstruct seed/000-seed.hex0 in file order</summary>

The book's tangler replaces each name with its source block,
including comments and blank lines.

```hex0 file=seed/000-seed.hex0
<<seed-preamble>>
<<seed-elf>>
<<seed-entry>>
<<seed-dispatch>>
<<seed-numbers>>
<<seed-dpush>>
<<seed-stack>>
<<seed-return>>
<<seed-drop>>
<<seed-arithmetic>>
<<seed-byte>>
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
;; itself, because the library replaces key and find.  The one private
;; helper, dpush, uses a plain call and ret.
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

The word `state` gives us the address of the shared page. We can
store 21 at `state 400 +`, an address the seed leaves free for
tests (`seed/SPEC.md` section 3.3). Call it `A`.

| Word | Stack effect | What happens in memory |
|---|---|---|
| `!` (store) | `( value addr -- )` | Write all eight bytes at the address |
| `@` (fetch) | `( addr -- value )` | Read all eight bytes there |

Predict the stack after the first line.

```forth example=seed status=42
21 state 400 + !
state 400 + @ dup +
0 0 0 0 0 1 syscall6
```

Before `!` the stack holds `21 A`, **address on top**. The store
takes both, leaving the stack empty. The second line computes `A`
again. The fetch replaces it with `21`, so `dup +` gives 42 and
the file exits with that status.

For one byte, `c!` stores the low byte and `c@` reads a byte,
filling the rest of the cell with zeros.

We can now trace the copy that `dup` makes. How does the seed get
from [the three bytes of its name](reader.md) to the code that runs?
