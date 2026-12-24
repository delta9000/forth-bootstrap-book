# Where does x keep its value?

The old `main` needed no space for locals. Give it one number
to keep. How many times will it have to find that number's
address?

```c example=compiler status=42
int main(void) { int x = 21; return x + x; }
```

Mark each place in the line where you expect a read or a write.
Predict how many copies of `8d 45 f8` you'll see. Those three
bytes find the address of `x`.

Use the [Bash setup](cc-first.md#set-up-the-file) and save the C
above in `"$work/test.c"`. Start reading at offset 200 (`0xc8`).
That's the [size field](cc-program.md#finish-a-call-after-writing-it)
where we saw four zeros.

```sh
build locals < "$work/test.c" &&
  od -An -tx1 -j200 -N38 "$work/out"
```

Expect 272 bytes and `exit 42`. Look for the three copies of
`8d 45 f8`. The first gives us a place to put 21. The other
two let us get it back.

Could the compiler just remember that `x` means 21? Imagine
adding `x = x + 1;` before the return. We'd need 21 on the right
of `=` and 22 in the sum. Let's give this **local variable** a
place in the frame of `main`.

## Read a whole block

Our `main,` expected `return` just after `{`. Now the first
token there is `int`. Keep `compile-file` and `open-main`.
Give `program` a new action, `framed-main`, that can reserve
space for locals and call `cc-parse-compound` to read the block.

The block reader calls a deferred word, `cc-parse-stmt-fwd`,
for each item. We'll give it an action of our own, `basic`.
Look for the two lines with `is` below.

If you're typing along, remove the final `compile-file` before
adding these definitions.

```forth step=locals
8388608 cc-arena-map

: basic
  cc-next-token-keep
  kw-int cc-tok-kw? if, cc-native-local-declaration exit, then,
  kw-return cc-tok-kw? if, cc-parse-return exit, then,
  [char] { cc-tok-punct? if, cc-parse-compound exit, then,
  tok-kind @ tk-ident = require
  cc-parse-expr-stmt ;
' basic is cc-parse-stmt-fwd

: framed-main
  open-main
  cc-here-vaddr cc-main-vaddr !
  ty-int 0 ty-make cc-native-return-type !
  0 cc-fn-local-count !
  0 cc-emit-prologue
  cc-out-pos @ 4 - >r
  cc-parse-compound
  tk-eof take
  cc-emit-zero-edx:eax cc-emit-epilogue
  cc-fn-local-count @ 8 * 16 cc-nalign
  r> cc-out-patch-4le ;
' framed-main is program
```

The first line gives the declaration parser the same 8 MiB
[arena](load.md#where-does-compilation-end) the full job uses.
After `open-main` takes the opening brace,
`cc-parse-compound` opens a **scope** for the block's names.
Each time around the loop, `basic` picks a parser from the
first token, here `int` and then `return`. The loop consumes
the closing brace itself. That leaves just the end of input
for `tk-eof take`.

## Who reads the sum?

Try our old `int main(void) { return 42; }` on paper.
Even a single number goes through the sum rule.

<div class="parser-routes">

| Question | `build main` | `build locals` |
|---|---|---|
| What does `program` call? | `main,` | `framed-main` |
| Who takes `return`? | `result,` inside `return,` | `basic` inside the block |
| Who parses `42`? | `expression` calls `sum` | `cc-parse-return` calls `cc-parse-expr` |

</div>

Our `sum` is still in the dictionary. The new route goes
through `cc-parse-expr` to the bootstrap's
own [sum and product loops](cc-expressions.md#one-number-and-a-semicolon),
`cc-parse-add` and `cc-parse-mul`. How do they get a value for `x`?

## Give x a slot

When `cc-native-local-declaration` reads `x`, the slot count
is zero. A four-byte `int` fits in one eight-byte slot.
So `cc-ninstall-symbol` records `x` as a local of type `int`
in slot 0. We can look up that entry by name in the compiler's
**symbol table**.

Now go back to `return x + x;`. Our `atom` would demand a
number at the first `x`. We already loaded the bootstrap's
`cc-parse-operand`. Find the extra choice inside it.

```forth excerpt=cc/100-cc-expr.fth lines=498-498
  tok-kind @ tk-ident = if, cc-parse-ident          exit, then,
```

`cc-parse-ident` looks up `x` with `cc-sym-find` and peeks
at the next token to check for a call. It sees `+`, gives it
back and calls `cc-parse-local-ref` to emit a load from slot 0.
The second `x` takes the same path and gives back the semicolon.

When `main` runs, the prologue sets the frame pointer `ebp`
to a fixed address. The stack pointer `esp` moves as we push
and pop values. Measure from `ebp` to find the same local
every time.

Slot 0 starts eight bytes below `ebp`. Slot 1 starts another
eight bytes down. The address of any slot is
`ebp − 8 × (slot + 1)`.

How much space should the prologue reserve? We write it
before seeing the declarations. `0 cc-emit-prologue` leaves
four zero bytes for the size. Subtract four from the output
position and save that file offset on Forth's return stack.

At the closing brace the compiler drops the block's names
but keeps the count. `cc-nalign` rounds the space for locals
up to a multiple of 16 bytes. Our one slot takes eight bytes,
so we reserve 16.
`r>` retrieves the offset so we can patch `10 00 00 00`
into the prologue at `0xc8`.

## Store once and read twice

Finish the compiler with the same run line as before.

```forth run=locals
compile-file
```

For your own version, repeat the [byte check](#where-does-x-keep-its-value)
with `build` in place of `build locals`. Keep the `&&` so Bash
only shows the bytes if the build succeeded.

After the four bytes for the frame size comes the first
`8d 45 f8`. It puts the address of `x` in `eax`. The last
byte, `f8`, gives the signed distance −8 from `ebp`.

At file offset `0xcc` we need that address for **initialization**.
The processor saves it on the stack, loads 21 into `eax`, then
recovers the address in `ecx`. At `0xdb`, `89 01` stores the
four bytes of `eax` there.

For each `x` in the sum, `cc-sym-find` finds the entry for
slot 0. Follow the address calculations at `0xdd` and `0xe7`.
In each case `8b 00` reads four bytes at the address in
`eax`, replacing that address with 21. Saving the first
operand moves `esp`. Since `ebp` stays put, the second read
still works. The program exits with 42.

On paper, keep the declaration and change the return to
`return 21 + 21;`. Which parser gets the sum? How many
copies of `8d 45 f8` remain?

<details>
<summary>Check the parser and the bytes</summary>

`basic` still calls `cc-parse-return`, so `cc-parse-expr`
gets the sum. Both operands are numbers now. Only the store
that initializes `x` needs its address, so one copy remains.

</details>

## Change one copy

A statement beginning with `x` goes to
`cc-parse-expr-stmt`. The expression `x` names an object in
memory, making it an **lvalue**. Even after emitting a load,
`cc-parse-local-ref` remembers the slot. If `=` follows,
`cc-parse-native-assign` emits code to recover the address,
save it while evaluating the right side and store the result
there. That's **assignment**.

Insert `int y = x; int z = 5; x = x + z;` before
the return. Replace `x + x` with `x + y`. Predict the frame
size, the address that receives the last store and the exit
status. Save the changed C. This time read to the end of the
file so you can see the last store.

```sh
build locals < "$work/test.c" &&
  od -An -tx1 -j200 "$work/out"
```

<details>
<summary>Hint about the copy</summary>

Draw one box for each declaration. Which gets a copy of `x`?
Look for the last `8d 45 f8 31 d2 52 50` before the final
store (`89 01`). The first one belongs to the initialization.
Which address did the program save before reading `x + z`?

</details>

<details>
<summary>Check the three slots</summary>

Three slots take 24 bytes, rounded up to 32. Slot 1 at
`ebp − 16` gets a copy of 21. Slot 2 at `ebp − 24` gets 5.
The assignment writes 26 to slot 0 at `ebp − 8`. The copy
in `y` stays 21, so the status is 47.

</details>

In the original `x + x` program we found the same slot three
times even as the stack moved.
What if an [`if` block](cc-branch.md) declares another `x`?
Which slot will we read inside the block, and which one after it?
