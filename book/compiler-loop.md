# When does a word run?

Take [your first definition](seed.md#give-the-work-a-name) back
to the bare sector. Which line makes the sector look up `dup`?
Which line copies 21?

```forth example=sector stack=42
: twice dup + ;
21 twice
```

Save just these two lines as `twice.fth`. Run
`python3 boot/lesson.py sector twice.fth`.

<details>
<summary>Check when the copy happens</summary>

On the first line the sector looks up `dup` and `+`. The stack
stays empty between words. On the second line `21` puts a
number on the stack. Calling `twice` runs `dup` and `+` without
looking either name up again. Expect **`stack 42`**.

</details>

The sector can write two calls and a return before it knows the
number we'll double. Writing those instructions is **compiling**.

## Reading a definition

The **outer loop** reads one token, acts on it and repeats.
`state @` fetches the mode from `STATE`, the first cell on the
shared page. The mode decides how the loop handles ordinary words
like `:` and `dup`.

- **0, interpret.** Call the word now.
- **1, compile.** Write a call for later.

The sector starts in interpret mode, so the loop calls `:`. The
colon asks the scanner for `twice`, writes the header and sets
`STATE` to 1. The next token the loop reads is `dup`.

The cell `HERE` points to the first free byte in the dictionary.
Count how far it moves from its starting address, `0x30000`.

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

The tag for `;` is `47 = 2 × 23 + 1`. The 23 counts bytes
back from `0x7DBF` to `state` at `0x7DA8`. The extra 1 sets the low bit.

</details>

### Where the first call lands

How does the processor get to `dup`? Start at the code of `twice`,
11 bytes past the old `HERE`. The first two bytes, `6A 00`, push
the zero high half of the return cell. Next comes `E8`, a call.
Its four-byte **displacement** tells the processor how far to go
from the address **after** the call. Our [target](reader.md#follow-the-links)
is back in the sector.

```text
start of twice (push 0)        0x3000B
start of call (E8)             0x3000D
after the first call           0x30012
code address of dup            0x7D4D
target minus address after     -164549 = 0xFFFD7D3B in 32 bits
first seven bytes              6A 00 E8 3B 7D FD FF
```

Read the displacement in little-endian order. Add it to
`0x30012` and keep the low 32 bits. If we had measured from
`E8`, the processor would land five bytes too far into `dup`.
We'll [check the second call](boot.md#what-can-one-sector-do)
in the same 28 bytes.

## A name gets the first chance

The call to `dup` is fixed. What about the 21 we pass it?
Add a definition between the two lines of `twice.fth`.
Will the last line still give the same answer?

```forth example=sector stack=18
: twice dup + ;
: 21 9 ;
21 twice
```

<details>
<summary>Follow the lookup on the last line</summary>

Line two names a word `21`. On line three the search succeeds.
That word pushes 9, so `twice` gives **`stack 18`**.

</details>

Only when lookup fails does the sector try unsigned decimal.
Starting at zero, it computes `10 × value + digit` for each
character, keeping the low 64 bits. A non-digit halts the processor.

In interpret mode the number stays on the stack. In compile
mode the sector writes a **literal**, code that pushes the number
when the definition runs. That is how the word `21` can supply 9
without reading another digit.

<details>
<summary>Count the 17 bytes that push 9</summary>

A seven-byte padded call to [`dpush`](seed.md#where-the-copy-goes)
saves the old top. Then `B8 09 00 00 00` loads 9 into `eax` and
`BA 00 00 00 00` loads zero into `edx`. The total is 7 + 5 + 5.

</details>

## What the loop must leave alone

Back in the original two lines, the loop must keep 21 safe
while it finds `twice`. Where does the number wait?

In `boot/sector.s`, `next` calls `dpush`, the very code for
[`dup`](seed.md#where-the-copy-goes). That saves 21 in memory
before the scanner borrows the registers. We're interpreting,
so once the search finds `twice`, `run` restores 21 and calls
the address in `ebx`.

| Step | Top of the data stack |
|---|---|
| Before reading `twice` | 21 in `edx:eax` |
| During lookup | 21 saved in memory |
| Calling `0x3000B` | 21 back in `edx:eax` |
| After `dup` | 21 in memory and 21 in `edx:eax` |
| After `+` | 42 in `edx:eax` |

The library's `interpret` has the same obligation. It uses
`token` and `find` on the data stack, so **it must remove its
own results before the call**. But a word can leave an address
on the stack on purpose. Does the data at that address survive too?

Switch to `run`. Now the library uses `token` to read each
word at the top level. Our code can call `token` too. In both
files below, `1` puts the file number for standard output on
the stack. Then `token` reads `hello` and adds `TIB 5`.
The first `syscall6` in our code
[writes five bytes](reader.md#crossing-into-the-kernel) from `TIB`.
The second uses the byte count as the exit status.

Predict the five letters in each case. Save this first file as
`plain.fth`.

```forth example=library status=5 output=sysca
1 token hello 0 0 0 4 syscall6
0 0 0 0 0 1 syscall6
```

In `echo.fth` we put the write inside a definition.

```forth example=library status=5 output=hello
: echo 1 token 0 0 0 4 syscall6 ;
echo hello
0 0 0 0 0 1 syscall6
```

Run `python3 boot/lesson.py run plain.fth` and
`python3 boot/lesson.py run echo.fth` separately.
Neither file prints a newline, so look just before the shell prompt.

<details>
<summary>Compare the five bytes at the moment of the write</summary>

The first file prints **`sysca`**. After `hello`, the loop reads
`0 0 0 4 syscall6` one word at a time into the same
[token buffer](reader.md#let-a-word-read-the-next-name). The last word,
`syscall6`, fills eight bytes. The saved count is still five.

The second prints **`hello`**. The code in `echo` already contains
instructions to push `0 0 0 4` and call `syscall6`. No one reads
another token before the write. Both files exit with status 5.

</details>

Inside `echo` we can use the letters before the loop gets
another turn. We can use the same trick to look up a name.
Read it with `token` and call `find` straight away. Once we
have the [code address on the stack](library.md), how can we run the word?
