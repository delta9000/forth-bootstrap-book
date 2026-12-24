# Recognize a return statement

`digits` stops at the `i` of `int`. Let's teach the compiler
what to expect all the way to the closing brace. Will the
extra text make the executable any bigger?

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

If you're typing along, remove the last line, the one
starting with `read-source start-file decimal`. Keep the
definitions. We'll reuse `read-source` and `require`, and let
the [lexer](cc-input.md#read-just-enough) take over from `decimal`.

Each call to `cc-next-token-keep` gives us one token. Watch what
`punct` checks before it looks at the value.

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
length first rules out `mainly`. The constant `lparen` supplies the code
for `(`. A bare `(` starts a Forth comment. We could also write
`[char] (` here because `[char]` reads the next token itself.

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

Tick finds the code address of `number,`. The word `is` installs
it as the action of [`expression`](control.md#who-reads-the-next-token)
so we can keep `result,` when the action changes.

In `return 42;`, `keyword` consumes `return`. Then `number,` reads
42 and writes `b8 2a 00 00 00`. Only now does `punct` check for
`;`. If that check fails we never reach `finish-file`, so the
bytes stay in the buffer. Even after `;`, `close-main` demands
a closing brace and the end of the input.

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

Try one more spelling. Keep the first input free of newlines.

```sh
printf '%s' 010 | build digits
printf '%s\n' 'int main(void) { return 010; }' | build literal
```

The decimal loop gives 10. The C lexer sees a leading zero
and reads `010` in base eight, giving 8. Stick to small
decimal integers without leading zeros for now.

For `50 - 2 * 4` we'll need to save the 50 before we load the 2.
[How much room does one value need?](cc-output.md)
