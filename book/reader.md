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

Each call to `key ( -- byte )` fetches `INPUT` afresh and requests one byte.
This lets the library switch files between calls and resume the old
one at the next unread byte. The seed uses zero for end of input.
A failed read or a zero byte looks the same, so use text without
embedded zeros.

<details>
<summary>Source for getc, key and token</summary>

`token` saves the old top of the stack once. Each time it needs a byte,
`getc` saves the buffer address and length, calls `key` and discards
the extra stack slot while keeping the byte in `eax`. The library can
install a jump at the entry to `key`, so the same reader later works
on included files.

```hex0 chunk=seed-getc
;; ----- getc @ 0x16E  read one byte through key, preserving token's cursor
;; token has already saved the caller's TOS. Discard the extra stack slot
;; key made and keep its byte in edx:eax, including its zero high half.
;; The library may replace key. Keep both live registers across that call.
57                          ; push edi                       ; TIB
51                          ; push ecx                       ; length
6A 00                       ; push 0
E8 37 01 00 00              ; call key (rel32 = 0x2AE - 0x177)
59                          ; pop ecx
5F                          ; pop edi
83 C6 08                    ; add esi, 8
C3                          ; ret
```

```hex0 chunk=seed-token
;; --- key @ 0x2A5 --- header
92 82 04 08                 ; link  = 0x08048292 (0=)
00                          ; flags = 0
03                          ; nlen  = 3
6B 65 79                    ; name  = "key"
;; ----- key @ 0x2AE  ( -- c )  the next byte of the input; 0 at its end
;; One read of one byte from the descriptor in INPUT, fetched on every
;; call; nothing is buffered or remembered.  The byte is read into a zero
;; pushed on the return stack, so the end of the file and a failed read
;; both leave 0.  The kernel need not keep esi, so it is saved.
;; The library overwrites this word's first five bytes, the call below,
;; with a jump to its own key.
E8 B2 FE FF FF              ; call dpush (rel32 = 0x165 - 0x2B3)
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
99                          ; cdq                           ; eax is in 0..255
C2 04 00                    ; ret 4

;; --- token @ 0x2CC --- header
A5 82 04 08                 ; link  = 0x080482A5 (key)
00                          ; flags = 0
05                          ; nlen  = 5
74 6F 6B 65 6E              ; name  = "token"
;; ----- token @ 0x2D7  ( -- c-addr u )  read the next token into TIB
;; Bytes 1 to 32 are whitespace and 0 is the end of the input.  Leading
;; whitespace is skipped; then bytes above 32 are collected up to the next
;; whitespace byte, which is consumed, or the end.  u = 0 means the input
;; has ended.  A token that is the single character "\" starts a comment:
;; the rest of its line is skipped and reading starts again.  A token of
;; 256 bytes is fatal.
;;
;; Save the old top once. The two cells token adds to the stack leave
;; room for the saved top and for key's temporary push. getc keeps the
;; byte in eax and preserves edi (the buffer) and ecx (the length).
E8 89 FE FF FF              ; call dpush (rel32 = 0x165 - 0x2DC)
BF 30 90 05 08              ; mov edi, TIB
;; .restart:
31 C9                       ; xor ecx, ecx                  ; nothing collected
;; .next:
E8 86 FE FF FF              ; call getc (rel32 = 0x16E - 0x2E8)
3C 20                       ; cmp al, 32
77 2B                       ; ja .store (rel8 = 0x317 - 0x2EC) ; unsigned: a token byte
85 C9                       ; test ecx, ecx                 ; whitespace or the end: is there a token?
75 04                       ; jnz .end (rel8 = 0x2F4 - 0x2F0) ; yes, and this byte ends it
85 C0                       ; test eax, eax
75 EF                       ; jnz .next (rel8 = 0x2E3 - 0x2F4) ; leading whitespace: skip it
;; .end:
83 F9 01                    ; cmp ecx, 1
75 14                       ; jne .return (rel8 = 0x30D - 0x2F9)
80 3F 5C                    ; cmp byte [edi], 0x5C          ; a lone backslash
75 0F                       ; jne .return (rel8 = 0x30D - 0x2FE)
;; .comment:
;; If the byte that ended the backslash was the line feed, the comment
;; is over already.
3C 0A                       ; cmp al, 10                    ; line feed
74 DF                       ; je .restart (rel8 = 0x2E1 - 0x302)
85 C0                       ; test eax, eax                 ; end of input
74 DB                       ; je .restart (rel8 = 0x2E1 - 0x306)
E8 63 FE FF FF              ; call getc (rel32 = 0x16E - 0x30B)
EB F1                       ; jmp .comment (rel8 = 0x2FE - 0x30D)
;; .return:
97                          ; xchg eax, edi                 ; edx:eax = 0:TIB
E8 52 FE FF FF              ; call dpush (rel32 = 0x165 - 0x313)
91                          ; xchg eax, ecx                 ; edx:eax = 0:u
C2 04 00                    ; ret 4
;; .store:
88 04 0F                    ; mov [edi+ecx], al
41                          ; inc ecx
84 ED                       ; test ch, ch                   ; first nonzero at 256, with ecx = 256
74 C4                       ; jz .next (rel8 = 0x2E3 - 0x31F)
E9 26 FE FF FF              ; jmp fatal (rel32 = 0x14A - 0x324)

```

