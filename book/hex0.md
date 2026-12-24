# The Linux seed in hex0

How much of our Forth could we run as a single Linux program?
This appendix starts afresh with a separate **854-byte** executable.
It supplies all 21 words the library needs, including `syscall6`.
You can run the same library and C compiler with it. Nothing in
the [boot sector’s dictionary](boot.md) depends on this file.

## Build the Linux seed

Start in `forth-bootstrap/` on x86-64 Linux with Git, Bash and
coreutils. The assembler reads **hex0**, pairs of hexadecimal
digits with comments, and writes the bytes they describe. The
host runs the assembler as a 64-bit program. The build script
feeds it `seed/000-seed.hex0` to produce `seed-forth`, a 32-bit
i386 program.

```sh
git submodule update --init vendor/stage0-posix
git -C vendor/stage0-posix submodule update --init bootstrap-seeds
./seed/build.sh
sha256sum -c tests/pins/seed.sha256
```

Look for `854 bytes` and `seed-forth: OK`. The first reports the size.
The second compares the file's SHA-256 digest with the recorded one.
Even a single wrong byte can leave the size unchanged.

Save the first exercise with a call to exit. Here we can
run `syscall6` from the start. Linux already supplies the kernel.

```forth example=seed status=42
21 21 + 0 0 0 0 0 1 syscall6
```

Run only trusted programs. They have your permissions on the host.

```sh
linux_work=$(mktemp -d)
printf '%s\n' '21 21 + 0 0 0 0 0 1 syscall6' > "$linux_work/answer.fth"
status=0
./seed-forth "$linux_work/answer.fth" || status=$?
printf 'exit %s\n' "$status"
```

Expect `exit 42`. The shell prints that line. The seed itself
writes nothing.

<details>
<summary>Got “Exec format error” and exit 126?</summary>

If the digest matched, your kernel may lack support for 32-bit
x86 (i386) programs. Install QEMU user mode for Linux. In the
same shell, run the file you just made through `qemu-i386`.

```sh
status=0
qemu-i386 ./seed-forth "$linux_work/answer.fth" || status=$?
printf 'exit %s\n' "$status"
```

If you see `exit 42`, keep putting `qemu-i386` before
`./seed-forth` and the executables it writes. You won't need
a 32-bit C library.

</details>

You can also load the library and give it a job. Use
`./seed-forth forth/010-lib.fth "$linux_work/answer.fth"` to repeat
the example with the library’s interpreter.

## Check the stack and the reader

Run each block below as a **separate file** with `./seed-forth FILE`.
Check `$?` immediately afterward. At end of file this seed exits
with status zero even if a definition lacks its final `;`. Each of
the first three files explicitly passes a result to exit.

The first calls a new word inside another one. Expect 42.

```forth example=seed status=42
: twice dup + ;
: triple dup twice + ;
14 triple 0 0 0 0 0 1 syscall6
```

The second doubles 2³², adds another 2³² and divides by 2³².
Why divide? The shell sees only eight bits. The quotient brings
the high half down into view. Expect 3.

```forth example=seed status=3
4294967295 1 + dup + 4294967296 + 4294967296 /
0 0 0 0 0 1 syscall6
```

The last store and fetch use a test cell on the shared page
(`seed/SPEC.md` section 3.3). Expect 42.

```forth example=seed status=42
21 state 400 + !
state 400 + @ dup +
0 0 0 0 0 1 syscall6
```

Now try a name with the right length and the wrong case. The
seed writes `DUP?` and a newline to standard output and exits
with status 2.

```forth example=seed status=2 output=DUP?\n
21 DUP + 0 0 0 0 0 1 syscall6
```

