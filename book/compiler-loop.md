# When does a word run?

We give `dup +` a name, `twice ( n -- 2n )`. The first line
defines the word. The second uses it.

```forth example=seed status=42
: twice dup + ;
21 twice 0 0 0 0 0 1 syscall6
```

When the seed reads `dup`, the data stack is empty. The 21 is
still in the file. We already know where the code for `dup` lives,
so we can write a call to it, a call to `+` and a return. Writing
those instructions is **compiling**. Running them with `21` on the
stack gives 42. The program exits with that status and prints nothing.

## Reading a definition

The **outer loop** reads one token, acts on it and repeats.
`state @` fetches the mode from `STATE`, the first cell on the
shared page. The mode decides how the loop handles a word like `dup`.

- **0, interpret.** Call the word now.
- **1, compile.** Write a call for later.

The cell `HERE` points to the first free byte in the dictionary.
Count how far it moves from its starting address, `0x0805A000`.

| After | Mode | Bytes added | `HERE` offset | Stack |
|---|---|---|---:|---|
| `: twice` | compile | 6 fixed + 5 for the name | 11 | empty |
| `dup` | compile | 7 for a call | 18 | empty |
| `+` | compile | 7 for a call | 25 | empty |
| `;` | interpret | 3 for a return | 28 | empty |
| `21` | interpret | none | 28 | `21` |
| `twice` | interpret | none | 28 | `42` |

The colon reads `twice`, links its header to the previous one and
sets `LATEST` to the new header's address. The name is visible
inside its own definition.

Why does `;` add only three bytes? Saving a call to it leaves us
compiling when we reach `21`. We need `;` to run now. Bit 0 of its
flags byte marks it **immediate**, so the loop calls it even in
compile mode. It writes `ret 4` and sets `STATE` to zero. The colon
has that bit clear, so we can compile a call to `:` inside another word.

If the seed reaches the end of the file, it exits with status 0
regardless of what's on the stack. Even `: twice dup +` ends
that way, though the word lacks a return. To test a definition,
call it and check the result.

<details>
<summary>Source for the mode cell and the two defining words</summary>

```hex0 chunk=seed-defining
;; --- state @ 0x389 --- header
5F 83 04 08                 ; link  = 0x0804835F (syscall6)
00                          ; flags = 0
05                          ; nlen  = 5
73 74 61 74 65              ; name  = "state"
;; ----- state @ 0x394  ( -- addr )  the sysvar page, where the STATE cell is
E8 CC FD FF FF              ; call dpush (rel32 = 0x165 - 0x399)
B8 00 90 05 08              ; mov eax, STATE
99                          ; cdq                           ; STATE is below 2^31
C2 04 00                    ; ret 4

;; --- ; @ 0x3A2 --- header  IMMEDIATE
89 83 04 08                 ; link  = 0x08048389 (state)
01                          ; flags = 1 (IMMEDIATE)
01                          ; nlen  = 1
3B                          ; name  = ";"
;; ----- semicolon @ 0x3A9  ( -- )  end a definition
;; Lays the return, C2 04 00 = ret 4, at HERE, and sets STATE to 0.
B9 00 90 05 08              ; mov ecx, STATE
8B 79 10                    ; mov edi, [ecx+16]             ; HERE
66 C7 07 C2 04              ; mov word [edi], 0x04C2        ; C2 04
C6 47 02 00                 ; mov byte [edi+2], 0           ; 00
83 41 10 03                 ; add dword [ecx+16], 3         ; advance HERE
83 21 00                    ; and dword [ecx], 0            ; interpreting
C2 04 00                    ; ret 4

;; --- : @ 0x3C4 --- header
A2 83 04 08                 ; link  = 0x080483A2 (;)
00                          ; flags = 0
01                          ; nlen  = 1
3A                          ; name  = ":"
;; ----- colon @ 0x3CB  ( "name" -- )  start a definition
;; Reads a token and lays a header for it at HERE: the link to the header
;; that was LATEST, flags 0, the length and the name.  LATEST becomes the
;; new header at once, so a word can be found inside its own definition.
;; HERE ends up after the name, where the code will go, and STATE is 1.
;; Every byte of the header is written, the zeros too: the library may
;; have used the memory at HERE before.  At the end of the input the name
;; is empty.
6A 00                       ; push 0
E8 05 FF FF FF              ; call token (rel32 = 0x2D7 - 0x3D2) ; ( -- c-addr u )
91                          ; xchg eax, ecx                 ; ecx = u
BD 00 90 05 08              ; mov ebp, STATE
8B 7D 10                    ; mov edi, [ebp+16]             ; HERE = the new header
89 F8                       ; mov eax, edi
87 45 08                    ; xchg eax, [ebp+8]             ; set LATEST and get its old address
AB                          ; stosd                         ; link: one i386 pointer
31 C0                       ; xor eax, eax
AA                          ; stosb                         ; flags: 0
89 C8                       ; mov eax, ecx
AA                          ; stosb                         ; nlen
56                          ; push esi                      ; movsb needs esi
8B 36                       ; mov esi, [esi]                ; esi = c-addr
F3 A4                       ; rep movsb                     ; the name: ecx bytes; ecx ends as 0
5E                          ; pop esi
89 7D 10                    ; mov [ebp+16], edi             ; HERE = the first byte after the name
41                          ; inc ecx                       ; ecx = 1
89 4D 00                    ; mov [ebp], ecx                ; STATE = 1: compiling
83 C6 08                    ; add esi, 8                    ; forget c-addr,
E9 9C FD FF FF              ; jmp drop (rel32 = 0x198 - 0x3FC) ; and drop u: the stack is as it was
```

