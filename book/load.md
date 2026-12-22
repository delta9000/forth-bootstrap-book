# Run the compiler

The job that ran `choose` printed `Hi`. This job writes a file.
Give it the C program from [the opening chapter](start.md).
We'll measure the executable, then run it to see how 42 reaches
the shell.

```c example=compiler status=42
int main(void) { return 42; }
```

## Try it

Start in `forth-bootstrap/` with the [seed built](start.md#try-the-first-file).
Use a fresh directory so a failed build can't leave you running an
old file. Keep `work` set for the comparison at the end of this part.
If you use `qemu-i386`, put it before both `./seed-forth` and the
command that runs `"$work/answer"`.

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

Expect `226` and `exit 42`. The compiler runs silently, so under QEMU
you may wait a minute for the first line.

**Two programs ran.** In the first, the seed compiled the Forth
definitions of the C compiler into its dictionary. Then it ran
those words on `answer.c` and wrote `answer`, a 226-byte ELF file
that Linux can load.

When that process exited with status zero, its dictionary and
8 MiB [arena](arena.md#reserving-space-for-the-compiler) disappeared.
The shell ran `answer` in a new process. That program exited with 42.

If you see `cc: line`, the compiler stopped first. Its line number
counts through the preprocessed input, including inserted files.
This compiler targets the C used in the bootstrap. It can accept
invalid programs too. `cc/README.md` documents the limits.

## Follow 42 from text to exit status

Compare the source and the executable. The offsets after `-j` count
bytes from zero in decimal.

```sh
od -An -tx1 -j24  -N3  "$work/answer.c"
od -An -tx1 -j204 -N12 "$work/answer"
```

```text
34 32 3b
b8 2a 00 00 00 99 99 8d 65 08 5d c3
```

The digits `4` and `2` have character codes `34 32` in hex. The
semicolon is `3b`. In the executable the value 42 appears as `2a`,
one byte into the second line. That line starts at offset 204, or
`0xcc` in hex. We'll account for all twelve bytes.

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

The library opens `tests/cc/job.fth`. The job takes the output path
from argument 3 and the C source path from argument 4, counting
`./seed-forth` as zero. It loads the compiler definitions and calls
the **driver**, the Forth code that puts the steps in order.

```forth excerpt=tinycc/tool-compile.fth lines=32-36
: tool-main
  cc-load-files cc-preprocess cc-out-init cc-globals-init
  cc-emit-elf-header cc-native-program cc-finalize-globals cc-finalize-elf
  tool-write-output bye ;
tool-main
```

The first `tool-main` names the word we're defining. The last
`tool-main` runs it. Only now does `cc-load-files` read `answer.c`.
The driver preprocesses the input, prepares storage and writes
the ELF headers. Once `cc-native-program` generates the code and
`cc-finalize-globals` finishes the data, `cc-finalize-elf` can fill
in the sizes. `tool-write-output` writes the file. `bye` ends Forth.

<details>
<summary>Source for the job and the compiler load order</summary>

The first `include` loads the definitions below. The job uses
argument 4 twice, first to locate nearby headers and then to
register the input file. The last `include` runs the driver.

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

A write can accept fewer bytes than requested. If it accepts 100,
`tool-pointer` advances by 100 and `tool-count` falls to 126. The
next write starts at the first unwritten byte.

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

We know where the driver begins and ends. To see what happens
in between, start with [the two digits and the semicolon](cc-input.md).
