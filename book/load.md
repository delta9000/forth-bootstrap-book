# Run the compiler

We can now write a program that writes a program. The first one is a
set of Forth definitions running on the seed. Its input is C. Its
output is a file the processor can run. How does the number in this
line get all the way back to the shell?

```c example=compiler status=42
int main(void) { return 42; }
```

## Try it

Start in `forth-bootstrap/` with the [seed built](start.md#try-the-first-file).
Use a fresh directory each time. That way a failed compilation
cannot leave you running yesterday's program. The commands below keep
`work` set so you can inspect the file afterward. On a machine without
native i386 support, put `qemu-i386` before both `./seed-forth` and
the line that runs `"$work/answer"`.

```sh
work=$(mktemp -d)
printf '%s\n' 'int main(void) { return 42; }' > "$work/answer.c"
(
  set -eu
  ./seed-forth forth/010-lib.fth tests/cc/job.fth "$work/answer" "$work/answer.c"
  wc -c < "$work/answer"
  status=0
  "$work/answer" || status=$?
  printf 'exit %s\n' "$status"
)
```

Expect two lines, `226` and `exit 42`. The **compiler** must exit with
status zero. It writes a 226-byte executable in ELF, the format Linux
loads. The **executable** must exit with status 42. If you see a
diagnostic beginning with `cc: line`, the compiler stopped first.
The line counts through preprocessed input, including inserted files.

## Follow 42 from text to exit status

If we searched the executable for the two characters `4` and `2`,
would we find the instruction that returns 42? Those characters occupy
two bytes, `34 32` in hexadecimal. Their **value** fits in one byte,
`2a`. Look at the two files side by side. The offsets passed to
`od` here are decimal, counted from zero.

```sh
od -An -tx1 -j24  -N3  "$work/answer.c"
od -An -tx1 -j204 -N12 "$work/answer"
```

```text
34 32 3b
b8 2a 00 00 00 99 99 8d 65 08 5d c3
```

Here is the whole journey. The links open the steps we'll work out in
detail. From here on, output offsets starting with `0x` are hexadecimal.
For example, `0xcc` is the same offset as 204 above.

| Who is working? | Where is 42? |
|---|---|
| [Lexer](cc-input.md#keep-the-right-facts) | The digits become a number token. Its value is 42. Its spelling is still available. The next character, `3b` in hex, is the semicolon. |
| [Expression parser](cc-expressions.md#one-number-and-a-semicolon) | It asks for the [C type](cc-types.md#count-bytes-on-the-target) of `42` and records `int`. It passes the value to a Forth word that writes instructions. |
| [Instruction writer](cc-output.md#carry-a-value-in-two-registers) | At offset `0xcc` it writes `b8 2a 00 00 00 99`. These bytes will put 42 in the register pair `edx:eax`. |
| [Return statement parser](cc-statements.md#who-consumes-the-semicolon) | It writes the second `99` for the return type and five bytes that restore the caller's state and return. It consumes the waiting semicolon. |
| [File writer](#where-does-compilation-end) | After filling in missing addresses and sizes, the compiler writes all 226 bytes to disk. The compiler is finished. |
| [Processor running the new file](cc-program.md#start-the-executable) | A call reaches `main`. The load runs, `main` returns, and the caller passes 42 to the kernel as the exit status. |

Cover the last row. At which of the earlier steps did the new
program run? **None of them.** Up to the end of the fifth row the
instructions for `main` were data in the hands of the Forth program.

## Who reads each argument?

Count from zero. The seed takes the file at position 1. Partway through
that file, the library's `interpret` takes over. Near the end of the
library, `include-job` opens the job at position 2. The job asks
for the remaining arguments by index.

| Index | Value | Use |
|---|---|---|
| 0 | `./seed-forth` | Program name |
| 1 | `forth/010-lib.fth` | Library |
| 2 | `tests/cc/job.fth` | Instructions for this compilation |
| 3 | `"$work/answer"` | Output path |
| 4 | `"$work/answer.c"` | Input path |

Read the job below from the top. The first `include` loads the
compiler's definitions. In `[lit] 3 arg`, `[lit]` supplies the number 3
and `arg` fetches the address of the third argument after the program
name. Putting that code in `tool-output` lets the driver ask for the
output path later.

Why fetch argument 4 twice? First `dup zlen` keeps the address of the
input name and counts its bytes up to the terminating zero. The
preprocessor uses the name to find nearby headers. The second use
adds the file to the input list. The last `include` runs the driver.

```forth file=tests/cc/job.fth
\ tests/cc/job.fth -- the seed's job that compiles one test program.
\
\     seed-forth forth/010-lib.fth tests/cc/job.fth OUT SOURCE
\
\ tinycc/jobs/tool.fth without M2libc's system-call layer: the
\ compiler reads SOURCE alone, so a test supplies what it calls.  The
\ driver is the tools' (tinycc/tool-compile.fth).
include forth/layers.fth
: tool-output  [lit] 3 arg ;
[lit] 4 arg dup zlen cc-prep-source-name
[lit] 4 arg cc-input-file
include tinycc/tool-compile.fth
```

<details>
<summary>The exact compiler load order</summary>

The library is already running. Its `include` reads these files in
order. For example, the lexer uses `cc-peek-char` and `cc-next-char`
from the I/O layer. Moving a caller ahead of its definitions would leave a name
unresolved unless an earlier word already provides that interface.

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

## Where does compilation end?

Which has to happen first, writing the file size into the header
or compiling the last function? The header goes at the front, but
we learn the size at the end. One way out is to reserve the header
in memory and fill it in later. Here is the driver doing just that.

```forth excerpt=tinycc/tool-compile.fth lines=32-36
: tool-main
  cc-load-files cc-preprocess cc-out-init cc-globals-init
  cc-emit-elf-header cc-native-program cc-finalize-globals cc-finalize-elf
  tool-write-output bye ;
tool-main
```

Read each line left to right. `cc-load-files` and `cc-preprocess` make
the text the parser will see. `cc-emit-elf-header` reserves the header.
`cc-native-program` builds the code. `cc-finalize-elf` fills in the
sizes. Only then does `tool-write-output` open the destination. The
final `tool-main` calls the word we just defined.

<details>
<summary>The driver and its write loop</summary>

```forth file=tinycc/tool-compile.fth
\ tinycc/tool-compile.fth -- the driver that compiles one program against
\ M2libc: a source-preparation tool, kaem, or a test.
\
\ Loaded by the seed's job (tinycc/jobs/tool.fth, or
\ tests/cc/job.fth for a test) after the compiler
\ (forth/layers.fth) and after the job has defined tool-output, a
\ word that pushes the output file's name with its NUL, has given the
\ unit's name to cc-prep-source-name, so that quoted includes resolve
\ beside it, and has listed the C files to read with cc-input-file.  Like
\ tinycc/tcc-compile.fth, but with M2libc's include paths, and the
\ output is written executable (0755), so that no chmod is needed before
\ chmod itself is built.
[lit] 8388608 cc-arena-map
create tool-include s, vendor/stage0-posix/M2libc
tool-include [lit] 26 cc-prep-add-include
create tool-include-stage0 s, vendor/stage0-posix
tool-include-stage0 [lit] 19 cc-prep-add-include
variable tool-fd
variable tool-pointer
variable tool-count
: tool-write-output
  tool-output [lit] 577 [lit] 493 open
  dup 0< if, [lit] 121 die then, tool-fd !
  cc-out-buf tool-pointer ! cc-out-pos @ tool-count !
  begin, tool-count @ while,
    tool-fd @ tool-pointer @ tool-count @ write
    dup 0< if, [lit] 122 die then,
    dup 0= if, [lit] 123 die then,
    dup tool-pointer +! tool-count @ swap - tool-count !
  repeat,
  tool-fd @ close if, [lit] 124 die then, ;
: tool-main
  cc-load-files cc-preprocess cc-out-init cc-globals-init
  cc-emit-elf-header cc-native-program cc-finalize-globals cc-finalize-elf
  tool-write-output bye ;
tool-main
```

</details>

Suppose the first write accepts 100 bytes. Which bytes should the
second write offer?

<details>
<summary>Follow the two variables</summary>

`tool-pointer` advances by 100 and `tool-count` falls by 100. The
remaining 126 bytes begin at offset 100, counting from zero. Their
end stays at offset 226, one past the last byte. A zero-byte write
with bytes remaining would make no progress, so the driver exits 123.
A failed write can leave a partial file. Always check the driver's
status before running it.

</details>

Next, put the executable aside and follow [the two digits in the
input](cc-input.md) before they become a number.