</details>

## What the loop must leave alone

On the second line, `twice` needs 21 on top. The loop uses the same
stack for lookup, so **it must remove its own results before the call**.
The six fixed header bytes and five letters of `twice` put its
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

An address on the stack can stay the same while the bytes there
change. Each time the loop reads a word, it reuses the
[token buffer](reader.md#stop-at-the-right-byte).

<details>
<summary>Try printing the next word</summary>

Run this file with the seed alone. The first line
[writes five bytes](reader.md#crossing-into-the-kernel). The second
uses the byte count as the exit status. Which five bytes will you see?

```forth example=seed status=5 output=sysca
1 token hello 0 0 0 4 syscall6
0 0 0 0 0 1 syscall6
```

`token` reads `hello` and leaves `1 TIB 5` on the stack. The loop
reads `0 0 0 4 syscall6` one word at a time into that same buffer.
By the time the write runs, the first five bytes spell **`sysca`**.

Inside a definition the seed turns each number into instructions
that push it when the word runs. Try a second file. Can the write
finish before the loop reads another word?

```forth example=seed status=5 output=hello
: echo 1 token 0 0 0 4 syscall6 ;
echo hello
0 0 0 0 0 1 syscall6
```

Once `token` reads `hello`, the code in `echo` pushes `0 0 0 4` and
calls `syscall6` without reading another word. This file prints
**`hello`**. Both files exit with status 5.

</details>

<details>
<summary>Source for lookup, immediate execution and compiling calls</summary>

```hex0 chunk=seed-dispatch
;; ----- interpret @ 0xA8  the outer loop: one token per turn
;; Read a token and look it up.  A word is executed if it is IMMEDIATE or
;; STATE is 0, and otherwise a call to it is compiled.  A token that is no
;; word must be a decimal number, which is pushed or compiled as a literal.
;; Anything else is fatal.  The end of the input exits with status 0.
;;
;; token, find and the executed word may change every scratch register, so
;; what the loop needs across a call it keeps on the return stack.
6A 00                       ; push 0
E8 28 02 00 00              ; call token (rel32 = 0x2D7 - 0xAF) ; ( -- c-addr u )
85 C0                       ; test eax, eax                 ; u = 0: the end of the input
74 48                       ; jz .eof (rel8 = 0xFB - 0xB3)
FF 36                       ; push dword [esi]              ; keep c-addr
50                          ; push eax                      ; and u, for the number and the fatal message
6A 00                       ; push 0
E8 71 02 00 00              ; call find (rel32 = 0x32E - 0xBD) ; ( c-addr u -- xt | 0 )
59                          ; pop ecx                       ; ecx = u
5F                          ; pop edi                       ; edi = c-addr
85 C0                       ; test eax, eax                 ; find leaves 0:xt or 0:0 on top
74 3C                       ; jz .number (rel8 = 0xFF - 0xC3) ; reuse the zero cell for decimal input
BD 00 90 05 08              ; mov ebp, STATE                ; base of the sysvars, after find returns
8B 5D 18                    ; mov ebx, [ebp+24]            ; LAST_FOUND, the matched header
F6 43 04 01                 ; test byte [ebx+4], 1          ; its IMMEDIATE flag
75 05                       ; jnz .execute (rel8 = 0xD6 - 0xD1)
39 55 00                    ; cmp [ebp], edx                ; STATE against the xt's zero high half
75 0B                       ; jne .compile (rel8 = 0xE1 - 0xD6)
;; .execute:
93                          ; xchg eax, ebx                 ; ebx = the xt
AD                          ; lodsd                         ; drop it before entering the word
92                          ; xchg eax, edx
AD                          ; lodsd
92                          ; xchg eax, edx                 ; TOS is as earlier tokens left it
6A 00                       ; push 0                        ; the word returns here with ret 4
FF D3                       ; call ebx
EB C7                       ; jmp interpret (rel8 = 0xA8 - 0xE1)
;; .compile:
;; The first three bytes are 6A 00 E8 (push 0, call). The displacement
;; replaces the fourth byte of the store and ends at the seventh byte.
8B 7D 10                    ; mov edi, [ebp+16]             ; HERE
C7 07 6A 00 E8 00           ; mov dword [edi], 0x00E8006A
83 C7 07                    ; add edi, 7                    ; address after the call
29 F8                       ; sub eax, edi                  ; rel32 = xt - that address
89 47 FC                    ; mov [edi-4], eax
;; .advance:
89 7D 10                    ; mov [ebp+16], edi             ; HERE follows the call or literal
AD                          ; lodsd                         ; discard the temporary cell in both cases
92                          ; xchg eax, edx
AD                          ; lodsd
92                          ; xchg eax, edx
;; .again:
EB AD                       ; jmp interpret (rel8 = 0xA8 - 0xFB)
;; .eof:
31 DB                       ; xor ebx, ebx                  ; status 0
EB 61                       ; jmp bye (rel8 = 0x160 - 0xFF)
```

</details>

### Where the first call lands

Of the seven bytes in a compiled call, `6A 00` pushes the zero high
half of the return cell. `E8` tells the processor to add the next
four bytes, the **displacement**, to the address **after** the call.
To reach `dup`, we count backward.

```text
start of twice                 0x0805A00B
after the first call           0x0805A012
code address of dup            0x08048186
target minus address after     -73356 = 0xFFFEE174 in 32 bits
first seven bytes              6A 00 E8 74 E1 FE FF
```

Check by adding the displacement to `0x0805A012` and keeping the
low 32 bits. Measuring from the start of the call sends the
processor seven bytes too far into `dup`.

<details>
<summary>Read those seven bytes from the running seed</summary>

Run this file with the seed alone and pipe its output to
`od -An -tx1`. The cell at `state 8 +` holds the address of the
newest header. Skip six fixed bytes and the five letters of `twice`.
System call 4 writes the next seven bytes to descriptor 1.

```forth example=seed status=0 hex=6a00e874e1feff
: twice dup + ;
1 state 8 + @ 11 + 7 0 0 0 4 syscall6 drop
```

</details>

## A name gets the first chance

Even `21` goes through `find`. A miss leaves zero, the starting
value for reading decimal digits. For each digit the seed computes
`10 × value + digit`, keeping the low 64 bits. Reading `2` gives 2,
then reading `1` gives 21. A non-digit ends the run with an error.

In interpret mode the number stays on the stack. In compile mode
the seed restores the stack after writing a **literal**, code that
pushes the number when the definition runs. Its 15 bytes call
`dpush` and load both halves.

<details>
<summary>Source for numbers, diagnostics and exit</summary>

```hex0 chunk=seed-numbers
;; .number:
;; edi = c-addr, ecx = u, at least 1. Start at 0 in edx:eax. For each
;; character take value * 10 + digit, wrapping past 64 bits.
57                          ; push edi                      ; keep c-addr
51                          ; push ecx                      ; and u for the fatal message
;; .digit:
0F B6 1F                    ; movzx ebx, byte [edi]         ; the next character
47                          ; inc edi
83 EB 30                    ; sub ebx, 48                   ; "0" is 48; anything below wraps to a large number
83 FB 09                    ; cmp ebx, 9
77 3B                       ; ja .unknown (rel8 = 0x148 - 0x10D) ; unsigned: not a digit
6B EA 0A                    ; imul ebp, edx, 10             ; high half * 10
6A 0A                       ; push 10
5A                          ; pop edx
F7 E2                       ; mul edx                       ; edx:eax = low half * 10
01 D8                       ; add eax, ebx                  ; + the digit
11 EA                       ; adc edx, ebp                  ; the high half: both products and the carry
49                          ; dec ecx
75 E5                       ; jnz .digit (rel8 = 0x101 - 0x11C)
5B                          ; pop ebx                       ; forget u
5B                          ; pop ebx                       ; and c-addr, leaving ecx = 0
BD 00 90 05 08              ; mov ebp, STATE                ; edx:eax = the number, already TOS
39 4D 00                    ; cmp [ebp], ecx                ; the count is now zero
74 D1                       ; je .again (rel8 = 0xF9 - 0x128) ; interpreting: it stays on the stack
;; Compiling: lay 15 bytes that push the number when the definition runs,
;;     E8 rel32    call dpush
;;     B8 imm32    mov eax, the low half
;;     BA imm32    mov edx, the high half
8B 7D 10                    ; mov edi, [ebp+16]             ; HERE
C6 07 E8                    ; mov byte [edi], 0xE8          ; E8 = call rel32
83 C7 05                    ; add edi, 5                    ; edi = the address after the call
BB 65 81 04 08              ; mov ebx, 0x08048165           ; dpush
29 FB                       ; sub ebx, edi                  ; rel32 = dpush - that address
89 5F FC                    ; mov [edi-4], ebx
C6 07 B8                    ; mov byte [edi], 0xB8          ; B8 = mov eax, imm32
47                          ; inc edi
AB                          ; stosd                         ; the low half; edi += 4
C6 07 BA                    ; mov byte [edi], 0xBA          ; BA = mov edx, imm32
47                          ; inc edi
92                          ; xchg eax, edx
AB                          ; stosd                         ; the high half
EB AA                       ; jmp .advance (rel8 = 0xF2 - 0x148)
;; .unknown:
59                          ; pop ecx                       ; ecx = u
5F                          ; pop edi                       ; edi = c-addr
;; and into fatal.

;; ----- fatal @ 0x14A  print the token, "?" and a newline; exit with status 2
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
;; and into bye.

;; ----- bye @ 0x160  exit; ebx = the status
6A 01                       ; push 1
58                          ; pop eax                       ; eax = 1: exit
CD 80                       ; int 0x80

```

</details>

Predict the exit status when you add a definition on line two.

```forth example=seed status=18
: twice dup + ;
: 21 9 ;
21 twice 0 0 0 0 0 1 syscall6
```

Line two names a word `21`. On line three the search succeeds.
That word pushes its compiled literal `9`, so `twice` gives **18**.

The seed can look up a name and call the word in one pass. In the
[library](library.md) we want to separate those steps. Once we
have the code address on the data stack, how can we run the word?
