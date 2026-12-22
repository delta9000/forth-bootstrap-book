# When does a word run?

Take the expression `21 dup +` and give its last two words a name. What
value is on the data stack when the seed first sees `+`?

```forth example=seed status=42
: twice dup + ;
21 twice 0 0 0 0 0 1 syscall6
```

The stack is empty. On the first line the seed writes two calls and a
return instruction. On the second line it runs them with `21` on the
stack. The program exits with status 42 and prints nothing.

## Reading a definition

The seed keeps its mode in a cell named `STATE`. The word `state` pushes
**the address** of that cell. Use `state @` to fetch its contents,
0 for interpretation or 1 for compilation. Two more cells matter here.
`LATEST` points at the newest header and `HERE` points at the first
free byte. The table measures `HERE` in bytes from its initial value,
`0x0805A000`.

| Input consumed | Mode afterward | Change in the dictionary | `HERE` offset | Data stack |
|---|---|---|---:|---|
| `: twice` | compile | 10 fixed bytes plus 5 name bytes | 15 | empty |
| `dup` | compile | append call to `dup` | 22 | empty |
| `+` | compile | append call to `+` | 29 | empty |
| `;` | interpret | append return | 32 | empty |
| `21` | interpret | none | 32 | `21` |
| `twice` | interpret | none | 32 | `42` |

The colon reads `twice` itself, links the new header to the old one, and
sets `LATEST` to the new header. Its name is already visible inside its
own definition. The semicolon has flag bit 0 set. This makes it
**immediate**, so the compiler runs it even in compile mode. It emits
`ret 4` and returns the seed to interpretation. The colon has that bit
clear, which lets a library word compile a call to `:` and build a
header when it runs.

<details>
<summary>Source for the mode cell and the two defining words</summary>

```hex0 chunk=seed-defining
;; --- state @ 0x419 --- header
EB 83 04 08 00 00 00 00     ; link  = 0x080483EB (syscall6)
00                          ; flags = 0
05                          ; nlen  = 5
73 74 61 74 65              ; name  = "state"
;; ----- state @ 0x428  ( -- addr )  the sysvar page, where the STATE cell is
E8 56 FD FF FF              ; call dpush (rel32 = 0x183 - 0x42D)
B8 00 90 05 08              ; mov eax, STATE
31 D2                       ; xor edx, edx
C2 04 00                    ; ret 4

;; --- ; @ 0x437 --- header  IMMEDIATE
19 84 04 08 00 00 00 00     ; link  = 0x08048419 (state)
01                          ; flags = 1 (IMMEDIATE)
01                          ; nlen  = 1
3B                          ; name  = ";"
;; ----- semicolon @ 0x442  ( -- )  end a definition
;; Lays the return, C2 04 00 = ret 4, at HERE, and sets STATE to 0.
8B 3D 10 90 05 08           ; mov edi, [HERE]
66 C7 07 C2 04              ; mov word [edi], 0x04C2        ; C2 04
C6 47 02 00                 ; mov byte [edi+2], 0           ; 00
83 05 10 90 05 08 03        ; add dword [HERE], 3
83 25 00 90 05 08 00        ; and dword [STATE], 0          ; interpreting
C2 04 00                    ; ret 4

;; --- : @ 0x462 --- header
37 84 04 08 00 00 00 00     ; link  = 0x08048437 (;)
00                          ; flags = 0
01                          ; nlen  = 1
3A                          ; name  = ":"
;; ----- colon @ 0x46D  ( "name" -- )  start a definition
;; Reads a token and lays a header for it at HERE: the link to the header
;; that was LATEST, flags 0, the length and the name.  LATEST becomes the
;; new header at once, so a word can be found inside its own definition.
;; HERE ends up after the name, where the code will go, and STATE is 1.
;; Every byte of the header is written, the zeros too: the library may
;; have used the memory at HERE before.  At the end of the input the name
;; is empty.
6A 00                       ; push 0
E8 D5 FE FF FF              ; call token (rel32 = 0x349 - 0x474) ; ( -- c-addr u )
89 C1                       ; mov ecx, eax                  ; ecx = u
8B 3D 10 90 05 08           ; mov edi, [HERE]               ; edi = the new header
89 F8                       ; mov eax, edi
87 05 08 90 05 08           ; xchg eax, [LATEST]            ; LATEST = the new header; eax = the one before
AB                          ; stosd                         ; link, low half
31 C0                       ; xor eax, eax
AB                          ; stosd                         ; link, high half: 0
AA                          ; stosb                         ; flags: 0
89 C8                       ; mov eax, ecx
AA                          ; stosb                         ; nlen
56                          ; push esi                      ; movsb needs esi
8B 36                       ; mov esi, [esi]                ; esi = c-addr
F3 A4                       ; rep movsb                     ; the name: ecx bytes; ecx ends as 0
5E                          ; pop esi
89 3D 10 90 05 08           ; mov [HERE], edi               ; the first byte after the name
41                          ; inc ecx                       ; ecx = 1
89 0D 00 90 05 08           ; mov [STATE], ecx              ; compiling
83 C6 08                    ; add esi, 8                    ; forget c-addr,
E9 15 FD FF FF              ; jmp drop (rel32 = 0x1BC - 0x4A7) ; and drop u: the stack is as it was
```

