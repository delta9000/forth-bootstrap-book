# Come back for another test

```c example=compiler status=42
int main(void) { int x = 40; while (x < 42) x = x + 1; return x; }
```

How many times will we read `x` for the comparison? We'll
need to read 40, 41 and finally 42. So let's remember where
the instructions for the condition begin. That gives us a
destination for a second jump.

```forth step=loop
: loop-stmt
  cc-next-token-keep
  kw-while cc-tok-kw? if,
    cc-here-vaddr skip-if-zero
    swap >r
    cc-parse-stmt-fwd
    r> cc-emit-jmp-vaddr
    cc-patch-rel32-to-here
    exit,
  then,
  cc-putback-token choose-stmt ;
' loop-stmt is cc-parse-stmt-fwd
```

```forth run=loop
compile-file
```

Use the [build function](cc-first.md#try-it) in the same shell.
Save the C example above in `"$work/test.c"`.

```sh
python3 ../tools/steps.py loop > "$work/cc.fth"
build < "$work/test.c"
```

Expect 356 bytes and `exit 42`.

The test `x < 42` needs a value to branch on. The full
expression parser includes a level for comparisons. Its
`cc-parse-rel` uses the same loop as our `sum` with a different
set of operators. For signed `int`, `cc-emit-cmp-lt` emits a
comparison that produces C's 1 for true and 0 for false. At
40, 41 and 42 those results are 1, 1 and 0. Only the last
one takes the jump out.

After `skip-if-zero` the Forth data stack holds two numbers. The first
is the address the condition will have in memory. The second
is the file offset of the four bytes we need to fill in.
`swap >r` puts the address on the return stack. While it waits
there we compile one assignment. The token `x` passes through
`loop-stmt` and `choose-stmt` to `basic`.

| File offset | Bytes | What the processor does |
|---|---|---|
| `0xdd` | `8d 45 f8` | Find `x` for the comparison. |
| `0x10c` | `0f 84 3a 00 00 00` | If false, jump to `0x14c`. |
| `0x145` | `89 01` | Store the new value of `x`. |
| `0x147` | `e9 91 ff ff ff` | Jump back to `0xdd`. |

```sh
od -An -tx1 -j268 -N6 "$work/out"
od -An -tx1 -j327 -N5 "$work/out"
```

Start with the last row. `r>` retrieves the destination for
`cc-emit-jmp-vaddr`. After the five bytes of the jump we're
at `0x14c`. Both addresses include the same load address, so
it cancels in the subtraction. We get `0xdd − 0x14c = −0x6f`,
or `91 ff ff ff` low byte first.

Now patch the forward jump. The distance is
`0x14c − 0x112 = 0x3a`. What if we'd patched it before
writing the backward jump? When `x` reached 42 we'd land
on the jump back to the comparison and keep testing 42
forever. With those five bytes included we reach `return`
and get 42.

In `cc/112-cc-stmt.fth`, `cc-parse-if` adds a second jump
when it sees `else` so the true path skips the alternative.
`cc-parse-while` keeps lists of jumps for `break` and
`continue`. We know both destinations. A `break`
goes to the exit and a `continue` goes to the comparison.

## Change the body

Replace `x = x + 1;` with `{ x = x + 1; x = x + 1; }`.
Predict the two jump distances before rebuilding. Will the exit
status tell the two versions apart?

<details>
<summary>Hint about the size</summary>

Measure the first assignment from `0x112` up to `0x147`.
The braces add a scope and no instructions.

</details>

<details>
<summary>Check the two jumps</summary>

Another `0x35` bytes moves the exit to `0x181`. The forward
distance becomes `0x181 − 0x112 = 0x6f`. The backward distance
becomes `0xdd − 0x181 = −0xa4`, or `5c ff ff ff`. One trip
through the body now gives 42. We test twice and still exit
with 42.

</details>

The body repeats an operation in one function. What would
it take to [ask another function for a value](cc-functions.md)?
