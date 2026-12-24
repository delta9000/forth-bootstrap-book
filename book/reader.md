# From text to a word

In `21 dup +`, `dup` starts at the fourth byte of our text.
How does the sector get from there to the code that copies 21?

```forth example=sector stack=42
21 dup +
```

Save it as `copy.fth` and run `python3 boot/lesson.py sector copy.fth`.
To get `stack 42`, the sector has to find the three bytes of
`dup`, then find the instructions they name.

## Stop at the right byte

Here is the start of the text in memory. A dot marks a space
and `LF` marks the line feed at the end.

```text
offset  0 1 2 3 4 5 6 7 8
byte    2 1 · d u p · + LF
```

The table shows characters. In ASCII the digits `2` and `1`
have byte values 50 and 49. A space has value 32.

The sector's scanner calls one stretch of bytes above 32 a
**token**. It skips leading whitespace and consumes the separator
that ends a token. We've already passed the space at offset 2
when we start looking for `dup`. Where will the next scan begin?

| Token | Start | Length | Next unread byte |
|---|---|---|---|
| `21` | 0 | 2 | `d` at 3 |
| `dup` | 3 | 3 | `+` at 7 |
| `+` | 7 | 1 | zero padding at 9 |

The scanner in `boot/sector.s` reads the text in place. It puts
the address of the first byte in `esi` and the length in `ecx`.
The data stack normally needs `esi`, so the sector saves that
pointer while it scans.

Use names of 1 to 255 bytes. End the source with a newline.
A backslash at the start of a token skips through the next
line feed. When the scanner reaches the zero padding while
looking for a new token, the processor halts. An oversized token also halts it.

## Follow the links

Now we have the start of `dup` and a count of three. Each word
has a **header** with a link to the previous word, a length and
a name. The code follows the name. The cell at `state 8 +`,
called `LATEST`, holds the address of the newest header.

The sector searches from newest to oldest, comparing lengths
first, then name bytes. The first match wins. For `dup` we have
to go all the way back to the first word in the dictionary.
Here's the last step, starting at `swap`. Addresses and bytes
are hexadecimal.

```text
address  tag  length  name         first instruction
7D57     1E   04      73 77 61 70  87 06       swap
7D48     00   03      64 75 70     83 EE 08    dup
```

