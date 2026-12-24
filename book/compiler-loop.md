# When does a word run?

Which line makes the seed look up `dup`? Which line copies 21?

Return to [your first definition](seed.md#give-the-work-a-name).
Save just these two lines as `twice.fth`. Run
`./seed-forth twice.fth` and check the exit status with `echo $?`.

```forth example=seed status=42
: twice dup + ;
21 twice 0 0 0 0 0 1 syscall6
```

<details>
<summary>Check the status and when the copy happens</summary>

On the first line the seed looks up `dup` and `+`. The stack
stays empty between words. On the second line `21` puts a
number on the stack. Calling `twice` runs `dup` and `+` without
looking either name up again. The program prints nothing
and exits with **42**.

</details>

The seed already knows the addresses of `dup` and `+`. It can
write two calls and a return before it knows the number we'll
double. Writing those instructions is **compiling**.

## Reading a definition

The **outer loop** reads one token, acts on it and repeats.
`state @` fetches the mode from `STATE`, the first cell on the
shared page. The mode decides how the loop handles ordinary words
like `:` and `dup`.

- **0, interpret.** Call the word now.
- **1, compile.** Write a call for later.

The seed starts in interpret mode, so the loop calls `:`. The
colon calls `token` to read `twice`, writes the header and sets
`STATE` to 1. The next token the loop reads is `dup`.

The cell `HERE` points to the first free byte in the dictionary.
Count how far it moves from its starting address, `0x0805A000`.

| After | Mode | Bytes added | `HERE` offset | Stack |
|---|---|---|---:|---|
| `: twice` | compile | 4 for the link + 2 for tag and length + 5 for `twice` | 11 | empty |
| `dup` | compile | 7 for a call | 18 | empty |
| `+` | compile | 7 for a call | 25 | empty |
| `;` | interpret | 3 for a return | 28 | empty |
| `21` | interpret | none | 28 | `21` |
| `twice` | interpret | none | 28 | `42` |

The two calls take seven bytes each. Why does `;` add only three?
If the loop saved a call to `;` for later, it would still be
compiling when it reached `21`.

The low bit of the tag marks `;` as **immediate**. The loop calls
it even in compile mode. It writes `C2 04 00` for `ret 4` and sets
`STATE` to zero. Later, when `twice` runs, that return takes us back
to the loop with 42 on top.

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

If the seed reaches the end of the file, it exits with status 0
regardless of what's on the stack. Even `: twice dup +` ends
that way, though the word lacks a return. To test a definition,
call it and check the result.

<details>
<summary>Source for the mode cell and the two defining words</summary>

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

## What the loop must leave alone

On the second line, `twice` needs 21 on top. The loop uses the same
stack for lookup, so **it must remove its own results before the call**.
The four-byte link, tag, length and five letters of `twice` put its
code at `0x0805A000 + 11 = 0x0805A00B`.

| Step | Data stack, top at right |
|---|---|
| Before reading the name | `21` |
| After `token` | `21 TIB 5` |
| After `find` | `21 0x0805A00B` |
| After saving the address in `ebx` and dropping it | `21` |
| Inside `twice` after `dup` | `21 21` |
| Inside `twice` after `+` | `42` |

Leaving the address on top makes `twice` double that address.
Compiling a call or a number must also leave the stack as it was.

What if we leave an address on the stack on purpose? In both
files below, `token` reads `hello` and leaves `1 TIB 5` on the stack.
The first system call [writes five bytes](reader.md#crossing-into-the-kernel)
from `TIB`. The second uses the byte count as the exit status.

Predict the five letters in each case. Save this first file as
`plain.fth`.

```forth example=seed status=5 output=sysca
1 token hello 0 0 0 4 syscall6
0 0 0 0 0 1 syscall6
```

In `echo.fth` we put the write inside a definition.

```forth example=seed status=5 output=hello
: echo 1 token 0 0 0 4 syscall6 ;
echo hello
0 0 0 0 0 1 syscall6
```

Run `./seed-forth plain.fth` and `./seed-forth echo.fth` separately.
Neither file prints a newline, so look just before the shell prompt.

<details>
<summary>Compare the five bytes at the moment of the write</summary>

The first file prints **`sysca`**. After `hello`, the loop reads
`0 0 0 4 syscall6` one word at a time into the same
[token buffer](reader.md#stop-at-the-right-byte). The last word,
`syscall6`, fills eight bytes. The saved count is still five.

The second prints **`hello`**. The code in `echo` already contains
instructions to push `0 0 0 4` and call `syscall6`. No one reads
another token before the write. Both files exit with status 5.

</details>

The stack holds an address and a count. The letters live in a
buffer that the next call to `token` can overwrite.

<details>
<summary>Source for lookup, immediate execution and compiling calls</summary>

Two paths meet at `.emit`. For a word, the target is its code
address and `ecx` still holds the name length. For a number, the
target is `dpush` and the digit count in `ecx` has reached zero.
That is how the seed knows whether to finish after the call or
write two more instructions to load the number.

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

</details>

### Where the first call lands

Once the seed has compiled `twice`, the processor can reach `dup`
without reading its name again. The call records how far to jump
from the instruction that follows it.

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

## A name gets the first chance

Even `21` goes through `find`. A miss leaves zero, the starting
value for reading decimal digits. For each digit the seed computes
`10 × value + digit`, keeping the low 64 bits. Reading `2` gives 2,
then reading `1` gives 21. A non-digit ends the run with an error.

In interpret mode the number stays on the stack. In compile mode
the seed restores the stack after writing a **literal**, code that
pushes the number when the definition runs. That's how `echo`
gets `0 0 0 4` without reading any digits during the call.

<details>
<summary>Count the 15 bytes in a seed literal</summary>

A five-byte call to the helper `dpush` saves the old top. The helper
returns with a plain `ret`, so the call needs no `push 0`. Two
five-byte instructions load the low half of the number into `eax`
and the high half into `edx`. That makes 15 bytes in all.

</details>

<details>
<summary>Source for decimal numbers and diagnostics</summary>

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

Back in `twice.fth`, add just one line. Will the last line
still give the same exit status?

```forth example=seed status=18
: twice dup + ;
: 21 9 ;
21 twice 0 0 0 0 0 1 syscall6
```

<details>
<summary>Follow the lookup on the last line</summary>

Line two names a word `21`. On line three the search succeeds.
That word pushes its compiled literal `9`, so `twice` gives **18**.

</details>

Even a string of digits gets a chance to name a word. Keep the
first line of `twice.fth` for the [library](library.md). This time
we'll stop just after `find`. With a code address on the stack,
how can we run the word?