</details>

## What the loop must leave alone

**When a word starts running, it sees exactly the data stack left by
the previous operations.** To see why this takes work, follow the
second line just after `21`. While looking up `twice`, the loop uses
the data stack too.

| Step | Data stack, top at right |
|---|---|
| Before reading the name | `21` |
| After `token` | `21 TIB 5` |
| After `find` | `21 0x0805A00F` |
| After saving the code address in `ebx` and dropping it from the stack | `21` |
| Inside `twice` after `dup` | `21 21` |
| Inside `twice` after `+` | `42` |

Leaving the address on the stack would double the address. Compiling
a call or a number must also leave the stack as it found it. The
library will keep addresses on the data stack across several tokens,
then use them to fill gaps in the code.

<details>
<summary>Source for lookup, immediate execution and compiling calls</summary>

```hex0 chunk=seed-dispatch
;; ----- interpret @ 0xAE  the outer loop: one token per turn
;; Read a token and look it up.  A word is executed if it is IMMEDIATE or
;; STATE is 0, and otherwise a call to it is compiled.  A token that is no
;; word must be a decimal number, which is pushed or compiled as a literal.
;; Anything else is fatal.  The end of the input exits with status 0.
;;
;; token, find and the executed word may change every scratch register, so
;; what the loop needs across a call it keeps on the return stack.
6A 00                       ; push 0
E8 94 02 00 00              ; call token (rel32 = 0x349 - 0xB5) ; ( -- c-addr u )
85 C0                       ; test eax, eax                 ; u = 0: the end of the input
74 4F                       ; jz .eof (rel8 = 0x108 - 0xB9)
FF 36                       ; push dword [esi]              ; keep c-addr
50                          ; push eax                      ; and u, for the number and the fatal message
6A 00                       ; push 0
E8 F6 02 00 00              ; call find (rel32 = 0x3B9 - 0xC3) ; ( c-addr u -- xt | 0 )
93                          ; xchg eax, ebx                 ; ebx = the xt, or 0
AD                          ; lodsd                         ; drop find's result: pop the low half
92                          ; xchg eax, edx                 ;   park it in edx
AD                          ; lodsd                         ;   pop the high half
92                          ; xchg eax, edx                 ;   edx:eax = TOS, as earlier tokens left it
59                          ; pop ecx                       ; ecx = u
5F                          ; pop edi                       ; edi = c-addr
85 DB                       ; test ebx, ebx
74 3E                       ; jz .number (rel8 = 0x10C - 0xCE) ; not a word
8B 2D 18 90 05 08           ; mov ebp, [LAST_FOUND]         ; the header find matched
F6 45 08 01                 ; test byte [ebp+8], 1          ; its IMMEDIATE flag
75 09                       ; jnz .execute (rel8 = 0xE3 - 0xDA)
83 3D 00 90 05 08 00        ; cmp dword [STATE], 0
75 06                       ; jne .compile (rel8 = 0xE9 - 0xE3)
;; .execute:
6A 00                       ; push 0                        ; the word returns here with ret 4
FF D3                       ; call ebx
EB C5                       ; jmp interpret (rel8 = 0xAE - 0xE9)
;; .compile:
;; Lay "push 0" and "call xt" at HERE: 6A 00 E8 rel32, seven bytes.
8B 3D 10 90 05 08           ; mov edi, [HERE]
66 C7 07 6A 00              ; mov word [edi], 0x006A        ; 6A 00 = push 0
C6 47 02 E8                 ; mov byte [edi+2], 0xE8        ; E8 = call rel32
83 C7 07                    ; add edi, 7                    ; edi = the address after the call
29 FB                       ; sub ebx, edi                  ; rel32 = xt - that address
89 5F FC                    ; mov [edi-4], ebx
;; .advance:
89 3D 10 90 05 08           ; mov [HERE], edi               ; HERE = the end of what was laid
;; .again:
EB A6                       ; jmp interpret (rel8 = 0xAE - 0x108)
;; .eof:
31 DB                       ; xor ebx, ebx                  ; status 0
EB 72                       ; jmp bye (rel8 = 0x17E - 0x10C)
```

</details>

### Where the first call lands

A compiled call takes seven bytes. `6A 00` pushes the high half of the
return cell. `E8` tells the processor to add the following four-byte
displacement to the address **after** the call. The displacement can
point backward, as it does for `dup`.

```text
start of twice                 0x0805A00F
after the first call           0x0805A016
code address of dup            0x080481A6
target minus address after     -73328 = 0xFFFEE190 in 32 bits
first seven bytes              6A 00 E8 90 E1 FE FF
```

To check the subtraction, add the displacement back to `0x0805A016`,
keeping the low 32 bits. If the compiler subtracted `0x0805A00F`
instead, the processor would land seven bytes too far into `dup`.

