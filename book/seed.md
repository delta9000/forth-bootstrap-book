# A cell on a 32-bit machine

How do you double a number without typing it twice?

In [the first file](start.md#try-the-first-file), replace
everything before the five zeros with `21 dup +`. Keep the
zeros and `1 syscall6`. The word `dup` copies the top value
on the data stack. Start empty and read each row with the top
at the right.

| After | Data stack | What changed |
|---|---|---|
| `21` | `21` | Push one number |
| `dup` | `21 21` | Keep two copies |
| `+` | `42` | Replace both by their sum |

## Give the work a name

Put `dup +` in a word of your own. Save these two lines as
`twice.fth`. The spaces around `:` and `;` matter. Each is a word.

```forth
: twice dup + ;
21 twice 0 0 0 0 0 1 syscall6
```

The colon reads the name `twice`. The words up to the semicolon
say what to do **when we call it**. So `21 twice` follows the three
rows above. What if you replace `21 twice` with `7 twice twice`?
Run `./seed-forth twice.fth` with each version and check `echo $?`.

The first gives 42. In the second, the first call leaves 14
for the next one to double, giving 28.

**Your turn.** Define `triple` using `twice`. Start with
`14 dup` on paper. How can you double just one copy, then
add the other? Try your new word with `14 triple`.

<details>
<summary>Check the definition and the stack</summary>

```forth example=seed status=42
: twice dup + ;
: triple dup twice + ;
14 triple 0 0 0 0 0 1 syscall6
```

Inside `triple`, `dup` gives `14 14`. The call to `twice`
leaves `14 28`. The final `+` gives 42.

</details>

We write the [**stack effect**](words.md) of `twice` as `( n -- 2n )` and
of `dup` as `( a -- a a )`. Inputs go before `--` and outputs after it.
Values farther down stay put. Leave these notes out of seed programs.

The word `swap ( a b -- b a )` exchanges the top two values.
Then `drop ( a -- )` removes the top value. Which number survives
`21 9 swap drop`?

<details>
<summary>Check which number survives</summary>

After `swap` the stack holds `9 21`. The rightmost value goes,
leaving `9`.

</details>

## One value in two places

Could a broken copy still give us 42? Suppose `dup` copies only
the low 32 bits of a 64-bit value and fills the rest with zeros.
All the bits of 21 fit in the low half. To catch that bug we'll
need a number that uses the high half too.

Each stack item is a **cell** of eight bytes, or 64 bits. The seed
keeps the top cell in two 32-bit registers inside the i386 processor.
We write the pair as `edx:eax`, high half first.

The next cell down lives in memory. The register `esi` holds its
**address**, the number of its first byte. Brackets mean “look in
memory here.” The low half sits at `[esi]`, the high half at
`[esi+4]`. The bytes run from least to most significant, an order
called **little-endian**.

Trace `21 dup +` again. The halves are decimal and `S` stands for
`esi` just after the seed reads `21`. Watch what moves when the
registers still say `0:21`.

| After | `edx:eax` | `esi` | Second cell, low then high |
|---|---|---|---|
| `21` | `0:21` | `S` | none |
| `dup` | `0:21` | `S − 8` | `21 0` |
| `+` | `0:42` | `S` | none |

### A test that a half-width copy would fail

The smallest number with a nonzero high half is 2³², or
`4294967296`. Call it `B`. We can make `B` by adding 1 to
`4294967295`. The low half fills with zeros and a 1 carries
into the high half, giving `1:0`.

There's a catch. The shell sees only the low eight bits. Even
if `dup +` loses a whole `B`, those bits stay zero. **Divide by
`B`** to bring the high half down where we can see it. The word
`/` divides the second value by the top one as unsigned numbers
and drops the remainder.

Count in multiples of `B`. What exit status do you predict for
this file? Try again on paper with the faulty `dup`. It keeps
the original `1:0` on top in the registers but saves `0:0`
in memory just below it. Every other push still works.

```forth example=seed status=3
4294967295 1 + dup + 4294967296 + 4294967296 /
0 0 0 0 0 1 syscall6
```

Run the two lines with `./seed-forth` as in
[the first file](start.md#try-the-first-file). Check the exit
status even though the program prints nothing.

<details>
<summary>Compare the two copies and the exit statuses</summary>

| After | Full copy | Faulty copy |
|---|---|---|
| `4294967295 1 +` | `1:0` | `1:0` |
| `dup` | `1:0 1:0` | `0:0 1:0` |
| `+` | `2:0` | `1:0` |
| `4294967296 +` | `3:0` | `2:0` |
| `4294967296 /` | `0:3` | `0:2` |

The seed exits with **3**. Two copies of `B` plus another `B`
make three. Losing the high half of one copy would give **2**.

</details>

### Where the copy goes

Which instruction saves the high half we just tested? Here is
the helper `dpush` that `dup` calls in `seed/000-seed.hex0`.
Each pair of hexadecimal digits on the left is one byte.
In base 16, `A` through `F` stand for 10 through 15.
On the right, `TOS` means top of stack and
`mov destination, source` copies into the destination.

```hex0 chunk=seed-dpush
;; ----- dpush @ 0x14C  push TOS onto the data stack in memory
;; edx:eax keeps its value, so this is all of dup; and after it a routine
;; loads a new TOS into edx:eax.  A compiled literal calls it too.
83 EE 08                    ; sub esi, 8
89 06                       ; mov [esi], eax
89 56 04                    ; mov [esi+4], edx
C3                          ; ret

```

The stack grows toward lower addresses. Subtracting eight from
`esi` makes room for one cell. The store from `edx` saves the
high half at `[esi+4]`. Back in `21 dup +`, the two stores
put 21 at `S − 8` and 0 at `S − 4`. That's the same value we
still have in `edx:eax` as `0:21`.

Now `+` writes the sum into that memory cell. It loads both halves
back into the registers, advancing `esi` by four bytes each time.
That puts `esi` back at `S` and leaves just 42 on the stack.

A compiled number calls `dpush` before loading its own two halves.
On an empty stack the saved bytes have no meaning. The seed never
checks stack bounds.

<details>
<summary>Source for dup, stores, swap and drop</summary>

```hex0 chunk=seed-stack
;; ===== The dictionary =====
;; 21 headers, each followed by its word's code, chained in file order.

00 00 00 00                 ; link  = 0 (end of chain)

;; --- dup @ 0x159 --- header
00                          ; tag   = 0 (full link)
03                          ; nlen  = 3
64 75 70                    ; name  = "dup"
;; ----- dup @ 0x15E  ( a -- a a )
E8 E9 FF FF FF              ; call dpush (rel32 = 0x14C - 0x163)
EB 50                       ; jmp drop.return (rel8 = 0x1B5 - 0x165)

;; --- ! @ 0x165 --- header
18                          ; tag   = 24 (12 back to dup)
01                          ; nlen  = 1
21                          ; name  = "!"
;; ----- store @ 0x168  ( v addr -- )  store the cell v at addr
;; esi points at v on the data stack: two movsd copy its 8 bytes to
;; [edi] and step esi past it, which pops it.
97                          ; xchg eax, edi                 ; edi = addr
A5                          ; movsd                         ; the low half
A5                          ; movsd                         ; the high half
EB 44                       ; jmp drop (rel8 = 0x1B1 - 0x16D) ; the item under v becomes TOS

;; --- c! @ 0x16D --- header
10                          ; tag   = 16 (8 back to !)
02                          ; nlen  = 2
63 21                       ; name  = "c!"
;; ----- cstore @ 0x171  ( b addr -- )  store the lowest byte of b at addr
97                          ; xchg eax, edi                 ; edi = addr
AD                          ; lodsd                         ; pop b's low half
AA                          ; stosb                         ; store its lowest byte, one byte only
AD                          ; lodsd                         ; pop b's high half, unused
EB 3A                       ; jmp drop (rel8 = 0x1B1 - 0x177) ; the item under b becomes TOS

;; --- swap @ 0x177 --- header
14                          ; tag   = 20 (10 back to c!)
04                          ; nlen  = 4
73 77 61 70                 ; name  = "swap"
;; ----- swap @ 0x17D  ( a b -- b a )
87 06                       ; xchg eax, [esi]
87 56 04                    ; xchg edx, [esi+4]
EB 31                       ; jmp drop.return (rel8 = 0x1B5 - 0x184)

```

Follow the two jumps in `21 dup +`. The word `dup` has its result
in `edx:eax` already. It jumps to `drop.return`, the last instruction
of `drop`. The word `+` writes 42 into the second cell. It jumps to
the **start** of `drop` to load that cell before returning.

```hex0 chunk=seed-drop
;; --- drop @ 0x1AB --- header
14                          ; tag   = 20 (10 back to @)
04                          ; nlen  = 4
64 72 6F 70                 ; name  = "drop"
;; ----- drop @ 0x1B1  ( a -- )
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

<details>
<summary>Source for arithmetic and bit operations</summary>

Addition and multiplication keep the low 64 bits. Division requires
a nonzero divisor. The same loop handles every size of divisor.

Think of long division in binary. Bring down the next bit of the
dividend, doubling the remainder and adding that bit. Can we subtract
the divisor? If so, keep the difference and write a 1. If the
subtraction borrows, add the divisor back and write a 0. The shift
that brought down the bit left a space for the answer. After 64
shifts the quotient occupies the dividend's old cell.

```hex0 chunk=seed-arithmetic
;; --- + @ 0x1B8 --- header
1A                          ; tag   = 26 (13 back to drop)
01                          ; nlen  = 1
2B                          ; name  = "+"
;; ----- plus @ 0x1BB  ( a b -- a+b )  modulo 2^64
01 06                       ; add [esi], eax                ; put the result in the second cell
11 56 04                    ; adc [esi+4], edx              ; carry from the low halves
EB EF                       ; jmp drop (rel8 = 0x1B1 - 0x1C2)   ; load the sum and pop the cell

;; --- * @ 0x1C2 --- header
14                          ; tag   = 20 (10 back to +)
01                          ; nlen  = 1
2A                          ; name  = "*"
;; ----- star @ 0x1C5  ( a b -- a*b )  the low 64 bits of the product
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
EB DD                       ; jmp drop.return (rel8 = 0x1B5 - 0x1D8)

;; --- / @ 0x1D8 --- header
2C                          ; tag   = 44 (22 back to *)
01                          ; nlen  = 1
2F                          ; name  = "/"
;; ----- slash @ 0x1DB  ( a b -- q )  unsigned 64-bit a / b, truncated
;; Move one bit at a time from the dividend into the remainder.
;; Each shift frees a low bit in the dividend for the next quotient bit.
;; The remainder before subtraction fits in 64 bits: it cannot exceed
;; the prefix of the dividend read so far.  The divisor stays in edx:eax.
31 DB                       ; xor ebx, ebx
31 FF                       ; xor edi, edi                  ; remainder edi:ebx = 0
6A 40                       ; push 64
59                          ; pop ecx
;; .step:
D1 26                       ; shl dword [esi], 1
D1 56 04                    ; rcl dword [esi+4], 1          ; carry = next dividend bit
11 DB                       ; adc ebx, ebx
11 FF                       ; adc edi, edi                  ; remainder = 2 * remainder + bit
29 C3                       ; sub ebx, eax
19 D7                       ; sbb edi, edx                  ; try subtracting the divisor
73 06                       ; jnc .fits (rel8 = 0x1F7 - 0x1F1)
01 C3                       ; add ebx, eax                  ; borrowed: restore the remainder
11 D7                       ; adc edi, edx                  ; and leave the quotient bit zero
EB 02                       ; jmp .keep (rel8 = 0x1F9 - 0x1F7)
;; .fits:
FF 06                       ; inc dword [esi]               ; set the vacant bit to one
;; .keep:
E2 E7                       ; loop .step (rel8 = 0x1E2 - 0x1FB)
EB B4                       ; jmp drop (rel8 = 0x1B1 - 0x1FD)   ; discard the divisor, pop the quotient

;; --- nand @ 0x1FD --- header
4A                          ; tag   = 74 (37 back to /)
04                          ; nlen  = 4
6E 61 6E 64                 ; name  = "nand"
;; ----- nand @ 0x203  ( a b -- ~(a&b) )
21 06                       ; and [esi], eax
21 56 04                    ; and [esi+4], edx
F7 16                       ; not dword [esi]
F7 56 04                    ; not dword [esi+4]
EB A2                       ; jmp drop (rel8 = 0x1B1 - 0x20F)   ; load the result as in +

;; --- 0= @ 0x20F --- header
24                          ; tag   = 36 (18 back to nand)
02                          ; nlen  = 2
30 3D                       ; name  = "0="
;; ----- zero_equal @ 0x213  ( n -- f )  all 64 bits set if n is 0, else 0
09 D0                       ; or eax, edx                   ; 0 only if both halves are 0
83 F8 01                    ; cmp eax, 1                    ; borrows only from 0
19 C0                       ; sbb eax, eax                  ; eax = -1 after a borrow, else 0
EB 07                       ; jmp cfetch.extend (rel8 = 0x223 - 0x21C)

```

</details>

## A return address has a high half too

When `dup` calls the seed's private helper `dpush`, the processor saves
the address of the instruction after the `call` on a separate
**return stack** at `esp`. This address takes four bytes. The
helper's plain `ret` takes those four bytes off the stack and
resumes `dup` there.

The return stack holds both saved data and return addresses. To
give them the same size, the caller pushes four zero bytes before
calling a Forth word. The `call` adds the four-byte return address,
completing the cell. The word's `ret 4` takes that address and
discards **four more bytes**, the zero high half. So `ret 4`
consumes exactly one cell.

The word `>r` moves a cell from the data stack to the return stack.
`r>` moves one back. Suppose our word starts with 21 on the data
stack, runs `>r r>` and returns. Let `R` be the address where our
caller resumes. Each inner call saves a temporary address inside
our word, `T` after the call to `>r` and `U` after the call to `r>`.

Each word needs its own return address on top of the return stack
when it runs `ret 4`. So `>r` sets `T` aside in registers, pushes
21 and puts `T` back. Its `ret 4` takes `T`, leaving 21 on top.

Read each stack with the top on the right. Bold marks the saved
value. A dash means no cells from this trace. Stop when the call
to `r>` saves `U`. How can `r>` reach 21 and still return to `U`?
Sketch both stacks just before its `ret 4`. On screen you can
choose **Step through** and pause at the fifth row.

<div class="stack-trace">

| After | Data stack | Return stack |
|---|---|---|
| Our word starts | **`21`** | `R` |
| The call to `>r` saves `T` | **`21`** | `R` `T` |
| `>r` moves 21 under `T` | — | `R` **`21`** `T` |
| `>r` returns to `T` | — | `R` **`21`** |
| The call to `r>` saves `U` | — | `R` **`21`** `U` |
| Just before `r>` returns | **`21`** | `R` `U` |
| `r>` returns to `U` | **`21`** | `R` |
| Our word returns to `R` | **`21`** | — |

</div>

The word `r>` sets `U` aside, moves 21 to the data stack and puts
`U` back. Its `ret 4` leaves `R` on top. Skip `r>` and our word's
final `ret 4` tries to run code at address 21.

<details>
<summary>Source for the return stack and fetching cells and bytes</summary>

```hex0 chunk=seed-return
;; --- >r @ 0x184 --- header
1A                          ; tag   = 26 (13 back to swap)
02                          ; nlen  = 2
3E 72                       ; name  = ">r"
;; ----- to_r @ 0x188  ( n -- ; R: -- n )  move n to the return stack
;; n goes underneath this word's own return cell, so that the caller finds
;; n on top of the return stack afterwards.
5B                          ; pop ebx                       ; the return address
59                          ; pop ecx                       ; and its high half, 0
52                          ; push edx                      ; n: the high half first,
50                          ; push eax                      ;   so the low half is at the lower address
51                          ; push ecx                      ; the return cell again
53                          ; push ebx
EB 21                       ; jmp drop (rel8 = 0x1B1 - 0x190) ; finish popping n

;; --- r> @ 0x190 --- header
18                          ; tag   = 24 (12 back to >r)
02                          ; nlen  = 2
72 3E                       ; name  = "r>"
;; ----- r_from @ 0x194  ( -- n ; R: n -- )  take n back from the return stack
;; n is the cell underneath this word's own return cell.
E8 B3 FF FF FF              ; call dpush (rel32 = 0x14C - 0x199)
5B                          ; pop ebx                       ; the return address
59                          ; pop ecx                       ; and its high half, 0
58                          ; pop eax                       ; n's low half
5A                          ; pop edx                       ; n's high half
51                          ; push ecx                      ; the return cell again
53                          ; push ebx
EB 14                       ; jmp drop.return (rel8 = 0x1B5 - 0x1A1)

;; --- @ @ 0x1A1 --- header
22                          ; tag   = 34 (17 back to r>)
01                          ; nlen  = 1
40                          ; name  = "@"
;; ----- fetch @ 0x1A4  ( addr -- v )  the cell at addr
8B 50 04                    ; mov edx, [eax+4]              ; the high half first: eax is the address
8B 00                       ; mov eax, [eax]
EB 0A                       ; jmp drop.return (rel8 = 0x1B5 - 0x1AB)

```

```hex0 chunk=seed-byte
;; --- c@ @ 0x21C --- header
1A                          ; tag   = 26 (13 back to 0=)
02                          ; nlen  = 2
63 40                       ; name  = "c@"
;; ----- cfetch @ 0x220  ( addr -- b )  the byte at addr, zero-extended
0F B6 00                    ; movzx eax, byte [eax]         ; reads one byte only
;; .extend:
99                          ; cdq                           ; sign-extend eax into edx:eax
C2 04 00                    ; ret 4

```

</details>

## Where the stacks come from

The kernel puts the return stack's address in `esp`. The seed sets
`esi` to `0x08059000` (`0x` means hexadecimal). The data stack
grows down from there, leaving the page at that address free for
shared variables. On the next page, at `0x0805A000`, the seed
starts adding names and code to the **dictionary**.

<details>
<summary>Account for the bytes and find the first instruction</summary>

The kernel loads the seed at `0x08048000`. Add a byte's offset
from the start of the file to get its address. The seed's 854 bytes
include 84 for the executable headers and 667 for instructions.
The other 103 bytes let the seed [look up its 21 words by name](reader.md#follow-the-links).
The data stack has 64 KiB of its own, from `0x08049000` up to
the shared page.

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
56 03 00 00                 ; p_filesz = 854 (the whole file)
00 00 00 02                 ; p_memsz = 0x02000000 (32 MiB: the file, the data stack, the sysvar page and the dictionary)
07 00 00 00                 ; p_flags = R|W|X
00 10 00 00                 ; p_align = 0x1000

```

</details>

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
49                          ; dec ecx                       ; number of arguments after argv[0]
7E 5D                       ; jle interpret.no_file (rel8 = 0xD0 - 0x73) ; no FILE argument
8B 5C 24 08                 ; mov ebx, [esp+8]              ; argv[1]: the path
31 C9                       ; xor ecx, ecx                  ; flags 0: read only
6A 05                       ; push 5
58                          ; pop eax                       ; eax = 5: open
99                          ; cdq                           ; edx = 0: mode
CD 80                       ; int 0x80
85 C0                       ; test eax, eax
78 4D                       ; js interpret.no_file (rel8 = 0xD0 - 0x83) ; negative: Linux's errno, builder-hex0's -1
BE 00 90 05 08              ; mov esi, STATE                ; the data stack is empty
C7 46 08 26 83 04 08        ; mov dword [esi+8], 0x08048326 (: header) ; LATEST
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
;;   tag    1 byte: twice the distance back to the previous header,
;;          plus 1 for an IMMEDIATE word
;;   nlen   1 byte: the length of the name
;;   name   nlen bytes
;; The code starts at header + 2 + nlen.  This is the execution token (xt).
;; A distance of zero selects a full link: the four bytes just BEFORE
;; the tag hold the previous header's address.  The oldest word, dup,
;; has a full link of zero.  Colon always writes a full link, so new
;; definitions can be any distance apart.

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

You can now put 21 away, fetch it and double it. You also have a
test for the half of the copy that 21 never uses.

Next, pick up `21 dup +` at the moment the seed reads the `d`.
How does it get from [three letters in a file](reader.md) to
the instructions that copy a cell?
