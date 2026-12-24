# Compare the two compilers

We've built a parser for one function. The bootstrap has a parser
that can handle hundreds. On this one line they should produce
**the same 226 bytes**. Would two copies of `exit 42` settle it?

```c example=compiler status=42
int main(void) { return 42; }
```

## Try it

Stay in the shell where you ran `build main` (or plain `build`
with your own definitions). Keep `"$work/out"`. It holds your
compiler's answer.

<details>
<summary>Recreate the first file in a new shell</summary>

Repeat the [Bash setup](cc-first.md#set-up-the-file) once and run this step.

```sh
printf '%s\n' 'int main(void) { return 42; }' | build main
```

Expect 226 bytes and `exit 42`. If you've typed the definitions,
use plain `build` to run your own version of this step.

</details>

## Rebuild the reference

In the same shell, give the bootstrap's compiler the same line.
We'll save its answer beside ours in `"$work/answer"`. To rebuild
just the reference later, this block and the Bash setup are enough.

```sh
(
  set -eu
  printf '%s\n' 'int main(void) { return 42; }' > "$work/answer.c"
  : > "$work/answer"
  python3 boot/lesson.py cc "$work/answer.c" -o "$work/answer"
)
```

The `: >` line empties any old answer so a failed compilation
can't leave a stale file for comparison. Expect `226`. Has
this file run yet? Could a different file have the same length?

## Compare every byte

```sh
(
  set -eu
  cmp "$work/out" "$work/answer"
  python3 boot/lesson.py exec "$work/answer"
)
```

`cmp` stays silent if every byte matches. Then expect `exit 42`.
If a byte differs, `set -e` stops the block before `exec`.
The compilers share code. A match checks how we put those
pieces together for this one input.

We just separated two jobs that `build` does in one boot.

1. **Compile.** `cc` puts `answer.c` on the guest disk as
   `/src/input.c`. The kernel calls back into Forth, which loads
   the C compiler and writes `/out`. We get a copy in
   `"$work/answer"` and the size in bytes. The guest hasn't run
   the new program.
2. **Run.** `exec` boots a fresh guest with that copy. The
   kernel loads the file and jumps to its first instruction.
   The program calls `main` and exits. We see the status.

The Forth library [survives between jobs](boot.md#what-survives-a-second-call)
within a boot. What made it from one boot to the next here?
Just the 226 bytes we saved.

If you see `cc: line`, the compiler stopped first. Its line number
counts through the preprocessed input, including inserted files.
This compiler targets the C used in the bootstrap. It can accept
invalid programs too. `cc/README.md` documents the limits.

## Follow 42 from text to exit status

If you came straight here, run the [Bash setup](cc-first.md#set-up-the-file)
and [rebuild the reference](#rebuild-the-reference) to get both files.

Use `od` to read a few bytes from each file. The number after `-j`
tells it how many bytes to skip and the number after `-N` tells it
how many to show. Both counts are decimal. The bytes appear in hex.

```sh
od -An -tx1 -j24  -N3  "$work/answer.c"
od -An -tx1 -j204 -N12 "$work/answer"
```

```text
34 32 3b
b8 2a 00 00 00 99 99 8d 65 08 5d c3
```

In `answer.c`, offsets 24 and 25 hold the characters `4` and `2`
(`34 32` in hex). Offset 26 holds the semicolon (`3b`).

In `answer`, offset 204 (`0xcc`) holds `b8`, the start of a load
instruction. Its next four bytes, at offsets 205 through 208, hold
the value 42 as `2a 00 00 00`, least significant byte first.
We'll account for all twelve bytes on that line.

| Step | What happens to 42 |
|---|---|
| [Read the digits](cc-input.md#read-just-enough) | The lexer turns two characters into one token. |
| [Determine the type](cc-types.md#count-bytes-on-the-target) | The spelling and value give the token the C type `int`. |
| [Parse the expression](cc-expressions.md#one-number-and-a-semicolon) | The parser saves the type and passes 42 to the instruction writer. |
| [Write the load](cc-output.md#carry-a-value-in-two-registers) | Six bytes tell the processor how to put 42 in `edx:eax`. |
| [Finish the return](cc-statements.md#who-consumes-the-semicolon) | Six more bytes convert the result and return to the caller. |
| [Run the file](cc-program.md#start-the-executable) | The caller passes 42 to the kernel as the exit status. |

Only the last row runs the instructions in `answer`. Until then
the Forth program treats them as data.

## Where does compilation end?

Here's the whole job the kernel gives Forth for `cc`.

```forth file=boot/lesson.fth
include forth/layers.fth
create tool-output s, /out 0 c,
create lesson-source s, /src/input.c 0 c,
lesson-source dup zlen cc-prep-source-name
lesson-source cc-input-file
include tinycc/tool-compile.fth
```

The first `include` loads the compiler, starting with the layer
we used for [`choose`](arena.md). We give it the input name twice.
`cc-prep-source-name` remembers where to look for nearby headers.
`cc-input-file` puts the file on the list to read.

The last `include` runs the **driver**, the code that puts the
steps in order. Its call to `cc-arena-map` gives the compiler a
fresh 8 MiB arena. The original 32 KiB stays in the dictionary.
No entries move. The next allocation starts at offset 0 in the
new space. Here's how the driver finishes.

```forth excerpt=tinycc/tool-compile.fth lines=29-33
: tool-main
  cc-load-files cc-preprocess cc-out-init cc-globals-init
  cc-emit-elf-header cc-native-program cc-finalize-globals cc-finalize-elf
  tool-write-output bye ;
tool-main
```

The first `tool-main` names the word we're defining. The last
`tool-main` runs it. Compare it with our
[`compile-file`](cc-statements.md#put-the-caller-first).
We read `/input` and called `main,` once. Here `cc-load-files`
reads `/src/input.c`. After preprocessing, `cc-native-program`
can read one declaration after another.

Both compilers write the same entry routine and patch its call
to `main`. Checking a semicolon writes no bytes, so moving that
check makes no difference on this input. Once `cc-finalize-globals`
finishes the data, `cc-finalize-elf` fills in the sizes.
`tool-write-output` writes `/out`. `bye` ends the job.

<details>
<summary>Source for the compiler load order</summary>

```forth file=forth/layers.fth
\ forth/layers.fth -- the files of the C compiler, in load order.
\
\ The library is not listed: the seed has read forth/010-lib.fth
\ already, and this file is read through its include.
include forth/020-cc-arena.fth
include cc/030-cc-io.fth
include cc/040-cc-prep.fth
include cc/050-cc-lex.fth
include cc/060-cc-types.fth
include cc/070-cc-sym.fth
include cc/080-cc-elf.fth
include cc/090-cc-emit.fth
include cc/100-cc-expr.fth
include cc/110-cc-decl.fth
include cc/112-cc-stmt.fth
include cc/115-cc-native.fth
include cc/117-cc-native-program.fth
include cc/118-cc-native-init.fth
include cc/119-cc-runtime.fth
```

</details>

<details>
<summary>Source for the driver and its write loop</summary>

Our guest accepts all 226 bytes in one write. Why use a loop?
Suppose the first write accepted only 100. Then `tool-pointer`
would advance by 100 and `tool-count` would fall to 126. The
next write would start at the first unwritten byte.

```forth file=tinycc/tool-compile.fth
\ tinycc/tool-compile.fth -- the driver that compiles one program against
\ M2libc: a source-preparation tool, kaem, or a test.
\
\ The caller is tinycc/jobs/tool.fth, tinycc/jobs/build-kaem.fth or
\ boot/lesson.fth or tests/cc/job.fth. Each loads forth/layers.fth, defines tool-output
\ to return the NUL-terminated output path, gives the unit's name to
\ cc-prep-source-name for quoted includes and lists the C inputs with
\ cc-input-file.  This driver uses M2libc's include paths and writes
\ an executable (0755) so the first tools can run before we have chmod.
8388608 cc-arena-map
create tool-include s, vendor/stage0-posix/M2libc
tool-include 26 cc-prep-add-include
create tool-include-stage0 s, vendor/stage0-posix
tool-include-stage0 19 cc-prep-add-include
variable tool-fd
variable tool-pointer
variable tool-count
: tool-write-output
  tool-output 577 493 open
  dup 0< if, 121 die then, tool-fd !
  cc-out-buf tool-pointer ! cc-out-pos @ tool-count !
  begin, tool-count @ while,
    tool-fd @ tool-pointer @ tool-count @ write
    dup 0< if, 122 die then,
    dup 0= if, 123 die then,
    dup tool-pointer +! tool-count @ swap - tool-count !
  repeat,
  tool-fd @ close if, 124 die then, ;
: tool-main
  cc-load-files cc-preprocess cc-out-init cc-globals-init
  cc-emit-elf-header cc-native-program cc-finalize-globals cc-finalize-elf
  tool-write-output bye ;
tool-main
```

</details>

Keep `"$work/answer"`. We know the two files agree. Can we
[follow the call to `main` and back](cc-program.md) and see
how much of the answer reaches our screen?
