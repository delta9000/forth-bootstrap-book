# Recognize a return statement

Give `digits` the whole line and it stops at the `i` of `int`.
What should we accept before we reach 42? Write down a pattern
with one blank.

```text
int  main  (  void  )  {  return  NUMBER  ;  }  end of input
```

Reading one token at a time and checking that pattern gives us
our first **parser**. Spaces in the pattern separate tokens.
The C input can write `main(void)` without the spaces.

## Ask for one token

We can now trade our decimal loop for the lexer that contains
[its close relative](cc-input.md#read-just-enough).
`cc-next-token-keep` makes one token current. Look at its kind
before using its other fields. If we want `;`, the number 59
in `tok-num` alone won't do. Why?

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
the required kind above it. `take` checks the kind and leaves
the 59 for the second comparison. `keyword` works the same way
with a keyword ID.

`main` is an identifier, a name the programmer can choose. We
want exactly the four bytes saved by `s, main`. Checking the
length first rules out `mainly`. The constant `lparen` supplies
the character code for `(`, a token the library would otherwise
read as the start of a Forth comment.

## Give the blank a name

We can compile just one kind of expression so far. Later we'll
want to change that rule without rewriting `result,`.
A **deferred word** gives us a name now and lets us choose
its action later. Tick takes the execution
token of `number,` and `is` installs it in `expression`.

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

`result,` compiles a call to `expression`. Each time that
call runs, `expression` fetches its current action. Later we
can install another action with `is` and the existing call
will use it. You can find the implementation under
[deferred words in the library](control.md#who-reads-the-next-token).

Our pattern is spread across three words. `open-main` gets
us through the opening brace. `result,` checks `return`,
compiles the expression and takes the semicolon. `close-main`
demands a closing brace and the end of the input. The lexer
skips whitespace, so we can end the line with a newline now.

```forth run=literal
simple
```

```sh
python3 ../tools/steps.py literal > "$work/cc.fth"
printf '%s\n' 'int main(void) { return 42; }' > "$work/answer.c"
build < "$work/answer.c"
```

The same 98 bytes now come from a line of C. We've checked the
shape of `main`, but the instructions still go straight to
Linux. There is no function call yet.

**Your turn.** Which demand fails if we leave out the
semicolon? What if we put it back but leave an extra 7 after
the brace? Keep `answer.c` for later and pipe the variants in.

```sh
printf '%s\n' 'int main(void) { return 42 }' | build || echo "stopped at $?"
printf '%s\n' 'int main(void) { return 42; } 7' | build || echo "stopped at $?"
```

<details>
<summary>Check the first unexpected token</summary>

With no semicolon, `punct` gets `}`. The kind matches but the
character code differs. With the extra 7, `tk-eof take` gets a
number. Both stop with status 1 and an empty output file.
Changing the literal to 17 should give `exit 17`.

</details>

This is a teaching grammar. We test small decimal integers
and well-formed input apart from the deliberate mistakes.
The lexer recognizes more spellings than we handle here.
The next problem is `50 - 2 * 4`. What happens to the
50 when we load the 2? First, [give each value a place](cc-output.md).
