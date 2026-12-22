# From a file to a word

In a file containing `21 dup +`, how does the seed get from the letter
`d` to the code for `dup`? Three words divide the work. `key` reads a
byte. `token` collects the bytes of a name or number. `find` searches
the dictionary for that spelling.

## Stop at the right byte

The seed opens the file named on its command line. If the name is
missing or the open fails, the seed exits silently with status 1.
It keeps the number of the open file, the **descriptor**, in a cell
called `INPUT`. Why require a file? On builder-hex0, descriptor 0
carries commands from the disk and has no ordinary end of file.

Each call to `key` fetches `INPUT` afresh and requests one byte.
This lets the library switch files between calls and resume the old
one at the next unread byte. The seed uses zero for end of input.
A failed read or a zero byte looks the same, so use text without
embedded zeros.

<details>
<summary>Source for getc, key and token</summary>

`getc` hands the byte to `token` in `ebx` and restores the data stack.
It calls through the public entry to `key`. The library can install a
jump there, so this same code later reads from included files.

```hex0 chunk=seed-getc
;; ----- getc @ 0x18C  ebx = the next input byte, 0 at the end; for token
;; The byte comes through key's execution token, called as a dictionary
;; word, so that it comes from the library's key once that has replaced
;; this one.  The data stack and TOS are as before; ecx, edi and ebp are
;; lost.
6A 00                       ; push 0
E8 88 01 00 00              ; call key (rel32 = 0x31B - 0x193) ; ( -- c )
93                          ; xchg eax, ebx                 ; ebx = c
AD                          ; lodsd                         ; drop c
92                          ; xchg eax, edx
AD                          ; lodsd
92                          ; xchg eax, edx
C3                          ; ret

```

```hex0 chunk=seed-token
;; --- key @ 0x30E --- header
F7 82 04 08 00 00 00 00     ; link  = 0x080482F7 (0=)
00                          ; flags = 0
03                          ; nlen  = 3
6B 65 79                    ; name  = "key"
;; ----- key @ 0x31B  ( -- c )  the next byte of the input; 0 at its end
;; One read of one byte from the descriptor in INPUT, fetched on every
;; call; nothing is buffered or remembered.  The byte is read into a zero
;; pushed on the return stack, so the end of the file and a failed read
;; both leave 0.  The kernel need not keep esi, so it is saved.
;; The library overwrites this word's first five bytes, the call below,
;; with a jump to its own key.
E8 63 FE FF FF              ; call dpush (rel32 = 0x183 - 0x320)
56                          ; push esi                      ; save the data-stack pointer
6A 00                       ; push 0                        ; where the byte goes
89 E1                       ; mov ecx, esp                  ; buffer
8B 1D 20 90 05 08           ; mov ebx, [INPUT]              ; descriptor
6A 01                       ; push 1
5A                          ; pop edx                       ; count 1
6A 03                       ; push 3
58                          ; pop eax                       ; eax = 3: read
CD 80                       ; int 0x80
58                          ; pop eax                       ; the byte, or 0
5E                          ; pop esi
31 D2                       ; xor edx, edx
C2 04 00                    ; ret 4

;; --- token @ 0x33A --- header
0E 83 04 08 00 00 00 00     ; link  = 0x0804830E (key)
00                          ; flags = 0
05                          ; nlen  = 5
74 6F 6B 65 6E              ; name  = "token"
;; ----- token @ 0x349  ( -- c-addr u )  read the next token into TIB
;; Bytes 1 to 32 are whitespace and 0 is the end of the input.  Leading
;; whitespace is skipped; then bytes above 32 are collected up to the next
;; whitespace byte, which is consumed, or the end.  u = 0 means the input
;; has ended.  A token that is the single character "\" starts a comment:
;; the rest of its line is skipped and reading starts again.  A token of
;; 256 bytes is fatal.
;;
;; ecx counts the bytes collected and ebx is the byte just read.  getc
;; loses ecx, so it is saved around the call.
;; .restart:
31 C9                       ; xor ecx, ecx                  ; nothing collected
;; .next:
51                          ; push ecx
E8 3B FE FF FF              ; call getc (rel32 = 0x18C - 0x351) ; ebx = the next byte
59                          ; pop ecx
83 FB 20                    ; cmp ebx, 32
77 3B                       ; ja .store (rel8 = 0x392 - 0x357) ; unsigned: a token byte
85 C9                       ; test ecx, ecx                 ; whitespace or the end: is there a token?
75 04                       ; jnz .end (rel8 = 0x35F - 0x35B) ; yes, and this byte ends it
85 DB                       ; test ebx, ebx
75 EC                       ; jnz .next (rel8 = 0x34B - 0x35F) ; leading whitespace: skip it
;; .end:
;; ecx = the length, 0 only at the end of the input; ebx = the byte that
;; ended the token.
83 F9 01                    ; cmp ecx, 1
75 19                       ; jne .return (rel8 = 0x37D - 0x364)
80 3D 30 90 05 08 5C        ; cmp byte [TIB], 0x5C          ; 5C = "\"
75 10                       ; jne .return (rel8 = 0x37D - 0x36D)
;; .comment:
;; Skip to the end of the line.  If the byte that ended the "\" was the
;; line feed itself, the comment is over already.
83 FB 0A                    ; cmp ebx, 10                   ; line feed
74 D7                       ; je .restart (rel8 = 0x349 - 0x372)
85 DB                       ; test ebx, ebx                 ; the end of the input
74 D3                       ; je .restart (rel8 = 0x349 - 0x376) ; key gives 0 again, so u = 0
E8 11 FE FF FF              ; call getc (rel32 = 0x18C - 0x37B)
EB F0                       ; jmp .comment (rel8 = 0x36D - 0x37D)
;; .return:
E8 01 FE FF FF              ; call dpush (rel32 = 0x183 - 0x382)
B8 30 90 05 08              ; mov eax, TIB                  ; c-addr
31 D2                       ; xor edx, edx
E8 F5 FD FF FF              ; call dpush (rel32 = 0x183 - 0x38E)
91                          ; xchg eax, ecx                 ; eax = u; edx is still 0
C2 04 00                    ; ret 4
;; .store:
88 99 30 90 05 08           ; mov byte [TIB+ecx], bl
41                          ; inc ecx
81 F9 00 01 00 00           ; cmp ecx, 256
72 AA                       ; jb .next (rel8 = 0x34B - 0x3A1)
BF 30 90 05 08              ; mov edi, TIB                  ; 256 bytes: print them and stop
E9 BD FD FF FF              ; jmp fatal (rel32 = 0x168 - 0x3AB)

```