</details>

Bytes 1 through 32 separate tokens. `token` skips leading separators,
collects bytes above 32 and consumes the first separator after the
token. Here is our eight-byte file with a dot marking each space.
There is no final newline. Offsets count bytes from the start.

```text
offset  0 1 2 3 4 5 6 7
byte    2 1 · d u p · +
```

Suppose you have one area of memory, a **buffer**, to reuse for
each token. After reading `dup`, its first three bytes spell `dup`.
The next token overwrites the first byte with `+`. Now they spell
`+up`. What could you hand to `find` along with the buffer's address
so it knows where to stop?

The seed hands it a byte count. Read `token ( -- addr length )` as
two outputs, with the length on top. In the trace, `TIB` stands for
the address of the buffer. Each row shows only the two new cells.

| Call to `token` | Bytes in use | Stack result | Next unread byte |
|---|---|---|---|
| First | `21` | `TIB 2` | `d` at 3 |
| Second | `dup` | `TIB 3` | `+` at 7 |
| Third | `+` | `TIB 1` | end |
| Fourth | none | `TIB 0` | end |

**Use only the counted bytes, before the next call overwrites them.**
Even at the end, `token` returns two cells. The zero length tells the
caller to stop.

A token consisting of a single `\` discards the rest of its line.
If the line feed itself ended that token, the next line is already
ready to read. A backslash joined to another character is part of a
name. Parenthesized comments come later in the library.

## Follow the links

A dictionary **header** holds the information for finding a word.
Right after the header comes the code. Its address is the word's
**execution token** (`xt`). Read `find ( addr length -- xt | 0 )`
as “take the pair from `token` and return the code address or zero.”
Zero means no match.

| Offset from the header | Size | Meaning for `dup` |
|---|---:|---|
| 0 | 4 bytes | Link to the previous header, zero here |
| 4 | 1 byte | Flags, all clear |
| 5 | 1 byte | Name length 3 |
| 6 | 3 bytes | `64 75 70` in hex, the bytes of `dup` |
| 9 | 5 bytes | First instruction, a call to `dpush` |

Why four bytes for a link when a cell takes eight? Every header
address fits in an i386 pointer. Using four bytes per link saves
84 bytes across the 21 built-in words. Try reading the first eight
bytes of the header on paper, as `@` would do.

```text
link          flags  length  d   u
00 00 00 00   00     03      64  75
```

The link is zero but the whole cell is nonzero. Following the chain
requires reading just the four link bytes or keeping only the low
32 bits of the cell.

The cell `LATEST` holds the newest header's address. `find` checks
the length first and then compares every name byte. A mismatch sends
it down the link to the next older header. The first match wins, so a
new definition can reuse a name.

For `dup` the search goes all the way to the oldest header at
`0x0804817D`. The seed saves that address in `LAST_FOUND` so the
caller can inspect the flags. The address that `find` returns is
`0x0804817D + 6 + 3`, or `0x08048186`, where the code begins.
The formula `xt = header + 6 + length` works for all 21 built-in words
and the words the seed adds. Only a hit gives `LAST_FOUND` meaning for
this lookup.

<details>
<summary>Source for dictionary lookup</summary>

```hex0 chunk=seed-find
;; --- find @ 0x324 --- header
CC 82 04 08                 ; link  = 0x080482CC (token)
00                          ; flags = 0
04                          ; nlen  = 4
66 69 6E 64                 ; name  = "find"
;; ----- find @ 0x32E  ( c-addr u -- xt | 0 )  look a name up
;; Walks the chain from LATEST.  The first header whose nlen is u and
;; whose name equals the u bytes at c-addr is the hit: its address goes
;; into LAST_FOUND and its xt is the result.  Flags play no part.
;; The walk starts with ebx pointing at the LATEST cell itself, which is
;; read as if it were a link field: both start with a 4-byte address.
;; The library overwrites this word's first five bytes with a jump to its
;; own find; no label lies inside them.
56                          ; push esi                      ; cmpsb needs esi
8B 2E                       ; mov ebp, [esi]                ; ebp = c-addr
BB 08 90 05 08              ; mov ebx, LATEST               ; the address of the first link
;; .next:
8B 1B                       ; mov ebx, [ebx]                ; follow the link
85 DB                       ; test ebx, ebx
74 19                       ; jz .done (rel8 = 0x355 - 0x33C) ; the end of the chain: the result is 0
8D 7B 06                    ; lea edi, [ebx+6]              ; edi = the header's name
89 EE                       ; mov esi, ebp                  ; esi = c-addr
0F B6 4B 05                 ; movzx ecx, byte [ebx+5]       ; ecx = nlen
39 C1                       ; cmp ecx, eax                  ; against u
75 ED                       ; jne .next (rel8 = 0x336 - 0x349)
F3 A6                       ; repe cmpsb                    ; compare ecx bytes; with ecx = 0 it does nothing and the flags still say equal
75 E9                       ; jne .next (rel8 = 0x336 - 0x34D)
89 1D 18 90 05 08           ; mov [LAST_FOUND], ebx         ; the header
89 FB                       ; mov ebx, edi                  ; edi has passed the name: it is the xt
;; .done:
93                          ; xchg eax, ebx                 ; the xt, or 0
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

