# Where does x keep its value?

There's only one `x` to store. How many times will the processor
have to find its address?

```c example=compiler status=42
int main(void) { int x = 21; return x + x; }
```

Mark each place in the line where you expect a read or a write.
Predict how many copies of `8d 45 f8` you'll see. Those three
bytes find the address of `x`.

Use the [Bash setup](cc-first.md#set-up-the-file) and save the C
above in `"$work/test.c"`.

```sh
build locals < "$work/test.c"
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

Our last `main,` expected `return` immediately after the opening
brace. Let's use `cc-parse-compound` to read a whole block.
Its loop calls `cc-parse-stmt-fwd` for each item.
We already know how to give a deferred word a new action.
This time we'll change two of them.

1. `compile-file` will call `framed-main` through `program`.
   That gives us a place to reserve space for locals.
2. Inside `cc-parse-compound`, `cc-parse-stmt-fwd` will call
   `basic`. It can recognize a declaration as well as a return.

For `x + x` we need a parser that accepts names. Our `sum`
could only start a product with a number. By calling the
bootstrap's `cc-parse-return` we get its `cc-parse-expr` too,
including the rule for a name.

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

## Give x a slot

When `cc-native-local-declaration` reads `x`, the slot count
is zero. A four-byte `int` fits in one eight-byte slot.
So `cc-ninstall-symbol` records `x` as a local of type `int`
in slot 0. We can look up that entry by name in the compiler's
**symbol table**.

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

Test your own version with `build < "$work/test.c"`, then repeat
the [byte check](#where-does-x-keep-its-value).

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
build locals < "$work/test.c"
od -An -tx1 -j200 "$work/out"
```

<details>
<summary>Hint about the copy</summary>

Draw one box for each declaration. Which box receives the
value of `x` before the assignment?

</details>

<details>
<summary>Check the three slots</summary>

Three slots take 24 bytes, rounded up to 32. Slot 1 at
`ebp − 16` gets a copy of 21. Slot 2 at `ebp − 24` gets 5.
The assignment writes 26 to slot 0 at `ebp − 8`. The copy
in `y` stays 21, so the status is 47.

</details>

We found the same slot three times even as the stack moved.
What if an [`if` block](cc-branch.md) declares another `x`?
Which slot will we read inside the block, and which one after it?