</details>

Bytes 1 through 32 separate tokens. `token` skips leading separators,
collects bytes above 32 in a shared buffer called `TIB`, and consumes
the first separator after the token. Trace a file containing exactly
these eight bytes, without a final newline.

```text
offset  0 1 2 3 4 5 6 7
byte    2 1   d u p   +
```

| Call to `token` | Bytes in use | Stack result | Next unread byte |
|---|---|---|---|
| First | `21` | `TIB 2` | `d` at 3 |
| Second | `dup` | `TIB 3` | `+` at 7 |
| Third | `+` | `TIB 1` | end |
| Fourth | none | `TIB 0` | end |

`TIB` in the stack column means the buffer's address. **The length
selects the valid bytes, and the next call can overwrite them.**
After `+` the old `u` and `p` can still be in memory. A reader that
kept going until it saw a zero byte could accidentally look for `+up`.

A token consisting of a single `\` discards the rest of its line.
If the line feed itself ended that token, the next line is already
ready to read. A backslash joined to another character is part of a
name. Parenthesized comments come later in the library.

## Follow the links

A dictionary **header** holds the information for finding a word.
The instructions begin at the very next byte. Their address is the
word's **execution token**, abbreviated `xt`.

| Offset from the header | Size | Meaning for `dup` |
|---|---:|---|
| 0 | 8 bytes | Link to the previous header, zero here |
| 8 | 1 byte | Flags, all clear |
| 9 | 1 byte | Name length 3 |
| 10 | 3 bytes | `64 75 70` in hex, the bytes of `dup` |
| 13 | 5 bytes | First instruction, a call to `dpush` |

The cell `LATEST` holds the newest header's address. `find` checks
the length first and then compares every name byte. A mismatch sends
it down the link to the next older header. The first match wins, so a
new definition can reuse a name.

For `dup` the search goes all the way to the oldest header at
`0x08048199`. The seed saves that address in `LAST_FOUND` so the
caller can inspect the flags. The address that `find` returns is
`0x08048199 + 10 + 3`, or `0x080481A6`, where the code begins.
The formula `xt = header + 10 + length`
works for all 21 built-in words and the words the seed adds.
A miss returns zero. Only a hit gives `LAST_FOUND` meaning for this
lookup.

<details>
<summary>Source for dictionary lookup</summary>

```hex0 chunk=seed-find
;; --- find @ 0x3AB --- header
3A 83 04 08 00 00 00 00     ; link  = 0x0804833A (token)
00                          ; flags = 0
04                          ; nlen  = 4
66 69 6E 64                 ; name  = "find"
;; ----- find @ 0x3B9  ( c-addr u -- xt | 0 )  look a name up
;; Walks the chain from LATEST.  The first header whose nlen is u and
;; whose name equals the u bytes at c-addr is the hit: its address goes
;; into LAST_FOUND and its xt is the result.  Flags play no part.
;; The walk starts with ebx pointing at the LATEST cell itself, which is
;; read as if it were a link field: a header's link is its first cell.
;; The library overwrites this word's first five bytes with a jump to its
;; own find; no label lies inside them.
56                          ; push esi                      ; cmpsb needs esi
8B 2E                       ; mov ebp, [esi]                ; ebp = c-addr
BB 08 90 05 08              ; mov ebx, LATEST               ; the address of the first link
;; .next:
8B 1B                       ; mov ebx, [ebx]                ; follow the link
85 DB                       ; test ebx, ebx
74 19                       ; jz .done (rel8 = 0x3E0 - 0x3C7) ; the end of the chain: the result is 0
8D 7B 0A                    ; lea edi, [ebx+10]             ; edi = the header's name
89 EE                       ; mov esi, ebp                  ; esi = c-addr
0F B6 4B 09                 ; movzx ecx, byte [ebx+9]       ; ecx = nlen
39 C1                       ; cmp ecx, eax                  ; against u
75 ED                       ; jne .next (rel8 = 0x3C1 - 0x3D4)
F3 A6                       ; repe cmpsb                    ; compare ecx bytes; with ecx = 0 it does nothing and the flags still say equal
75 E9                       ; jne .next (rel8 = 0x3C1 - 0x3D8)
89 1D 18 90 05 08           ; mov [LAST_FOUND], ebx         ; the header
89 FB                       ; mov ebx, edi                  ; edi has passed the name: it is the xt
;; .done:
89 D8                       ; mov eax, ebx                  ; the xt, or 0
31 D2                       ; xor edx, edx
5E                          ; pop esi
83 C6 08                    ; add esi, 8                    ; two cells in, one out
C2 04 00                    ; ret 4

