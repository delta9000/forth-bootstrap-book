# Come back for another test

The loop adds one to `x` twice. Does it test `x` twice too?

```c example=compiler status=42
int main(void) { int x = 40; while (x < 42) x = x + 1; return x; }
```

Write down the value of `x` each time you reach `<`. Circle
the ones that send you into the body. Predict the exit status.

Use the [Bash setup](cc-first.md#set-up-the-file) and save the C
above in `"$work/test.c"`.

```sh
build loop < "$work/test.c"
```

Expect 356 bytes and `exit 42`. The status tells us where
`x` ended up. To count the tests, follow the two jumps.

Replace `while` with `if` on paper. The test lets us in at 40,
the assignment leaves 41 and we fall through to `return`.
We can keep [`skip-if-zero`](cc-branch.md#skip-one-statement)
to leave the loop. We need one more jump after the assignment.
Save the address just before we compile the condition so we
can jump back to the instruction that reads `x` again.

If you're typing along, remove the final `compile-file` before
adding these definitions.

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

Run `build < "$work/test.c"` to test your own version. Which
of the two jumps will have a negative distance?

```sh
od -An -tx1 -j268 -N6 "$work/out"
od -An -tx1 -j327 -N5 "$work/out"
```

| File offset | Bytes | What the processor does |
|---|---|---|
| `0xdd` | `8d 45 f8` | Find `x` for the comparison. |
| `0x10c` | `0f 84 3a 00 00 00` | If false, jump to `0x14c`. |
| `0x145` | `89 01` | Store the new value of `x`. |
| `0x147` | `e9 91 ff ff ff` | Jump back to `0xdd`. |

At 40 and 41 the comparison gives 1. Each time we store the
next value and jump back. At 42 the comparison gives 0 and
we jump out. That's **three tests for two assignments**.

<details>
<summary>Where do the 1 and 0 come from?</summary>

The test `x < 42` needs a value to branch on. The full
expression parser includes a level for comparisons. Its
`cc-parse-rel` uses the same loop as our `sum` with a different
set of operators. For signed `int`, `cc-emit-cmp-lt` emits a
comparison that produces C's 1 for true and 0 for false.

</details>

After `skip-if-zero` the Forth data stack holds the address
of the condition and the file offset `0x10e`, in that order.
`swap >r` saves the address on the return stack. The offset
stays on the data stack while we compile the assignment.
This time `cc-parse-stmt-fwd` calls `loop-stmt`. The first
token is `x`, so `loop-stmt` hands it to `choose-stmt`, which
hands it to `basic`.

Start with the backward jump. `r>` retrieves the destination for
`cc-emit-jmp-vaddr`. After the five bytes of the jump we're
at `0x14c`. Both addresses include the same load address, so
it cancels in the subtraction. We get `0xdd − 0x14c = −0x6f`,
or `91 ff ff ff` low byte first.

Now patch the forward jump. Write at `0x10e`, but count from
`0x112`, just past those four bytes. The distance is
`0x14c − 0x112 = 0x3a`. What if we'd patched it before
writing the backward jump? When `x` reached 42 we'd land
on the jump back to the comparison and keep testing 42
forever. With those five bytes included we reach `return`
and get 42.

<details>
<summary>Where do else, break and continue jump?</summary>

In `cc/112-cc-stmt.fth`, `cc-parse-if` adds a second jump
when it sees `else` so the true path skips the alternative.
`cc-parse-while` keeps lists of jumps for `break` and
`continue`. We know both destinations. A `break`
goes to the exit and a `continue` goes to the comparison.

</details>

## Change the body

Replace `x = x + 1;` with `{ x = x + 1; x = x + 1; }`.
Predict the two jump distances before rebuilding. Will the exit
status tell the two versions apart?
Save the changed C, repeat the opening build and inspect
both jumps. The backward jump has moved.

<details>
<summary>Hint about the size</summary>

Measure the first assignment from `0x112` up to `0x147`.
The braces add a scope and no instructions. To see the
new jump, start five bytes before the new exit.

</details>

<details>
<summary>Check the two jumps</summary>

Another `0x35` bytes moves the exit to `0x181`. The forward
distance becomes `0x181 − 0x112 = 0x6f`. The backward distance
becomes `0xdd − 0x181 = −0xa4`, or `5c ff ff ff`. One trip
through the body now gives 42. We test twice and still exit
with 42.

```sh
od -An -tx1 -j268 -N6 "$work/out"
od -An -tx1 -j380 -N5 "$work/out"
```

</details>

In our first loop the jump back let us run one assignment twice.
Suppose `main` calls an earlier function to [double 21](cc-functions.md).
Where will that function find 21, and how will it get back to `main`?
