# How 21 becomes n

When the compiler reaches `n + n`, it hasn't read the 21.
Where should it tell the processor to look?

```c example=compiler status=42
int twice(int n) { return n + n; }
int main(void) { return twice(21); }
```

The caller `main` supplies an **argument**, 21. The **parameter**
`n` names it inside `twice`. Both reads of `n` need an address.
Our [first local](cc-locals.md#give-x-a-slot) lived eight bytes
below `ebp`. Would you look above or below `ebp` for an argument
that was already on the stack when `twice` began?

Use the [Bash setup](cc-first.md#set-up-the-file) and save the
C above in `"$work/test.c"`.

```sh
build functions < "$work/test.c" &&
  od -An -tx1 -j204 -N3 "$work/out" &&
  od -An -tx1 -j214 -N3 "$work/out"
```

Expect 301 bytes and `exit 42`. Both lines read `8d 45 10`.
Hex `10` puts `n` **16 bytes above** `ebp`. Who put those
16 bytes between us and 21?

## Make room for a second definition

Our `open-main` insists on the name `main`, and `tk-eof take`
insists the file end after one function. Replace those two
restrictions with a loop. At each turn we want a declaration
at the outermost level, so pass true to the declaration parser.
A declaration with a function body leads to `cc-native-function`.

If you're typing along, remove the final `compile-file` before
adding these definitions.

```forth step=functions
' cc-parse-stmt is cc-parse-stmt-fwd
: definitions
  begin,
    cc-skip-storage-quals cc-next-token-keep
    tok-kind @ tk-eof <> while,
    true cc-native-declaration
  repeat,
  cc-check-fns-defined ;
' definitions is program
```

```forth run=functions
compile-file
```

Use `build < "$work/test.c"` to test your own version.

What happened to [our statement parser](cc-loop.md)?
The same `compile-file` still calls `program`. The two lines
with `is` change where we go from there.

<div class="parser-routes">

| Which word runs? | `build loop` | `build functions` |
|---|---|---|
| When `compile-file` calls `program` | `framed-main` | `definitions` |
| When a block calls `cc-parse-stmt-fwd` | `loop-stmt` | `cc-parse-stmt` |

</div>

Follow `return n + n;`. Our `definitions` loop asks the bootstrap
to read the declaration of `twice`. Its function reader calls
`cc-parse-stmt` directly for that return. Put braces around the
return and the inner block reaches the same parser through
`cc-parse-stmt-fwd`. That's why we changed both lines.

After `twice`, the loop runs again for `main`.
`cc-skip-storage-quals` skips prefixes such as `static`.
At end of input we check that required definitions were supplied.
We still read one source buffer directly, so keep preprocessor
directives out of this job.

## Give n a slot

The two functions share a **calling convention**. It says where
to leave arguments and results and who restores the stack.
To push 21 just before the call, `main` uses the same instructions
that save the left side of a sum.

```forth excerpt=cc/090-cc-emit.fth lines=281-283
: cc-emit-push-edx:eax
  x{ 52 }                                         \ push edx
  x{ 50 } ;                                       \ push eax
```

The stack grows downward. Pushing the high half first leaves
the low four bytes at `esp`. Count down from there. The call
pushes a four-byte return address. The
[prologue](cc-statements.md#why-the-sign-extension-runs-twice)
saves four bytes of `ebp` and leaves an eight-byte gap.
That puts `ebp` exactly 4 + 4 + 8 bytes below 21.

<details>
<summary>How does the parser record that address for n?</summary>

At the opening brace, `cc-native-function` records the address
of `twice` in its symbol.

```forth excerpt=cc/117-cc-native-program.fth lines=47-47
  cc-here-vaddr nc-id @ cc-sym-val cell[] !
```

How does it get back to `n` after reaching the brace?
`cc-nfunction-suffix` saved the position just after `(` on
its first pass. `nc-params cc-lex-reset` rewinds there.
Now `cc-native-params` can install `n` like a local in the
new scope. The parser consumes the opening brace again.

```forth excerpt=cc/117-cc-native-program.fth lines=21-25
    nc-nlen @ if,
      sk-local 0 cc-native-param-count @ 3 + -
      cc-ninstall-symbol drop
    then,
    1 cc-native-param-count +!
```

Starting the count at zero gives slot −3. Substitute −3 into
`ebp − 8 × (slot + 1)` and we get `ebp + 16`. That's the
`8d 45 10` we found at offsets 204 and 214 (`0xcc` and `0xd6`).

</details>

Saving the first operand of `n + n` changes `esp`. The second
load still works because `ebp` stays put.

## Call twice from main

In the same 301-byte file, find the two pushes (`52 50`).
Which direction must the call (`e8`) go to reach `twice`?
How many bytes will the caller have to clear off the stack?

```sh
od -An -tx1 -j266 -N19 "$work/out"
```

The load of 21 (`b8 15 00 00 00 99`) and the pushes come first.
Then `e8 a9 ff ff ff` takes us backward to `twice`. Like the
[loop's `e9`](cc-loop.md), `e8` measures from the end of the
instruction. It also saves that address so `twice` can return
to the instruction that clears the argument.

The `(` after `twice` leads to `cc-parse-call`.
`cc-native-parse-args` compiles 21, emits both pushes and
returns the argument count, one. We save that count on Forth's
return stack.

<details>
<summary>Check the distance in each of the two calls</summary>

Give this word the recorded address of `twice`.

```forth excerpt=cc/100-cc-expr.fth lines=261-266
: cc-emit-call-vaddr
  232 cc-emit-byte                                \ E8 opcode
  \ At this point cc-out-pos@ points at the rel32 slot's first byte.
  \ rel32 = target - (cc-here-vaddr + 4)
  cc-here-vaddr 4 + -                             ( rel32 )
  cc-emit-4le ;
```

Writing `e8` at `0x112` takes us to `0x113`. Add four for
the distance field. The signed distance is
`0xc0 − 0x117 = −0x57`, giving `e8 a9 ff ff ff` low byte first.

The [entry call](cc-program.md#finish-a-call-after-writing-it)
still needs its fixup. With `twice` first, `main` starts at `0xfe`.
At `0x90` we get `e8 69 00 00 00` because `0xfe − 0x95 = 0x69`.
We'll meet a [forward call in C](tinycc.md) later.

</details>

While compiling `main`, Forth uses `r> cc-native-drop-args`
to retrieve the count and write `81 c4 08 00 00 00` just
after the call.

When `twice` returns, `eax` holds 42 and `esp` points at 21.
Popping 21 into `eax` would destroy our answer. The processor
adds eight to `esp` and leaves `eax` alone.

```forth excerpt=cc/090-cc-emit.fth lines=698-701
: cc-native-drop-args                             ( n -- )
  dup if,
    x{ 81 c4 } 8 * cc-emit-4le                    \ add esp, n*8
  else, drop then, ;
```

That accounts for the last six bytes in the dump. The caller
gets its space back and keeps 42. You can try the next call
in a fresh shell with just the [Bash setup](cc-first.md#set-up-the-file).

## Pass two arguments

With one argument, the first value pushed was also the last.
What lands at `ebp + 16` if we push a second value?

```c example=functions status=42
int gap(int a, int b) { return a - b; }
int main(void) { return gap(49, 7); }
```

The compiler emits pushes for 49 first, then 7. Just before the
call we want the first argument at `esp`. Which one is there now?
What would `gap` return if we called it right away?

Save the new C in `"$work/test.c"`. Predict how many bytes
the caller must give back this time.

```sh
build functions < "$work/test.c" &&
  od -An -tx1 -j343 -N6 "$work/out"
```

Expect 365 bytes and `exit 42`. In `81 c4 10 00 00 00`,
hex `10` gives back both eight-byte slots. But 7 was on top.
Calling immediately would give 7 − 49 = −42, or 214 in the low
byte. To get 42 the compiler emits a swap before the call.

## Which slots trade places?

The [price loop](control.md#add-up-the-prices) kept a sum and a
count. Here we keep the argument count and an index. Each trip
around the loop writes instructions to exchange the next pair of
slots, working from the ends inward.

```forth excerpt=cc/100-cc-expr.fth lines=268-274
: cc-native-reverse-args                         ( n -- )
  0
  begin, over 2 / over > while,
    dup 8 * >r
    over 1- over - 8 * r> swap cc-native-swap-args
    1+
  repeat, 2drop ;
```

The numbers on **Forth's stack** tell the compiler which slots
to swap. The arguments 49 and 7 will occupy those slots on the
**C program's stack** when it runs.

[`over ( a b -- a b a )`](words.md#with-the-library) copies the
second cell from the top. Start with count 2 and index 0.
Which cell does the second `over` copy?

<div class="stack-trace">

| After | Forth data stack |
|---|---|
| Start | `2` `0` |
| `over` | `2` `0` **`2`** |
| `2 /` | `2` `0` `1` |
| `over` | `2` `0` `1` **`0`** |
| `>` | `2` `0` `true` |
| Test at `while,` | `2` `0` |

</div>

The first copy gives us the count, the second the index.
`>` asks whether half the count is greater than the index.
The test consumes that flag and leaves both original cells.
After each exchange `1+` adds one to the index. When the test
fails, `2drop` removes the count and index.

How can the caller still clear the arguments? The last line
of `cc-native-parse-args` is `dup cc-native-reverse-args`.
The loop uses one copy of the count. The other goes back to
`cc-parse-call`.

Now try the body. `dup 8 * >r` saves the index in bytes on the
return stack. `1-` subtracts one, so `over 1-` gives the last
index. Follow the next `over -` to find the slot at the far end.
Which two byte offsets from `esp` reach `cc-native-swap-args`?

<details>
<summary>Check the exchange</summary>

| After | Data stack | Saved offset |
|---|---|---|
| `dup 8 * >r` | `2 0` | `0` |
| `over 1-` | `2 0 1` | `0` |
| `over` | `2 0 1 0` | `0` |
| `-` | `2 0 1` | `0` |
| `8 *` | `2 0 8` | `0` |
| `r>` | `2 0 8 0` | — |
| `swap` | `2 0 0 8` | — |

`cc-native-swap-args` consumes **0 and 8** and writes the
instructions to exchange those slots. That leaves `2 0`.
At index 1 the test asks whether 1 is greater than 1. We're done.

The exchange puts 49 at `esp` and 7 at `esp + 8`. Now `a` at
`ebp + 16` gets 49 and `b` at `ebp + 24` gets 7. Reversing those
values would change the sign of the result.

</details>

## What changes with three arguments?

Start with `3 0`. How many exchanges does the compiler emit?
Which value stays put? Subtracting `b` twice lets us detect a
mix-up between the second and third arguments.

```c example=functions status=42
int gap(int a, int b, int c) { return a - b - b - c; }
int main(void) { return gap(61, 7, 5); }
```

Save this in `"$work/test.c"` and run `build functions < "$work/test.c"`.

<details>
<summary>Check all three slots</summary>

The division in `3 2 /` drops the remainder and leaves 1. Only index 0
passes the test. The other index is 3 − 1 − 0 = 2. Swapping
offsets 0 and 16 moves 61 to the top and leaves 7 at offset 8.
The program returns 61 − 7 − 7 − 5 = **42**. Swapping the
last two arguments by mistake would give 61 − 5 − 5 − 7 = 44.

</details>

In `gap` we went from `a` to `b` by adding eight bytes, the size
of one argument slot. TinyCC will also have to step through
an array of pointers to argument strings. Should it add eight
there too? Let's find out what sets the step size by putting
two [packs of pencils](cc-memory.md) side by side.
