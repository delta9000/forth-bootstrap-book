# How far should we jump?

Both returns say `return x;`. Can they give different answers?

```c example=compiler status=7
int main(void) {
    int x = 42;
    if (x) { int x = 7; return x; }
    return x;
}
```

**Predict two exit statuses.** Try the program as written,
then start the first `x` at zero. Which declaration goes with
each return?

Use the [Bash setup](cc-first.md#set-up-the-file) and save the C
above in `"$work/test.c"`.

```sh
build branch < "$work/test.c"
```

Change 42 to zero in the file and build again. Keep either
file for the byte trace. The test and jump occupy the same
twelve bytes in both.

<details>
<summary>Check the two runs</summary>

The original program gives 296 bytes and `exit 7`. Starting
at zero gives `exit 0`. We never reach the inner declaration.

</details>

## Find the visible declaration

When we reach `if (x)` only the outer `x` has a slot.
The new scope at `{` lets the inner `x` hide the first one.
For the first return, `cc-sym-find` finds slot 1. At `}`,
`cc-scope-pop` removes the new name, so the final return reads
slot 0. Both returns go into the executable.

<details>
<summary>How does the lookup pick the inner name?</summary>

The compiler groups names into lists by a number computed from
their spelling. Both copies of `x` go into the same list.
`cc-sym-find` searches it from newest to oldest, comparing
length and bytes. The inner declaration matches first.

</details>

## Skip one statement

Our `basic` stops at `if`. Keep [`framed-main` and the block reader](cc-locals.md#read-a-whole-block),
but set `cc-parse-stmt-fwd` to `choose-stmt`. It takes care of
`if` and gives everything else back to `basic`.

For zero, we need a jump that lands on the outer `return`.
How far away is it? Let's write the inner block once and count
the bytes.

Our first word, `skip-if-zero`, compiles the condition in
parentheses and leaves room in the jump for the count.

If you're typing along, remove the final `compile-file` before
adding these definitions.

```forth step=branch
: skip-if-zero  ( -- patch )
  lparen cc-expect-punct-c
  cc-parse-expr
  [char] ) cc-expect-punct-c
  cc-emit-test-edx:eax
  cc-emit-jz-rel32-placeholder ;

: choose-stmt
  cc-next-token-keep
  kw-if cc-tok-kw? if,
    skip-if-zero
    cc-parse-stmt-fwd
    cc-patch-rel32-to-here
    exit,
  then,
  cc-putback-token basic ;
' choose-stmt is cc-parse-stmt-fwd
```

```forth run=branch
compile-file
```

To try [both inputs](#how-far-should-we-jump) with your own
version, use `build < "$work/test.c"` each time.

There are two decisions here. Forth's `if,` asks whether the
token is the keyword `if`. When it is, we compile the condition.
Later, when the program runs, the processor will decide whether
to skip the block.

The [Forth test](arena.md#keeping-a-decision-alive) combined
the two halves of a cell. Here we'll test them separately.
When can we skip the second test?

The first byte after the jump is at `0xf1`. The instruction
after the block starts at `0x110`. Predict the four bytes after `0f 84` before you
look at the file.

```sh
od -An -tx1 -j229 -N12 "$work/out"
```

| File offset | Bytes | What the processor does |
|---|---|---|
| `0xe5` | `85 c0` | Test the low half in `eax`. |
| `0xe7` | `75 02` | If nonzero, skip the next two bytes. |
| `0xe9` | `85 d2` | Test the high half in `edx`. |
| `0xeb` | `0f 84 1f 00 00 00` | Jump if the last test found zero. |

Follow 42 through the table. The first test finds a nonzero
value, so we skip the second test. The processor still remembers
the first result at `0xeb`. Only a zero in both halves takes us
past the block.

How did `1f` get there? After writing `0f 84`, the placeholder
word saves the file offset `0xed` on the Forth data stack and
writes four zeros. The body starts at `0xf1`.

Why call `cc-parse-stmt-fwd` again? The body could start with
another `if`, which `basic` alone would reject. In our example
`choose-stmt` sees `{`, gives it back and calls `basic`. That
brings us to `cc-parse-compound`, which reads through the matching `}`.
The next free byte is now at `0x110`. We still have `0xed` on
the stack.

Add four to the saved offset to reach the end of the jump.
`cc-patch-rel32-to-here` writes `0x110 − (0xed + 4) = 0x1f`
into the four bytes, low byte first.

With 42 in `x` we run all 31 bytes inside the braces and
return 7. With zero we skip those bytes and read the outer
`x`. What if the body has to [run more than once](cc-loop.md)?