The length still matches, but uppercase `D` is byte `44` in hex and
lowercase `d` is `64`. `find` returns zero and `DUP` fails as a
decimal number. The seed writes `DUP?` and a newline to standard
output, then exits with status 2. It never reaches `+`.

The one-byte length field can hold at most 255. As soon as the reader
collects a 256th byte it reports those 256 bytes followed by the same
question mark and newline. That explains why `TIB` needs 258 bytes.

## Crossing into the kernel

The seed appends a question mark and newline to `DUP` in the buffer
and sends those five bytes with system call 4, **write**. We could
make the same request from Forth. Compare these inputs to `syscall6`.

| Request | Stack, call number on top | What the kernel does |
|---|---|---|
| Write | `1 TIB 5 0 0 0 4` | Send five bytes to standard output (descriptor 1) |
| Exit | `42 0 0 0 0 0 1` | End the process with status 42 |

The instruction `int 0x80` transfers control to the kernel. A
successful write returns the number of bytes written, which
`syscall6` leaves on the stack. Exit never returns.

For calls that do return, the seed must restore `esi`. The kernel
takes the fourth argument in that register, which normally points
into the data stack. Each argument crosses as its low 32 bits. The
result crosses back with its sign bit copied into all 32 high bits.
An error such as `0xFFFFFFFF` therefore stays negative when the
library tests the 64-bit cell.

<details>
<summary>Source for syscall6</summary>

```hex0 chunk=seed-syscall
;; --- syscall6 @ 0x35F --- header
24 83 04 08                 ; link  = 0x08048324 (find)
00                          ; flags = 0
08                          ; nlen  = 8
73 79 73 63 61 6C 6C 36     ; name  = "syscall6"
;; ----- syscall6 @ 0x36D  ( a b c d e f n -- r )  int 0x80, call number n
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
