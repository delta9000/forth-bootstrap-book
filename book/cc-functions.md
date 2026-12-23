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
build functions < "$work/test.c"
od -An -tx1 -j204 -N3 "$work/out"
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

The first line restores the bootstrap's statement parser for
nested bodies. The full function reader already calls that parser
for its outer block. `cc-skip-storage-quals` reads prefixes
such as `static` and leaves the first ordinary token available.
We keep reading declarations until we see end of input, then
check that required definitions were supplied.

The loop follows `cc-native-program`. We're still reading one
source buffer directly, so keep preprocessor directives out of
this job.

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
Then `e8 a9 ff ff ff` takes us backward to `twice`.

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

```c
int gap(int a, int b) { return a - b; }
int main(void) { return gap(49, 7); }
```

The compiler emits pushes for 49 first, then 7. Just before the
call we want the first argument at `esp`. Which one is there now?
What would `gap` return if we called it right away?

Save the new C in `"$work/test.c"`. Predict how many bytes
the caller must give back this time.

```sh
build functions < "$work/test.c"
od -An -tx1 -j343 -N6 "$work/out"
```

Expect 365 bytes and `exit 42`. In `81 c4 10 00 00 00`,
hex `10` gives back both eight-byte slots. But 7 was on top.
Calling immediately would give 7 − 49 = −42, or 214 in the low
byte. To get 42 the compiler emits a swap before the call.

```forth excerpt=cc/100-cc-expr.fth lines=268-274
: cc-native-reverse-args                         ( n -- )
  0
  begin, over 2 / over > while,
    dup 8 * >r
    over 1- over - 8 * r> swap cc-native-swap-args
    1+
  repeat, 2drop ;
```

Trace this word with a count of 2. The loop keeps the count
and an index on the Forth stack. `cc-native-swap-args` takes
two byte offsets from `esp` and emits instructions to exchange
those slots at run time. What offsets does it get?

<details>
<summary>Check the exchange</summary>

The stack starts the loop with `2 0`. Half of 2 is greater
than 0, so we enter the body. `dup 8 * >r` saves 0.
`over 1- over -` gives the index at the other end, 2 − 1 − 0.
Multiply by 8, retrieve 0 and swap. The offsets are `0 8`.
At index 1 the loop stops.

The exchange puts 49 at `esp` and 7 at `esp + 8`. Now `a` at
`ebp + 16` gets 49 and `b` at `ebp + 24` gets 7. Reversing those
values would change the sign of the result.

</details>

We reached `n` by adding a fixed distance to `ebp`. What if
we need a distance that [depends on the type](cc-memory.md)?