```

</details>

**Try a changed spelling.** What happens to the addition in this
complete file?

```forth example=seed status=2 output=DUP?\n
21 DUP + 0 0 0 0 0 1 syscall6
```

<details>
<summary>Check your prediction</summary>

The length still matches, but uppercase `D` is byte `44` in hex and
lowercase `d` is `64`. `find` returns zero and `DUP` fails as a
decimal number. The seed writes `DUP?` and a newline to standard
output, then exits with status 2. It never reaches `+`.

The one-byte length field can hold at most 255. As soon as the reader collects
a 256th byte it reports those 256 bytes followed by the same question
mark and newline. That explains why `TIB` needs 258 bytes.

</details>

## Crossing into the kernel

The tail of a successful example has a purpose. `syscall6` takes six
argument cells and a call number, with the call number on top. The
instruction `int 0x80` transfers control to the kernel. For the exit
request, the stack ends in `42 0 0 0 0 0 1`. The kernel sees call 1,
status 42 and five unused arguments. Exit never returns.

For calls that do return, the seed must restore `esi`. The kernel
takes the fourth argument in that register, which normally points
into the data stack. Each argument crosses as its low 32 bits. The
result crosses back with its sign bit copied into all 32 high bits.
An error such as `0xFFFFFFFF` therefore stays negative when the
library tests the 64-bit cell.

<details>
<summary>Source for syscall6</summary>

```hex0 chunk=seed-syscall
;; --- syscall6 @ 0x3EB --- header
AB 83 04 08 00 00 00 00     ; link  = 0x080483AB (find)
00                          ; flags = 0
08                          ; nlen  = 8
73 79 73 63 61 6C 6C 36     ; name  = "syscall6"
;; ----- syscall6 @ 0x3FD  ( a b c d e f n -- r )  int 0x80, call number n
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
99                          ; cdq                           ; edx = eax's sign bit, 32 times
C2 04 00                    ; ret 4

```

</details>

The input and lookup rules are in `seed/SPEC.md` sections 6–7.
Once `find` has answered, [the outer loop](compiler-loop.md) must
decide whether to call the word now or save a call for later.
