# Put the sources together

Before we split the source into two files, try moving one
number out of `main`. When we define `ANSWER`, `VALUE` has no
definition yet. Can these lines produce exactly the same file
as writing `return 42;` directly?

```c example=compiler status=42
#define ANSWER VALUE
#define VALUE 42
int main(void) { return ANSWER; }
```

The first two lines define **macros**. Replacing `ANSWER` just
once would leave the parser looking for a variable called
`VALUE`. There isn't one.

Our `functions` job reads one buffer directly. For this test
use the bootstrap's full job, which runs a **preprocessor**
before the lexer. It can replace names and read other files.

In a fresh shell, repeat the [Bash setup](cc-first.md#set-up-the-file).
If `"$work/answer"` is missing,
[rebuild the reference](load.md#rebuild-the-reference).
Save the three lines above in `"$work/test.c"`. Will either
the names or the extra newlines leave a trace in the executable?

```sh
(
  set -eu
  python3 boot/lesson.py cc "$work/test.c" -o "$work/expanded"
  cmp "$work/answer" "$work/expanded"
)
```

Expect `226` and a silent `cmp`. All 226 bytes match.

## Scan the replacement

The preprocessor records each definition as it goes. On line 3
it finds `ANSWER`, substitutes `VALUE`, then scans that replacement
again. By now it knows both names, so the second scan gives
`42`. The lexer gets the same tokens as in the reference.
Both directive lines keep their newlines, so the number is on
line 3. This compiler puts no line numbers in the executable.

<details>
<summary>Where does the second scan start?</summary>

`cc-prep-handle-define` saves the text of the replacement.
Only when we use `ANSWER` does `cc-pp-expand-object` fetch
that text and scan it for more names.

```forth excerpt=cc/040-cc-prep.fth lines=1007-1008
  dup cc-macro-body-addr cell[] @  over cc-macro-body-len cell[] @
  cc-pp-expand-text
```

</details>

## Move one definition to a header

A **header** is a file of C text we can bring into another file
with `#include`. Move the second line into `values.h`. Leave
the first definition where it is. The guest sees only the files
we give it, so use `--include` to put the header beside
`/src/input.c`. Will copying the header there be enough?

```sh
(
  set -eu
  printf '%s\n' '#define VALUE 42' > "$work/values.h"
  printf '%s\n' '#define ANSWER VALUE' '#include "values.h"' \
    'int main(void) { return ANSWER; }' > "$work/test.c"
  python3 boot/lesson.py cc "$work/test.c" --include "$work/values.h" \
    -o "$work/expanded"
  cmp "$work/answer" "$work/expanded"
)
```

Another `226` and a silent match. The option `--include` puts
`values.h` beside `/src/input.c`.
The line `#include "values.h"` tells the preprocessor when to
read it. The quotes tell it to look beside the source file
first, using the path saved by `cc-prep-source-name`. When it
returns to `input.c`, it remembers that `VALUE` means `42`.

## Hand the job back to the bootstrap

In `build functions`, our `compile-file` ran the compiler.
In the full job, the [driver's `tool-main`](load.md#where-does-compilation-end)
takes over.
Both reach the same declaration parser. What changes around it?

| What our last job does | What the full job adds |
|---|---|
| `read-source` reads `/input` straight into `cc-src-buf`. | `cc-load-files` reads named files. `cc-preprocess` handles macros and follows `#include` before filling `cc-src-buf`. |
| `definitions` asks the declaration parser for one definition at a time. | `cc-native-program` puts that loop together with the entry routine, runtime and final patches. |
| `send-file` requires one complete write to `/out`. | `tool-write-output` retries short writes until the file is complete. |

The full job loads none of our teaching definitions. We'll use
the bootstrap's own files from here on. You can close the shell
and pick up with the pointer calculation below.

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

In `tinycc/direct-input.c` the preprocessor reads `mes-libc.c`
before `tcc.c`. Through `mes-libc.c` it reaches the `main` we
just read. Immediately after its closing brace comes
`#define main __native_main`.

TinyCC has its own `main` in `tcc.c`. [Which one will the entry
routine call?](tinycc.md)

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
