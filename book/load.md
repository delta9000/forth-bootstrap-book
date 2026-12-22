# Run the compiler

The library can already open files, read names and write bytes. What
else does it take to turn a C file into a program? Try a whole
compilation first. The next six chapters follow the same input from its
first token to the instruction that returns 42.

```c example=compiler status=42
int main(void) { return 42; }
```

## Try it

Start in `forth-bootstrap/` with the [seed built](start.md#try-the-first-file).
Use a fresh directory each time. That way a failed compilation
cannot leave you running yesterday's program.

```sh
(
  set -eu
  work=$(mktemp -d)
  printf '%s\n' 'int main(void) { return 42; }' > "$work/answer.c"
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

Read the job from the top. The first `include` gives it the compiler
vocabulary. `tool-output` lets the driver ask for the output name later.
The two uses of argument 4 give the preprocessor a place to look for
nearby headers and put the file on the input list. The last `include`
runs the driver.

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
order. For example, the lexer can use the source cursor defined by the
I/O layer. Moving a caller ahead of its definitions would leave a name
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

Read `tool-main` at the foot of the listing first. `cc-load-files` and
`cc-preprocess` make the text the parser will see. The compiler reserves
a header, emits the program, then fills in the addresses and sizes it
could only learn by reaching the end. Only then does it open the output.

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
