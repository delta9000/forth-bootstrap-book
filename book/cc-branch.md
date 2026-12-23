# How far should we jump?

Our `basic` stops at `if`. It knows how to compile each
statement inside the braces. How can it arrange to skip a
whole block if the first `x` holds zero?

```c example=compiler status=7
int main(void) {
    int x = 42;
    if (x) { int x = 7; return x; }
    return x;
}
```

## Find the visible declaration

When we reach `if (x)` only the outer `x` has a slot.
The new scope at `{` lets the inner `x` hide the first one.
The compiler groups names into lists by a number computed from
their spelling. Both copies of `x` go into the same list.
`cc-sym-find` searches it from newest to oldest, comparing
length and bytes. It finds slot 1 for the first return.
At `}`, `cc-scope-pop` removes the new name, so the final
return reads slot 0. Both returns go into the executable.

## Skip one statement

For zero, the jump must land on the outer `return`. How far
away is it? Let's have the compiler write the inner block once
and count the bytes.

Our first word, `skip-if-zero`, compiles the condition in
parentheses and leaves room in the jump for the count.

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

Use the [build function](cc-first.md#try-it) in the same shell.
Save the C example above in `"$work/test.c"`.

```sh
python3 ../tools/steps.py branch > "$work/cc.fth"
build < "$work/test.c"
```

Expect 296 bytes and `exit 7`. There are two decisions here. Forth's `if,` asks whether the
token is the keyword `if`. When it is, we compile the condition.
Later, when the program runs, the processor will decide whether
to skip the block.

The test sets the processor's zero flag. Before looking at
the bytes, predict which halves of a 64-bit value we must test.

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

Now `cc-parse-stmt-fwd` calls `choose-stmt` again. It sees `{`,
gives it back and calls `basic`. That brings us to
`cc-parse-compound`, which reads through the matching `}`.
The next free byte is now at `0x110`. We still have `0xed` on
the stack.

The processor measures from the end of the jump. Add four to
the saved offset to get that starting point.
`cc-patch-rel32-to-here` writes
`0x110 − (0xed + 4) = 0x1f` into the four bytes, low byte first.
That gives us 31 bytes of code inside the braces.
With 42 in `x` the program enters the block and returns 7.
Change 42 to zero and the jump takes us to the outer return,
which gives us zero.

What if the body has to [run more than once](cc-loop.md)?
