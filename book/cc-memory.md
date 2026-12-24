# Where is the second price?

Each pack lists a pencil count and a price per pencil in cents.
The first pack costs 15 cents and the second costs 42. How far does
the `+ 1` below move us through memory?

```c example=compiler status=42
struct Pack {
    char count;
    int price;
};

int main(void) {
    struct Pack packs[2] = {{3, 5}, {6, 7}};
    struct Pack *p = packs + 1;
    return p->count * p->price;
}
```

A **struct** groups named fields. Each pair in braces supplies
the fields of one `struct Pack` in order. Here `char` holds a
small number. The **array** `packs` puts two records side by
side. We count from zero, so `packs[1].price` names the second
price.

A `char` takes one byte and an `int` takes four. Would you expect
the second pack to start five bytes after the first?

Use the [Bash setup](cc-first.md#set-up-the-file) and save the C
above in `"$work/test.c"`. The `functions` job can already read
this program. If you've typed that job yourself, use
`build < "$work/test.c"` for both builds.

```sh
build functions < "$work/test.c" &&
  od -An -tx1 -j328 -N10 "$work/out"
```

Expect 442 bytes and `exit 42`. After the load of 1, look for
`c1 e0 03`. That's a shift left by three bits. Double 1 three
times and you get **eight bytes**. Where did the extra three
come from?

## Lay out one pack

Suppose the array starts at address 1000 in decimal. Where
would you put the first price if it had to start at a multiple
of four?

On this target the compiler starts each `int` field at an address
divisible by four. That's its **alignment**. The count occupies
1000. The first price starts at 1004. The three bytes between
them are **padding**.

| Element | Count | Padding | Price |
|---|---|---|---|
| `packs[0]` | 1000 | 1001–1003 | 1004–1007 |
| `packs[1]` | 1008 | 1009–1011 | 1012–1015 |

The second price starts at **1012**. Each pack takes eight bytes, so the array
occupies sixteen.

The **offset** of `price` counts bytes from the start of one
record. Here the offset is four bytes.

<details>
<summary>How does one byte of count lead to an offset of four?</summary>

To find the offset, `cc-nadd-field` rounds the size so far up to
the required alignment.

```forth excerpt=cc/115-cc-native.fth lines=53-55
: cc-nalign ( n alignment -- n' )
  dup 0 <= if, drop 1 then,
  dup >r 1- + r@ / r> * ;
```

Start with `1 4`. The alignment is positive, so skip the first
branch. `dup >r` saves a copy of 4 on the return stack. `1- +`
adds 3 to 1. Divide by the saved 4 to get 1, then multiply by
4 to get the offset, **4**.

</details>

## Put the array in the frame

Which [local slot](cc-locals.md) should name the start of
an array that takes two slots? Remember that slot 1 lies
below slot 0 and the second pack goes above the first.
So we want slot 1 at `ebp − 16`.

<details>
<summary>Trace the two results of the layout calculation</summary>

```forth excerpt=cc/115-cc-native.fth lines=469-470
: cc-native-local-layout ( -- slots slot )
  cc-nobject-size 7 + 8 / dup cc-fn-local-count @ + 1- ;
```

Adding 7 and dividing by 8 rounds the byte count up to whole
slots. For 16 bytes we get 2. We had no locals, so the second
result is 2 + 0 − 1 = 1.

</details>

In our example `ebp − 16` is 1000. Add eight to reach the second
pack in slot 0 at 1008 (`ebp − 8`). Add four more to reach its
price at 1012 (`ebp − 4`).
The next local, `p`, gets slot 2 at `ebp − 24`.

## Take one step and pick a field

A **pointer** holds an address. `struct Pack *p` tells the compiler
that `p` points to a pack. In `packs + 1`,
`packs` gives a pointer to the first element. Adding 1 advances
by one whole element. The pointer itself takes
[four bytes](cc-types.md#count-bytes-on-the-target). The size of
the pack determines the step we measured.

`cc-expr-left-step` looks up the size of a pack and passes 8 to
the instruction writer.

```forth excerpt=cc/090-cc-emit.fth lines=520-524
: cc-emit-scale-eax                               ( bytes -- )
  dup 1 = if, drop exit, then,
  dup 8 = if, drop cc-emit-shl-eax-3 exit, then,
  x{ 69 c0 } cc-emit-4le                          \ imul eax, eax, imm32
  x{ 99 } ;                                       \ cdq
```

The second branch writes the shift we saw at the start.
The program stores 1008 in `p`'s slot at `ebp − 24`. To find
`p->price`, do we add four to the address of the slot or to
the number stored there?

`*p` names the pack at that address. The arrow in `p->price`
is shorthand for `(*p).price`. Here's how `cc-parse-postfix-field`
uses the field name and the compiler's record of the layout.

```forth excerpt=cc/100-cc-expr.fth lines=592-594
  tok-str-addr @ tok-str-len @ cc-last-struct-desc @
  cc-find-field                                   ( offset )
  cc-emit-add-edx:eax-imm32
```

`cc-find-field` returns 4. The last word writes an addition.
At run time this gives the address **1008 + 4 = 1012**.
Which field needs a four-byte read, `count` or `price`?

To get the value for the multiplication, [`cc-emit-materialize`](cc-expressions.md#one-number-and-a-semicolon)
writes a four-byte read. Those bytes hold 7. For `count` the
offset is zero and the program reads just one byte at 1008.
The product is 6 × 7, or 42.

<details>
<summary>Find the step and the two reads in the executable</summary>

Look for the two field offsets immediately after each `05`.

```sh
od -An -tx1 -j328 -N10 "$work/out"
od -An -tx1 -j367 -N12 "$work/out"
od -An -tx1 -j390 -N11 "$work/out"
```

At file offset 328 find the load of 1 followed by `c1 e0 03 99`,
the shift and sign extension. At 367 and 390, `05` adds the
next four bytes to `eax` as an offset, first 0 then 4.
After `83 d2 00` carries into `edx`, compare the one-byte read
`0f be 00` with the four-byte read `8b 00`.

</details>

## Use one byte for the price

Change only `int price;` to `char price;`. Where is the second
price now? Will the shift survive? What status will we see?
If you're starting here, repeat the [Bash setup](cc-first.md#set-up-the-file)
and save the [opening program](#where-is-the-second-price) with
that change in `"$work/test.c"`.

<details>
<summary>Hint about alignment</summary>

A `char` can start at any byte. Draw the two packs again.

</details>

```sh
build functions < "$work/test.c" &&
  od -An -tx1 -j334 -N7 "$work/out" &&
  od -An -tx1 -j393 -N5 "$work/out"
```

Expect `exit 42` again. Both prices fit in one byte. The two
lines of bytes show what changed.

<details>
<summary>Check the step and the offset</summary>

Each pack now takes two bytes. If we again draw the array
starting at 1000, the second pack starts at 1002 and its price
is at 1003. At offset 334, `69 c0 02 00 00 00` multiplies
`eax` by 2. The next byte, `99`, extends the sign into `edx`.
At 393, `05 01 00 00 00` adds the new field offset of 1.

</details>

We gave the compiler `struct Pack` and `main` in one file.
TinyCC keeps its startup code and compiler in separate files.
How do we [give the lexer one buffer](cc-prep.md)?
