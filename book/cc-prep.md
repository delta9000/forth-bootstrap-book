# Put the sources together

Our `functions` job takes its C input from one buffer. TinyCC
uses definitions spread over many files. What should the lexer
see when a number has a name?

```c example=compiler status=42
#define ANSWER VALUE
#define VALUE 42
int main(void) { return ANSWER; }
```

The first two lines define **macros**. If we made one pass
from top to bottom, replacing `ANSWER` with `VALUE` and stopping
there, the parser would look for a variable called `VALUE`.
There isn't one.

## Scan the replacement

Before the lexer runs, the **preprocessor** records each
definition. In the third line it finds `ANSWER`, substitutes
`VALUE`, then scans that replacement again. This time it
finds `42`. Both directive lines keep their newlines, so
the lexer sees the number on line 3.

Why does this work when `VALUE` comes second?
`cc-prep-handle-define` saves the text of the replacement.
Only when we use `ANSWER` does `cc-pp-expand-object` fetch
that text and scan it for more names.

```forth excerpt=cc/040-cc-prep.fth lines=1007-1008
  dup cc-macro-body-addr cell[] @  over cc-macro-body-len cell[] @
  cc-pp-expand-text
```

Will either the names or the extra newlines show up in the
instructions? Save those three lines in `"$work/test.c"`.
Use the [full job](load.md#try-it), which already includes
the preprocessing step.

```sh
(
  set -eu
  "${runner[@]}" ./seed-forth forth/010-lib.fth tests/cc/job.fth \
    "$work/expanded" "$work/test.c"
  cmp "$work/answer" "$work/expanded"
)
```

Expect silent agreement on all 226 bytes. The lexer reaches
the same sequence of tokens in each case. This compiler puts
no source line information in that little executable.

## Move one definition to a header

A **header** is a file of C text we can bring into another file
with `#include`. Move the second line into `values.h`. Leave
the first definition where it is.

```sh
printf '%s\n' '#define VALUE 42' > "$work/values.h"
printf '%s\n' '#define ANSWER VALUE' '#include "values.h"' \
  'int main(void) { return ANSWER; }' > "$work/test.c"
```

Run the compile and `cmp` block above again. We still get
the same 226 bytes. How did the job find `values.h` when our
shell was in a different directory? `cc-prep-source-name`
saved the path to `test.c`. For a name in double quotes,
the preprocessor looks beside that file first.

## Hand the job back to the bootstrap

Look at the [driver](load.md#where-does-compilation-end) again.
We can now account for the work in each line.

| What our last job does | What the full job adds |
|---|---|
| `read-source` reads standard input straight into `cc-src-buf`. | `cc-load-files` reads named files. `cc-preprocess` handles macros and follows `#include` before filling `cc-src-buf`. |
| `definitions` asks the declaration parser for one definition at a time. | `cc-native-program` puts that loop together with the entry routine, runtime and final patches. |
| `send-file` requires one complete write to standard output. | `tool-write-output` opens a named file, handles short writes and closes it. |

The [source of the full job](load.md#where-does-compilation-end)
contains none of the teaching definitions. You can set `cc.fth`
aside now. We'll use the bootstrap's own files from here on.

## One more pointer past the last argument

Before our first TinyCC reads a line of C, its startup code
has to find the environment. Open `tinycc/mes-libc-native.c`
at line 150. We're inside `main(int argc, char **argv)`.

```c
  __init_io (argc, argv, argv + argc + 1);
```

The kernel puts the argument count and a row of pointers on
the stack. Each pointer leads to one argument string. A null
pointer marks the end of the row. The environment pointers
come next.

Suppose `argc` is 3 and `argv` holds 1000. We passed `argc`
and `argv` in eight-byte slots. What address should
`__init_io` receive as its third argument?

<details>
<summary>Walk the row</summary>

The slots tell `main` where to find its parameters. Once we
load `argv`, the type `char **` tells us how far to step.
Each element is a `char *`, four bytes on our target.

The three pointers start at 1000, 1004 and 1008.
`argv + argc` lands on the null pointer at 1012. The extra
`+ 1` steps over it to **1016**.

</details>

The [TinyCC job](tinycc.md) also runs the preprocessor.
It follows the includes from `tinycc/direct-input.c` through
`tinycc/mes-libc.c` to the startup code we just read.
Then the same Forth words compile those two additions.

<details>
<summary>After the boot, find both multiplications in TinyCC</summary>

After you [reproduce the boot](tinycc.md#reproduce-the-boot),
the guest disk starts with a line naming its first output.

```sh
disk=build-out/boot/tinycc/disk.img
head -n 1 "$disk"
```

Expect `src 975624 /usr/bin/tcc-mes`. That line takes 28 bytes
including the newline. The executable follows immediately.
Add 28 to each file offset to read it on disk.

```sh
od -An -tx1 -j$((28 + 0x10f3)) -N6 "$disk"
od -An -tx1 -j$((28 + 0x1112)) -N6 "$disk"
```

Both reads give `69 c0 04 00 00 00`. That's
[`cc-emit-scale-eax`](cc-memory.md#take-one-step-and-pick-a-field)
at work twice, multiplying the count and then the 1 by four.

</details>
