# Recognize a return statement

`digits` stops at the `i` of `int`. Give the new compiler a
whole line of C. Will the extra text make the executable
any bigger?

Try it after the [Bash setup](cc-first.md#set-up-the-file).

```sh
printf '%s\n' 'int main(void) { return 42; }' > "$work/answer.c"
build literal < "$work/answer.c"
```

Expect `98` and `exit 42`. We check the shape of `main`, but
only the number contributes bytes to the load. The program
still asks the kernel to exit without calling a function.

Here's the pattern we accept, with one blank for the number.

```text
int  main  (  void  )  {  return  NUMBER  ;  }  end of input
```

Our first **parser** checks that pattern one token at a time.
The spaces above separate tokens. The lexer can read
`main(void)` without them and skip the final newline.

## Ask for one token

The [lexer](cc-input.md#read-just-enough) gives us one token
each time we call `cc-next-token-keep`. Suppose we expect a
semicolon. Could a programmer slip the number `59` past us?

```forth step=literal
include cc/050-cc-lex.fth
: take  cc-next-token-keep tok-kind @ = require ;
: keyword  tk-kw take tok-kw-id @ = require ;
: punct  tk-punct take tok-num @ = require ;

create name-main s, main
: open-main
  kw-int keyword  tk-ident take
  tok-str-len @ 4 = require
  tok-str-addr @ name-main 4 bytes-eq require
  lparen punct  kw-void keyword  [char] ) punct
  [char] { punct ;
: close-main  [char] } punct tk-eof take ;
```

The number `59` and the punctuation `;` both put 59 in `tok-num`.
In `[char] ; punct` the stack starts with 59. `tk-punct` puts
the required kind above it. `take` rejects a numeric token
right there. For punctuation it leaves 59 on the stack for
the second comparison. `keyword` works the same way with a
keyword ID.

`main` is an identifier, a name the programmer can choose. We
want exactly the four bytes saved by `s, main`. Checking the
length first rules out `mainly`. The constant `lparen` supplies
the character code for `(`, a token the library would otherwise
read as the start of a Forth comment.

## Give the blank a name

What will change when we allow arithmetic after `return`?
We can keep the checks for `return` and `;` if we give the
blank its own name. `expression` is a **deferred word**.
We can change its action later.

```forth step=literal
defer expression
: number,  tk-num take tok-num @ load, ;
' number, is expression

: result,  kw-return keyword expression [char] ; punct ;
: simple
  read-source start-file
  open-main result, close-main
  exit-code, finish-file ;
```

Tick takes the execution token of `number,` and `is` installs
it in `expression`. Each time `result,` calls
[`expression`](control.md#who-reads-the-next-token), it gets the
current action. For now that action checks for a number and
passes its value to `load,`.

`open-main` gets us through the opening brace. `result,`
handles everything inside. `close-main` demands a closing
brace and the end of the input.

```forth run=literal
simple
```

If you're typing along, try the opening example now with
`build` in place of `build literal`.

Which check fails if we leave out the semicolon? What if we
put it back but leave an extra 7 after the brace?

```sh
printf '%s\n' 'int main(void) { return 42 }' |
  build literal || echo "stopped at $?"
printf '%s\n' 'int main(void) { return 42; } 7' |
  build literal || echo "stopped at $?"
```

<details>
<summary>Check the first unexpected token</summary>

With no semicolon, `punct` gets `}`. The kind matches but the
character code differs. With the extra 7, `tk-eof take` gets a
number. Both stop with status 1 and an empty output file.

</details>

We've separated the return statement from the expression
inside it. Stick to small decimal integers for now. The lexer
recognizes more spellings than `load,` can handle.

For `50 - 2 * 4` we'll need to save the 50 before we load the 2.
[How much room does one value need?](cc-output.md)