## A name gets the first chance

Only a failed lookup reaches the decimal parser. It starts at zero and
replaces the value with `10 × value + digit` for each ASCII digit,
keeping the low 64 bits. The seed accepts unsigned decimal text.
An unrecognized `-5` or `0x41` takes the same fatal path as an unknown
name.

In interpret mode the number stays on the stack. In compile mode the
seed writes a **literal**, code that will push the value when the
definition runs. The seed then restores the old stack. This literal
takes 15 bytes to call `dpush` and load the two halves. The contract
in `seed/SPEC.md` section 8 allows up to 18. The seven-byte call to a
dictionary word and the three-byte return are fixed because the
library emits those sequences too.

<details>
<summary>Source for numbers, diagnostics and exit</summary>

```hex0 chunk=seed-numbers
;; .number:
;; edi = c-addr, ecx = u, at least 1.  The value is built in ebp:eax, as
;; value * 10 + digit for each character, wrapping past 64 bits.
57                          ; push edi                      ; keep c-addr
51                          ; push ecx                      ; and u for the fatal message
E8 70 00 00 00              ; call dpush (rel32 = 0x183 - 0x113) ; make room: the number becomes TOS
31 C0                       ; xor eax, eax                  ; low half of the value
31 ED                       ; xor ebp, ebp                  ; high half
;; .digit:
0F B6 1F                    ; movzx ebx, byte [edi]         ; the next character
47                          ; inc edi
83 EB 30                    ; sub ebx, 48                   ; "0" is 48; anything below wraps to a large number
83 FB 09                    ; cmp ebx, 9
77 43                       ; ja .unknown (rel8 = 0x166 - 0x123) ; unsigned: not a digit
6B ED 0A                    ; imul ebp, ebp, 10             ; high half * 10
6A 0A                       ; push 10
5A                          ; pop edx
F7 E2                       ; mul edx                       ; edx:eax = low half * 10
01 D8                       ; add eax, ebx                  ; + the digit
11 EA                       ; adc edx, ebp                  ; the high half: both products and the carry
89 D5                       ; mov ebp, edx
49                          ; dec ecx
75 E3                       ; jnz .digit (rel8 = 0x117 - 0x134)
59                          ; pop ecx                       ; forget u
59                          ; pop ecx                       ; and c-addr
83 3D 00 90 05 08 00        ; cmp dword [STATE], 0          ; edx:eax = the number, already TOS
74 C7                       ; je .again (rel8 = 0x106 - 0x13F) ; interpreting: it stays on the stack
;; Compiling: lay 15 bytes that push the number when the definition runs,
;;     E8 rel32    call dpush
;;     B8 imm32    mov eax, the low half
;;     BA imm32    mov edx, the high half
8B 3D 10 90 05 08           ; mov edi, [HERE]
C6 07 E8                    ; mov byte [edi], 0xE8          ; E8 = call rel32
83 C7 05                    ; add edi, 5                    ; edi = the address after the call
BB 83 81 04 08              ; mov ebx, 0x08048183           ; dpush
29 FB                       ; sub ebx, edi                  ; rel32 = dpush - that address
89 5F FC                    ; mov [edi-4], ebx
C6 07 B8                    ; mov byte [edi], 0xB8          ; B8 = mov eax, imm32
47                          ; inc edi
AB                          ; stosd                         ; the low half; edi += 4
C6 07 BA                    ; mov byte [edi], 0xBA          ; BA = mov edx, imm32
47                          ; inc edi
92                          ; xchg eax, edx
AB                          ; stosd                         ; the high half
AD                          ; lodsd                         ; drop the number: compiling leaves
92                          ; xchg eax, edx                 ;   the data stack as it was
AD                          ; lodsd
92                          ; xchg eax, edx
EB 9A                       ; jmp .advance (rel8 = 0x100 - 0x166)
;; .unknown:
59                          ; pop ecx                       ; ecx = u
5F                          ; pop edi                       ; edi = c-addr
;; and into fatal.

;; ----- fatal @ 0x168  print the token, "?" and a newline; exit with status 2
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

;; ----- bye @ 0x17E  exit; ebx = the status
6A 01                       ; push 1
58                          ; pop eax                       ; eax = 1: exit
CD 80                       ; int 0x80

```

</details>

**Try a changed input.** Which line supplies the argument to `twice`
now? Predict the exit status before you run it.

```forth example=seed status=18
: twice dup + ;
: 21 9 ;
21 twice 0 0 0 0 0 1 syscall6
```

<details>
<summary>Check your prediction</summary>

The second line defines a word named `21`. On the third line the
dictionary search succeeds, so that word pushes its compiled literal
`9`. The result is `18`. Move the definition of `21` after `syscall6`
and the program exits with 42 before it ever reads that definition.

</details>

At end of input the seed exits with status 0 even if `STATE` still says
compile. A file ending in `: twice dup +` can therefore appear to
succeed. The call and the checked result matter. In the
[library](library.md) the same compiler starts constructing the words
that will take over its own job.