The **tag** is the first byte of a header. Set its low bit aside
for [the compiler](compiler-loop.md#reading-a-definition). The
remaining seven bits give the distance back in bytes. The tag of
`swap` is hex `1E`, or 30 in decimal. Shift it right one bit and
you get 15. Count back 15 bytes, then forward past the name.

```text
tag of swap  0x7D57
tag of dup   0x7D57 minus 15 = 0x7D48
code of dup  0x7D48 + 2 + 3 = 0x7D4D
```

At `0x7D4D` we find `83 EE 08`, the instruction that
[makes room for a cell](seed.md#where-the-copy-goes).
The sector can now put 21 back on top and call `dup`.

What if we were looking for `21`? A zero distance means the
previous header's full address is in the four bytes **before**
the tag. For `dup` those four bytes are zero. We've reached
the end. Only now will the sector try to read a number.

## Let a word read the next name

In `: twice dup + ;`, the colon gets to read `twice` as a name.
What if we want to write a Forth word that can do that too?
The sector's scanner has no entry in the dictionary, so we can't
call it by name. The second source file in the boot stream,
`boot/reader.fth`, gives us three words we can call.

| Word | What it leaves |
|---|---|
| `key ( -- byte )` | The next byte, or zero at the end of input. |
| `token ( -- addr length )` | The address and byte count of the next token. A zero count marks the end. |
| `find ( addr length -- xt \| 0 )` | The address of the matching word's code, its **execution token** (`xt`), or zero for a miss. |

Here `key` reads through `INPUT`, the cell at `state 32 +`.
At first it holds the address of the next byte in memory.
`token` calls `key` for each byte, consumes the ending separator
and copies the token into a reusable **buffer**. In stack diagrams,
`TIB` stands for the address that `state 48 +` puts on the stack.

For `token` only a lone `\` starts a comment. Write a space
after `\` and a newline at the end so both readers agree.

The word `find` follows the same links we just traced. On a
match it saves the tag address at `state 24 +` (`LAST_FOUND`)
and returns the address just past the name. With `TIB 3` for
`dup`, that still gives `0x7D4D`.

**Try it.** Write `dup` in three boxes on paper. Now write `+`
starting at the first box. The buffer gets no terminating zero.
What are the three bytes in it now?

```forth example=primitives stack=117
token dup drop drop
token + drop 1 + c@
```

Save this as `boxes.fth`. Run `python3 boot/lesson.py primitives boxes.fth`.
The sector's scanner and `key` share `INPUT`. When `token` reads
`dup`, the sector resumes at the first `drop`. Only the two calls
to `token` write into `TIB`.

<details>
<summary>Check the buffer and the stack</summary>

On the first line `token` reads `dup` as data. The two drops
discard `TIB 3`. The second call reads `+` and leaves `TIB 1`.
The three bytes now spell **`+up`**. Only the first byte counts.

After `drop` we have the address. Adding 1 points to the second
box. The word `c@` reads the byte for `u`, so expect **`stack 117`**.

</details>

**Use the counted bytes before the next call to `token`.**
Soon the interpreter itself will make that next call.

## Crossing into the kernel

What happens if we spell `dup` as `DUP`? The lengths match.
The first byte differs (`44` in hex for `D`, `64` for `d`).
The sector tries to read `DUP` as a number and halts on the
first letter. We'd like Forth to tell us which name went wrong.

For that, let the boot go further. The sector reads the library
until it sees `interpret` on a line by itself. That word
[takes over the loop](control.md#who-reads-the-next-token) and
uses `token` to read the rest of the boot text.

Forth builds the kernel. The kernel
[calls back into Forth](boot.md#what-survives-a-second-call)
to run our file. Now `INPUT` holds a file number and `key` gets
bytes from that file. We can ask the kernel to print a message
or to end the job. Each request is a **system call**.

Try `run` with a name we know, `+`. We'll ask the kernel to end
the job with our sum. Then we'll see what happens with `DUP`.

```sh
status=0
printf '%s\n' '21 21 + 0 0 0 0 0 1 syscall6' | python3 boot/lesson.py run - || status=$?
printf 'exit %s\n' "$status"
```

Expect `exit 42`. The program itself prints nothing. The script
watches the kernel's exit handler and returns the low eight bits
of the value it receives to your shell as the **exit status**.
We'll [test that limit](cc-program.md#one-byte-the-status-hides) with C.

The word `syscall6` takes six arguments followed by a call number.
The `1` on top selects exit, which uses just the first argument,
our sum. The five zeros fill the unused places. The instruction
`int 0x80` passes control to the kernel.

Now save this as `case.fth` and run `python3 boot/lesson.py run case.fth`.
Check the status immediately with `echo $?`.

```forth example=library status=2 output=DUP?\n
21 DUP + 0 0 0 0 0 1 syscall6
```

Expect `DUP?` and a newline, then status **2**. The library
appends the question mark and newline to the name in `TIB`.
The error handler makes two more system calls. The job ends
before `+` can run.

| Request | Stack, call number on top | What the kernel does |
|---|---|---|
| Write | `1 TIB 5 0 0 0 4` | Send five bytes to standard output (file number 1). |
| Exit | `2 0 0 0 0 0 1` | End the job with status 2. |

A successful write leaves the byte count on the stack. Exit
never returns.

<details>
<summary>Which bytes reach my terminal?</summary>

Like `sector`, `run` uses QEMU's debugger. At the kernel's write
handler, `boot/lesson.py` reads the file number, address and count
from the guest registers. For file 1 it copies the requested bytes
from guest memory to your standard output. File 2 goes to standard
error. This lets us check the job's requests separately from the
rest of the boot messages.

</details>

Spell `dup` correctly and the sector finds `0x7D4D`. In `21 dup +`
it calls that address at once. What does it do with the same
address [inside `: twice dup + ;`](compiler-loop.md)?