This seed reads through `key` from the file descriptor in `INPUT`.
The [buffer rule](reader.md#let-a-word-read-the-next-name) still holds.
The first file overwrites `hello` by reading `syscall6` into the
same space. It prints `sysca`. The second writes `hello` from
inside a definition while the letters are still there. Both
exit with status 5.

```forth example=seed status=5 output=sysca
1 token hello 0 0 0 4 syscall6
0 0 0 0 0 1 syscall6
```

```forth example=seed status=5 output=hello
: echo 1 token 0 0 0 4 syscall6 ;
echo hello
0 0 0 0 0 1 syscall6
```

## Trace a compiled call on Linux

Save this as `twice.fth`. Expect status 42. We can predict the
first seven bytes of the definition from the file layout.

```forth example=seed status=42
: twice dup + ;
21 twice 0 0 0 0 0 1 syscall6
```

Linux loads the seed at `0x08048000`. Its 854 bytes include
84 for the executable headers, 667 for instructions and 103 for
the dictionary entries’ links, tags, lengths and names. The
entry address `54 80 04 08` reads as `0x08048054`. Subtract
the load address and you get `0x54`, or 84. The first instruction
follows the headers immediately.

Here the header of `!` leads to `dup`. At the code address of
`dup`, a call goes to a separate helper `dpush`. That helper
saves the old top and returns with a plain `ret`. The word `dup`
then returns with `ret 4`.

<details>
<summary>Check the 12 bytes back and the five bytes forward</summary>

The tag of `!` is hex `18`, or 24 in decimal. Shift the low bit out to get
the distance to the previous tag. Here that gives 24 divided
by 2, or 12 bytes.

```text
tag of !     0x08048165
tag of dup   0x08048165 minus 12 = 0x08048159
code of dup  0x08048159 + 2 + 3 = 0x0804815E
```

</details>

The shared page still starts at `0x08059000`. Linux supplies a
return stack, and this seed starts new definitions at `0x0805A000`.

<details>
<summary>Read the tags for the new name and the semicolon</summary>

Seven bits in the tag can point back at most 127 bytes. The header
for `:` lies much farther back. For each new word, `:` writes the
previous header's full address followed by a zero tag. Trace the
first row from the old `HERE`.

```text
offset      0 … 3       4     5     6 … 10     11
contents    old LATEST  00    05    twice      space for code
                        ↑                      ↑
                     new LATEST             new HERE
```

The new `LATEST` points at the tag. The name is already visible
inside its own definition.

The tag for `;` is `39 = 2 × 19 + 1`. The 19 counts bytes back
to `state`. The extra 1 sets the low bit.

</details>

<details>
<summary>Work out the seven bytes that reach dup</summary>

Of the seven bytes in a compiled call, `6A 00` pushes the zero high
half of the return cell. `E8` tells the processor to add the next
four bytes, the **displacement**, to the address **after** the call.
To reach `dup`, we count backward.

```text
start of twice (push 0)        0x0805A00B
start of call (E8)             0x0805A00D
after the first call           0x0805A012
code address of dup            0x0804815E
target minus address after     -73396 = 0xFFFEE14C in 32 bits
first seven bytes              6A 00 E8 4C E1 FE FF
```

Check by adding the displacement to `0x0805A012` and keeping the
low 32 bits. If we computed it from `E8`, we would land five bytes
too far into `dup`. Computing it from `push 0` would put us seven
bytes past the target.

</details>

<details>
<summary>Read those seven bytes from the running seed</summary>

Run this file with the seed alone and pipe its output to
`od -An -tx1`. The cell at `state 8 +` holds the address of the
newest tag, four bytes past the old `HERE`. Skip the tag, the
length and the five letters of `twice`. That takes seven bytes.
System call 4 writes the next seven bytes to descriptor 1.

```forth example=seed status=0 hex=6a00e84ce1feff
: twice dup + ;
1 state 8 + @ 7 + 7 0 0 0 4 syscall6 drop
```

</details>

Try the same name lookup with a word called `21`. The last line
calls that word, pushes 9 and doubles it. Expect status 18.

```forth example=seed status=18
: twice dup + ;
: 21 9 ;
21 twice 0 0 0 0 0 1 syscall6
```

<details>
<summary>Count the 15 bytes in a seed literal</summary>

A five-byte call to the helper `dpush` saves the old top. The helper
returns with a plain `ret`, so the call needs no `push 0`. Two
five-byte instructions load the low half of the number into `eax`
and the high half into `edx`. That makes 15 bytes in all.

</details>

## Reconstruct the executable source

The first listing gives the order of the parts. The book’s
tangler replaces each name with its block below, including the
comments and blank lines. Compare the result byte for byte with
`seed/000-seed.hex0` before assembling it.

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

<details>
<summary>Source, headers and entry point</summary>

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
<summary>Dispatch, compiled calls and decimal numbers</summary>

```hex0 chunk=seed-dispatch
;; ----- interpret @ 0x99  the outer loop: one token per turn
;; Read a token and look it up.  A word is executed if it is IMMEDIATE or
;; STATE is 0, and otherwise a call to it is compiled.  A token that is no
;; word must be a decimal number, which is pushed or compiled as a literal.
;; Anything else is fatal.  The end of the input exits with status 0.
;;
;; token, find and the executed word may change every scratch register, so
;; what the loop needs across a call it keeps on the return stack.
6A 00                       ; push 0
E8 AD 01 00 00              ; call token (rel32 = 0x24D - 0xA0) ; ( -- c-addr u )
85 C0                       ; test eax, eax                 ; u = 0: the end of the input
74 2F                       ; jz .eof (rel8 = 0xD3 - 0xA4)
FF 36                       ; push dword [esi]              ; keep c-addr
50                          ; push eax                      ; and u, for the number and the fatal message
6A 00                       ; push 0
E8 F1 01 00 00              ; call find (rel32 = 0x29F - 0xAE) ; ( c-addr u -- xt | 0 )
59                          ; pop ecx                       ; ecx = u
5F                          ; pop edi                       ; edi = c-addr
BB 00 90 05 08              ; mov ebx, STATE                ; reload the sysvar base after find
85 C0                       ; test eax, eax                 ; find leaves 0:xt or 0:0 on top
74 4A                       ; jz .number (rel8 = 0x103 - 0xB9) ; reuse the zero cell for decimal input
8B 7B 18                    ; mov edi, [ebx+24]             ; LAST_FOUND, the matched header
F6 07 01                    ; test byte [edi], 1            ; IMMEDIATE is bit 0 of its tag
75 04                       ; jnz .execute (rel8 = 0xC5 - 0xC1)
39 13                       ; cmp [ebx], edx                ; STATE against the xt's zero high half
75 14                       ; jne .compile (rel8 = 0xD9 - 0xC5)
;; .execute:
93                          ; xchg eax, ebx                 ; ebx = the xt
AD                          ; lodsd                         ; drop it before entering the word
92                          ; xchg eax, edx
AD                          ; lodsd
92                          ; xchg eax, edx                 ; TOS is as earlier tokens left it
6A 00                       ; push 0                        ; the word returns here with ret 4
FF D3                       ; call ebx
EB C9                       ; jmp interpret (rel8 = 0x99 - 0xD0)
;; .no_file:
31 C0                       ; xor eax, eax
40                          ; inc eax                       ; status 1 for a missing or unreadable file
;; .eof:
93                          ; xchg eax, ebx                 ; at EOF the token length is already 0
;; .bye:
6A 01                       ; push 1
58                          ; pop eax                       ; eax = 1: exit
CD 80                       ; int 0x80

;; .compile:
;; A word starts with push 0. Both a word and a literal then need a
;; five-byte call. ecx tells them apart: a word still has its nonzero
;; name length, while the digit loop counts down to zero.
8B 7B 10                    ; mov edi, [ebx+16]             ; HERE
92                          ; xchg eax, edx                 ; park the xt and take its zero high half
B0 6A                       ; mov al, 0x6A
66 AB                       ; stosw                         ; 6A 00 = push 0
92                          ; xchg eax, edx                 ; eax = xt
;; .emit:
C6 07 E8                    ; mov byte [edi], 0xE8          ; call rel32
47                          ; inc edi                       ; first byte of the displacement
29 F8                       ; sub eax, edi
83 E8 04                    ; sub eax, 4                    ; target minus the address after the call
AB                          ; stosd
85 C9                       ; test ecx, ecx
75 0A                       ; jnz .advance (rel8 = 0xFA - 0xF0) ; a word ends here
B0 B8                       ; mov al, 0xB8                  ; mov eax, imm32
AA                          ; stosb
58                          ; pop eax                       ; low half saved by the literal path
AB                          ; stosd
B0 BA                       ; mov al, 0xBA                  ; mov edx, imm32
AA                          ; stosb
92                          ; xchg eax, edx
AB                          ; stosd                         ; high half
;; .advance:
89 7B 10                    ; mov [ebx+16], edi             ; HERE follows the call or literal
AD                          ; lodsd                         ; discard the temporary cell in both cases
92                          ; xchg eax, edx
AD                          ; lodsd
92                          ; xchg eax, edx
;; .again:
EB 96                       ; jmp interpret (rel8 = 0x99 - 0x103)
```

```hex0 chunk=seed-numbers
;; .number:
;; edi = c-addr, ecx = u, at least 1. Start at 0 in edx:eax. For each
;; character take value * 10 + digit, wrapping past 64 bits.
53                          ; push ebx                      ; preserve the sysvar base while ebx holds digits
57                          ; push edi                      ; keep c-addr
51                          ; push ecx                      ; and u for the fatal message
;; .digit:
0F B6 1F                    ; movzx ebx, byte [edi]         ; the next character
47                          ; inc edi
83 EB 30                    ; sub ebx, 48                   ; "0" is 48; anything below wraps to a large number
83 FB 09                    ; cmp ebx, 9
77 20                       ; ja .unknown (rel8 = 0x132 - 0x112) ; unsigned: not a digit
6B EA 0A                    ; imul ebp, edx, 10             ; high half * 10
6A 0A                       ; push 10
5A                          ; pop edx
F7 E2                       ; mul edx                       ; edx:eax = low half * 10
01 D8                       ; add eax, ebx                  ; + the digit
11 EA                       ; adc edx, ebp                  ; the high half: both products and the carry
E2 E6                       ; loop .digit (rel8 = 0x106 - 0x120)
5F                          ; pop edi                       ; forget u
5F                          ; pop edi                       ; and c-addr, leaving ecx = 0
5B                          ; pop ebx                       ; sysvar base
39 0B                       ; cmp [ebx], ecx                ; STATE against the exhausted count
74 DA                       ; je .again (rel8 = 0x101 - 0x127)  ; interpreting: the number stays on the stack
;; A literal calls dpush, then loads the low and high halves of the
;; number. Keep the high half in edx while eax holds the call target.
8B 7B 10                    ; mov edi, [ebx+16]             ; HERE
50                          ; push eax                      ; low half
B8 4C 81 04 08              ; mov eax, 0x0804814C           ; dpush
EB B0                       ; jmp .emit (rel8 = 0xE2 - 0x132)
;; .unknown:
59                          ; pop ecx                       ; ecx = u
5F                          ; pop edi                       ; edi = c-addr
;; and into fatal.

;; ----- fatal @ 0x134  print the token, "?" and a newline; exit with status 2
;; edi = the token's address, ecx = its length.  The two extra bytes are
;; stored after the token, where the token buffer has room for them, so
;; that one write sends the whole message to descriptor 1.
66 C7 04 0F 3F 0A           ; mov word [edi+ecx], 0x0A3F    ; 3F = "?", 0A = newline
8D 51 02                    ; lea edx, [ecx+2]              ; count: the token and those two
89 F9                       ; mov ecx, edi                  ; buffer
6A 01                       ; push 1
5B                          ; pop ebx                       ; descriptor 1
6A 04                       ; push 4
58                          ; pop eax                       ; eax = 4: write
CD 80                       ; int 0x80
6A 02                       ; push 2
5B                          ; pop ebx                       ; status 2
EB 88                       ; jmp interpret.bye (rel8 = 0xD4 - 0x14C)

```

</details>

<details>
<summary>Saving the top cell, data stack and return stack</summary>

```hex0 chunk=seed-dpush
;; ----- dpush @ 0x14C  push TOS onto the data stack in memory
;; edx:eax keeps its value, so this is all of dup; and after it a routine
;; loads a new TOS into edx:eax.  A compiled literal calls it too.
83 EE 08                    ; sub esi, 8
89 06                       ; mov [esi], eax
89 56 04                    ; mov [esi+4], edx
C3                          ; ret

```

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
<summary>Arithmetic and byte access</summary>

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

<details>
<summary>Input, dictionary search and system calls</summary>

```hex0 chunk=seed-token
;; --- key @ 0x227 --- header
16                          ; tag   = 22 (11 back to c@)
03                          ; nlen  = 3
6B 65 79                    ; name  = "key"
;; ----- key @ 0x22C  ( -- c )  the next byte of the input; 0 at its end
;; One read of one byte from the descriptor in INPUT, fetched on every
;; call; nothing is buffered or remembered.  The byte is read into a zero
;; pushed on the return stack, so the end of the file and a failed read
;; both leave 0.  The kernel need not keep esi, so it is saved.
;; The library overwrites this word's first five bytes, the call below,
;; with a jump to its own key.
E8 1B FF FF FF              ; call dpush (rel32 = 0x14C - 0x231)
56                          ; push esi                      ; save the data-stack pointer
6A 03                       ; push 3
58                          ; pop eax                       ; eax = 3: read
99                          ; cdq                           ; edx = 0
52                          ; push edx                      ; where the byte goes
89 E1                       ; mov ecx, esp                  ; buffer
8B 1D 20 90 05 08           ; mov ebx, [INPUT]              ; descriptor
42                          ; inc edx                       ; count 1
CD 80                       ; int 0x80
58                          ; pop eax                       ; the byte, or 0
5E                          ; pop esi
EB DD                       ; jmp cfetch.extend (rel8 = 0x223 - 0x246)

;; --- token @ 0x246 --- header
3E                          ; tag   = 62 (31 back to key)
05                          ; nlen  = 5
74 6F 6B 65 6E              ; name  = "token"
;; ----- token @ 0x24D  ( -- c-addr u )  read the next token into TIB
;; Bytes 1 to 32 are whitespace and 0 is the end of the input.  Leading
;; whitespace is skipped; then bytes above 32 are collected up to the next
;; whitespace byte, which is consumed, or the end.  u = 0 means the input
;; has ended.  A token that is the single character "\" starts a comment:
;; the rest of its line is skipped and reading starts again.  A token of
;; 256 bytes is fatal.
;;
;; Save the old top once.  Give key the address of TIB on top: it
;; pushes that address just below the byte it reads.  On a retry we
;; discard the address.  On return we leave it under the length.
;; Only the count needs saving across key.
E8 FA FE FF FF              ; call dpush (rel32 = 0x14C - 0x252)
31 C9                       ; xor ecx, ecx                  ; nothing collected
;; .read:
B8 30 90 05 08              ; mov eax, TIB
99                          ; cdq                           ; edx:eax = 0:TIB
51                          ; push ecx
6A 00                       ; push 0                        ; zero half of the return cell
E8 CA FF FF FF              ; call key (rel32 = 0x22C - 0x262)
59                          ; pop ecx
8B 3E                       ; mov edi, [esi]                ; TIB, saved by key
85 C9                       ; test ecx, ecx                 ; 0..255 counts bytes, -1 skips a comment
78 12                       ; js .comment (rel8 = 0x27B - 0x269)
85 C0                       ; test eax, eax
74 06                       ; jz .end (rel8 = 0x273 - 0x26D)    ; end of input
3C 20                       ; cmp al, 32
77 1B                       ; ja .store (rel8 = 0x28C - 0x271)  ; unsigned: a token byte
E3 11                       ; jecxz .next (rel8 = 0x284 - 0x273) ; leading whitespace
;; .end:
;; Only a length of one becomes zero here.  Undo the decrement on
;; return, including at end of input when the original count was zero.
E2 13                       ; loop .return (rel8 = 0x288 - 0x275)
80 3F 5C                    ; cmp byte [edi], 0x5C          ; a lone backslash
75 0E                       ; jne .return (rel8 = 0x288 - 0x27A)
49                          ; dec ecx                       ; zero becomes the comment marker, -1
;; .comment:
;; Check the delimiter too.  A line feed after the backslash already
;; ends the comment, so the next line must remain available.
85 C0                       ; test eax, eax
74 04                       ; jz .restart (rel8 = 0x283 - 0x27F)
3C 0A                       ; cmp al, 10
75 01                       ; jne .next (rel8 = 0x284 - 0x283)
;; .restart:
41                          ; inc ecx                       ; -1 becomes zero
;; .next:
AD                          ; lodsd
AD                          ; lodsd                         ; discard TIB before calling key again
EB CC                       ; jmp .read (rel8 = 0x254 - 0x288)
;; .return:
41                          ; inc ecx                       ; restore the length
91                          ; xchg eax, ecx                 ; edx:eax = 0:u
EB 68                       ; jmp syscall6.return (rel8 = 0x2F4 - 0x28C)
;; .store:
88 04 0F                    ; mov [edi+ecx], al
41                          ; inc ecx
84 ED                       ; test ch, ch                   ; first nonzero at 256
74 F0                       ; jz .next (rel8 = 0x284 - 0x294)
E9 9B FE FF FF              ; jmp fatal (rel32 = 0x134 - 0x299)

```

```hex0 chunk=seed-find
;; --- find @ 0x299 --- header
A6                          ; tag   = 166 (83 back to token)
04                          ; nlen  = 4
66 69 6E 64                 ; name  = "find"
;; ----- find @ 0x29F  ( c-addr u -- xt | 0 )  look a name up
;; Walks the chain from LATEST.  The first header whose nlen is u and
;; whose name equals the u bytes at c-addr is the hit: its address goes
;; into LAST_FOUND and its xt is the result.  Flags play no part.
;; Enter the loop at LATEST+4.  The zero high half of that cell acts
;; as a full-link tag, so the first step loads the pointer in LATEST.
;; edx enters as the zero high half of u and stays zero.
;; The library replaces the first five bytes with a jump to its own find.
93                          ; xchg eax, ebx                 ; ebx = u
AD                          ; lodsd
95                          ; xchg eax, ebp                 ; ebp = c-addr
AD                          ; lodsd                         ; discard the address's high half
56                          ; push esi                      ; save the stack pointer past c-addr
B8 0C 90 05 08              ; mov eax, LATEST+4
;; .next:
0F B6 08                    ; movzx ecx, byte [eax]         ; tag
D1 E9                       ; shr ecx, 1                    ; distance, ignoring IMMEDIATE
75 03                       ; jnz .back (rel8 = 0x2B3 - 0x2B0)
8B 40 FC                    ; mov eax, [eax-4]              ; zero distance: take the full link
;; .back:
29 C8                       ; sub eax, ecx                  ; step back, or subtract zero
74 17                       ; jz .done (rel8 = 0x2CE - 0x2B7)   ; end of the chain: return zero
0F B6 48 01                 ; movzx ecx, byte [eax+1]       ; nlen
39 D9                       ; cmp ecx, ebx                  ; compare all 32 bits of u
75 EA                       ; jne .next (rel8 = 0x2A9 - 0x2BF)
8D 78 02                    ; lea edi, [eax+2]              ; the header's name
89 EE                       ; mov esi, ebp                  ; the requested name
F3 A6                       ; repe cmpsb                    ; zero bytes leave the length comparison equal
75 E1                       ; jne .next (rel8 = 0x2A9 - 0x2C8)
A3 18 90 05 08              ; mov [LAST_FOUND], eax         ; the matched header
97                          ; xchg eax, edi                 ; just past the name is the xt
;; .done:
5E                          ; pop esi
EB 23                       ; jmp syscall6.return (rel8 = 0x2F4 - 0x2D1)

```

```hex0 chunk=seed-syscall
;; --- syscall6 @ 0x2D1 --- header
70                          ; tag   = 112 (56 back to find)
08                          ; nlen  = 8
73 79 73 63 61 6C 6C 36     ; name  = "syscall6"
;; ----- syscall6 @ 0x2DB  ( a b c d e f n -- r )  int 0x80, call number n
;; The arguments go in ebx, ecx, edx, esi, edi, ebp, each the low half of
;; its cell; n is already in eax.  esi is an argument and the data-stack
;; pointer, so it is saved on the return stack; nothing else is needed
;; after the call.  r is eax sign-extended: a negative result is an error.
8B 2E                       ; mov ebp, [esi]                ; f
8B 7E 08                    ; mov edi, [esi+8]              ; e
8B 56 18                    ; mov edx, [esi+24]             ; c
8B 4E 20                    ; mov ecx, [esi+32]             ; b
8B 5E 28                    ; mov ebx, [esi+40]             ; a
56                          ; push esi
8B 76 10                    ; mov esi, [esi+16]             ; d
CD 80                       ; int 0x80
5E                          ; pop esi
83 C6 30                    ; add esi, 48                   ; seven cells in, one out
;; .extend:
99                          ; cdq                           ; edx = eax's sign bit, 32 times
;; .return:
C2 04 00                    ; ret 4

```

</details>

<details>
<summary>The mode cell, semicolon and colon</summary>

```hex0 chunk=seed-defining
;; --- state @ 0x2F7 --- header
4C                          ; tag   = 76 (38 back to syscall6)
05                          ; nlen  = 5
73 74 61 74 65              ; name  = "state"
;; ----- state @ 0x2FE  ( -- addr )  the sysvar page, where the STATE cell is
E8 49 FE FF FF              ; call dpush (rel32 = 0x14C - 0x303)
B8 00 90 05 08              ; mov eax, STATE
EB E9                       ; jmp syscall6.extend (rel8 = 0x2F3 - 0x30A) ; STATE is below 2^31

;; --- ; @ 0x30A --- header  IMMEDIATE
27                          ; tag   = 39 (19 back to state, IMMEDIATE)
01                          ; nlen  = 1
3B                          ; name  = ";"
;; ----- semicolon @ 0x30D  ( -- )  end a definition
;; Lays the return, C2 04 00 = ret 4, at HERE, and sets STATE to 0.
B9 00 90 05 08              ; mov ecx, STATE
8B 79 10                    ; mov edi, [ecx+16]             ; HERE
66 C7 07 C2 04              ; mov word [edi], 0x04C2        ; C2 04
88 4F 02                    ; mov [edi+2], cl               ; STATE ends in 00, the last byte of ret 4
83 41 10 03                 ; add dword [ecx+16], 3         ; advance HERE
83 21 00                    ; and dword [ecx], 0            ; interpreting
EB CE                       ; jmp syscall6.return (rel8 = 0x2F4 - 0x326)

;; --- : @ 0x326 --- header
38                          ; tag   = 56 (28 back to ;)
01                          ; nlen  = 1
3A                          ; name  = ":"
;; ----- colon @ 0x329  ( "name" -- )  start a definition
;; Write the old LATEST at HERE, followed by a zero tag, the length and
;; the name.  Point LATEST at the tag immediately so a word can be found
;; inside its own definition.
;; HERE ends up after the name, where the code will go, and STATE is 1.
;; Every byte of the header is written, the zeros too: the library may
;; have used the memory at HERE before.  At the end of the input the name
;; is empty.
6A 00                       ; push 0
E8 1D FF FF FF              ; call token (rel32 = 0x24D - 0x330) ; ( -- c-addr u )
91                          ; xchg eax, ecx                 ; ecx = u
BB 00 90 05 08              ; mov ebx, STATE
8B 7B 10                    ; mov edi, [ebx+16]             ; HERE = start of the full link
8D 47 04                    ; lea eax, [edi+4]              ; the new header starts at the tag
87 43 08                    ; xchg eax, [ebx+8]             ; set LATEST and take its old value
AB                          ; stosd                         ; link
92                          ; xchg eax, edx                 ; take the zero high half of u
AA                          ; stosb                         ; tag 0: full link, ordinary word
89 C8                       ; mov eax, ecx
AA                          ; stosb                         ; nlen
AD                          ; lodsd                         ; eax = c-addr, esi points at its high half
96                          ; xchg eax, esi                 ; save the stack position while copying
F3 A4                       ; rep movsb                     ; the name: ecx bytes, leaving ecx = 0
96                          ; xchg eax, esi                 ; restore the stack position
AD                          ; lodsd                         ; discard the address's high half
89 7B 10                    ; mov [ebx+16], edi             ; HERE follows the name
41                          ; inc ecx
89 0B                       ; mov [ebx], ecx                ; STATE = 1: compiling
E9 5B FE FF FF              ; jmp drop (rel32 = 0x1B1 - 0x356)   ; restore the top from before token
```

</details>

## Compile the same C function under Linux

Keep the Linux output separate from the
[QEMU reference](load.md#rebuild-the-reference). Both jobs
load the compiler in the same order and call `tinycc/tool-compile.fth`.
The Linux driver gets its paths from the command line.

```sh
linux_work=$(mktemp -d)
printf '%s\n' 'int main(void) { return 42; }' > "$linux_work/answer.c"
./seed-forth forth/010-lib.fth tests/cc/job.fth \
  "$linux_work/answer" "$linux_work/answer.c" &&
  wc -c < "$linux_work/answer"
```

Expect `226`. If you built the QEMU reference in this shell, run
`cmp "$work/answer" "$linux_work/answer"`. Silence and status 0
mean all 226 bytes match.

```forth file=tests/cc/job.fth
\ tests/cc/job.fth -- the seed's job that compiles one test program.
\
\     seed-forth forth/010-lib.fth tests/cc/job.fth OUT SOURCE
\
\ tinycc/jobs/tool.fth without M2libc's system-call layer: the
\ compiler reads SOURCE alone, so a test supplies what it calls.  The
\ driver is the tools' (tinycc/tool-compile.fth).
include forth/layers.fth
: tool-output  3 arg ;
4 arg dup zlen cc-prep-source-name
4 arg cc-input-file
include tinycc/tool-compile.fth
```

From the root of the book, `./check.sh --hex0` runs the ten
examples in this appendix. Use `I386_RUNNER=qemu-i386 ./check.sh --hex0`
if you need user emulation.

## Compare the two boots

The [default boot](tinycc.md#reproduce-the-boot) stays in Forth.
The older boot starts with builder-hex0's 512-byte sector. It
assembles the kernel from hexadecimal text. Before building
`kaem`, that kernel runs one extra command.

```text
hex0 /seed/000-seed.hex0 /seed-forth
```

Here `/seed-forth` is the 854-byte Linux executable. The host
checks it against [the seed pin](#build-the-linux-seed). The shell
can pass only one argument. The disk writer puts the library and
the first job together in `/boot/start.fth`, separated by a newline.
From there, [the same jobs](tinycc.md#the-first-job-on-either-disk)
build the same 31 products. Of the 32 files exported, only
`/seed-forth` differs.

You may still see `hex0-export` in either log. This program copies
the files back to disk. The first TinyCC compiles it from C, long
after the kernel has started. Look for a line containing only
`hex0`. The older shell prints the command on two lines in
`build-out/tinycc/one-boot/boot.txt`.

```text
hex0
/seed/000-seed.hex0 /seed-forth
```

Only the older boot has those two lines. Both logs then show
`/seed-forth` followed by `/boot/start.fth` on the next line.

With Python 3.11 or later and `curl` available, fetch the
remaining submodules and archives from `forth-bootstrap/`.

```sh
git submodule update --init --recursive
python3 tools/fetch-archives.py --hex0
```

**On the host.** With native IA32 support, run
`tinycc/build-first-tcc.sh`. Expect a 975,624-byte first compiler
with digest prefix `92d11438`. To check the call at `0x90` (144 in
decimal), run

```sh
od -An -tx1 -j144 -N5 build-out/tinycc/tcc-first
```

Expect `e8 2a 10 00 00`. For the host replay, run `tests/tinycc/junction-check.sh`.
It needs working bubblewrap namespaces. Bash runs the extracted
commands under Linux. This checks the transition to the published
files without booting builder-hex0.

**Boot builder-hex0.** Allow room for a 4 GiB guest. With native IA32 support and
writable `/dev/kvm`, run `tests/tinycc/one-boot-check.sh --hex0`. Otherwise,
with both QEMU user and system emulation installed, run

```sh
I386_RUNNER=qemu-i386 QEMU_ACCEL=tcg tests/tinycc/one-boot-check.sh --hex0
```

The first setting runs i386 programs that prepare the disk on the
host. The second runs the guest in software. Either way, look for
`one-boot-check: OK, 32 files`. Adding `--probe` checks prerequisites
without doing the build.
