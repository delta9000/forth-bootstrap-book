# From a file to a word

The file contains just `21 dup +`. When the seed looks up `+`,
the first three bytes in its input buffer spell something that
never appears in the file. What are those three bytes?

## Stop at the right byte

Draw three boxes for the start of the **buffer**, the space where
`token` collects a name or number. Here's the whole file with a
dot for each space and no final newline.

```text
offset  0 1 2 3 4 5 6 7
byte    2 1 · d u p · +
```

The word `key` reads one byte at a time. The word `token` skips
leading separators (byte values 1 through 32), collects bytes
above 32 and consumes the separator that ends the token. So
reading `21` uses up the space at offset 2. The next call starts
with `d`.

Write `dup` in your boxes. Now read `+`. Each call to `token`
writes from the first box, leaves the unused boxes alone and adds
no terminating zero. What do you have?

<details>
<summary>Check the three boxes</summary>

| Call | First byte | Second byte | Third byte |
|---|---|---|---|
| Read `dup` | `d` | `u` | `p` |
| Read `+` | `+` | `u` | `p` |

Only the `d` changes. The three bytes now spell **`+up`**.

</details>

How does the seed know where the name ends? The word
`token ( -- addr length )` pushes two cells, the buffer address
(`TIB`) and a byte count. The address stays the same. The count
tells `find` how many bytes to look up in the dictionary.

| Call to `token` | Bytes in use | Stack result | Next unread byte |
|---|---|---|---|
| First | `21` | `TIB 2` | `d` at 3 |
| Second | `dup` | `TIB 3` | `+` at 7 |
| Third | `+` | `TIB 1` | end |
| Fourth | none | `TIB 0` | end |

On the third call the count is 1, so `find` looks up only `+`.
Even without a final newline we get that last token before the
zero count signals end of input.

**Use the counted bytes before the next call to `token`.**
The seed makes that call whenever it reads
the [next word to run](compiler-loop.md#what-the-loop-must-leave-alone).

A lone `\` starts a comment that lasts to the end of the line.
Inside a longer token, a backslash is an ordinary byte. If a
token reaches 256 bytes, the seed exits with status 2 before lookup.

Where does `key` get those bytes? The seed opens the file named
on its command line and stores the file's number, its **file
descriptor**, in the cell `INPUT`. Each call to `key ( -- byte )`
fetches `INPUT` again, so the library can switch files between
calls. End of file, a failed read and a zero byte all give zero.

<details>
<summary>Source for key and token</summary>

Before calling `key`, `token` puts the buffer address on top of the
stack. After the call the stack holds `address byte`. To read again,
`token` discards both. To return, it replaces the byte with the count.
A count of −1 tells the reader to skip a comment. It checks the
separator after the backslash too. If that separator is a newline,
the comment has already ended.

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

</details>

## Follow the links

Go back to the moment `token` finishes reading `dup`. The stack
holds `21 TIB 3`.
`find ( addr length -- xt | 0 )` takes the top two cells and leaves
one result above 21. A match gives the word's code address, called
an **execution token** (`xt`). A miss gives zero.

Each word's **header** holds a link to the previous word, a length
and a name. `LATEST` points to the newest header. From there,
`find` follows the links, comparing lengths first, then name bytes.
The newest definition of a name wins.

Near the end of the search we reach `!`. Its one-byte name
can't match. The link takes us back 12 bytes to this header.
The first byte is the **tag**. Its low bit tells the compiler
when to run the word. The other bits tell us how to follow the
next link. Where does the code start?

```text
offset   0    1    2    3    4    5
hex     00   03   64   75   70   E8 ...
        tag  len   d    u    p   call dpush
```

The length and all three letters match. `find` saves the tag
address in `LAST_FOUND` and returns **the address just past the
name**. Two bytes for the tag and length plus three for `dup`
put the first instruction at offset 5.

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

The stack now holds `21 xt`. The seed takes the code address
off the stack and calls it, leaving 21 on top for `dup` to copy.
The next word, `+`, adds the copies.

What if we wanted a different name? The zero tag on `dup` gives
no distance. Instead, the four bytes **before** the tag hold the
previous header's full address. For `dup` that address is zero,
ending the search.

Even `21` goes through `find`. Before lookup the seed saves
`TIB` and the count on the return stack. When the search fails,
it uses that saved pair to read the digits as a decimal number,
leaving 21 on the data stack.

<details>
<summary>Source for dictionary lookup</summary>

All 20 built-in words after `dup` save four bytes each by keeping
the distance in the tag, 80 bytes in all.

The search starts at `LATEST+4`. The upper half of the `LATEST` cell
is zero, so its first byte works as a zero tag. Following the full
link at offset −4 gives the address of the newest header.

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

</details>

Change `dup` to `DUP`. Will the seed reach `+`? Run this file
with [the seed alone](start.md#try-the-first-file) and check
both the output and the exit status.

```forth example=seed status=2 output=DUP?\n
21 DUP + 0 0 0 0 0 1 syscall6
```

The length matches. The first byte differs (`44` in hex for `D`,
`64` for `d`). Lookup fails and `DUP` also fails as a decimal number.
The seed writes `DUP?` and a newline to standard output, then exits
with status 2 before reaching `+`.

## Crossing into the kernel

The seed appends the question mark and newline to `DUP` in the
buffer. System call 4, **write**, takes the file descriptor, buffer
address and byte count. The error handler puts the arguments
directly into registers. Here are the equivalent inputs to
`syscall6` for the two requests.

| Request | Stack, call number on top | What the kernel does |
|---|---|---|
| Write | `1 TIB 5 0 0 0 4` | Send five bytes to standard output (descriptor 1) |
| Exit | `2 0 0 0 0 0 1` | End the process with status 2 |

The instruction `int 0x80` transfers control to the kernel. After a
successful write, `syscall6` leaves the byte count on the stack.
Exit never returns.

<details>
<summary>Source for syscall6</summary>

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

You can now follow `dup` from three bytes in a file to a call
that copies 21. The seed can reuse the buffer as soon as it has
the code address.

Does the seed have to look up `dup` every time it runs
[`twice`](compiler-loop.md)? Once we know when the seed reads
each name, we can predict what happens when we ask it to print
`hello`. This time draw five boxes.
