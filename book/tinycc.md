# Where the two builds agree

In our one-line program and in the first TinyCC, the instruction
that calls `main` starts at file offset `0x90`. The destination of
that call depends on what the compiler writes before `main`.

## Move main by one function

Keep our original line of C intact. Add a **wrapper**, a function
that calls the original and does some work of its own.

The first line declares a function called `app`. The directive
`#define main app` tells the preprocessor to replace `main` with
`app` from that point on. Which of the two functions spelled
`main` will the entry routine call? What will the shell see?

```c example=compiler status=43
int app(void);
int setup(void) { return 1; }
int main(void) { return setup() + app(); }

#define main app
int main(void) { return 42; }
```

Work out the five bytes of the call at `0x90`. The compiler writes
these functions back to back in source order. The declaration of
`app` takes no space. The first function, `setup`, starts at `0xc0`.
Like our [original function](cc-program.md#finish-a-call-after-writing-it),
it takes 12 bytes for the prologue, 12 for the explicit return
and 9 for the fallback return.

The wrapper makes two calls of its own. Which one needs a
[fixup in the arena](arena.md#reserving-space-for-the-compiler)?

<details>
<summary>Check the names and the calls</summary>

The first `main` keeps its name. The preprocessor renames the
second one to `app`. The entry routine calls the wrapper, which
adds the 1 from `setup` to the 42 from `app`. The shell sees **43**.

`setup` occupies 33 bytes, or `0x21`. The wrapper starts at
`0xc0 + 0x21 = 0xe1`. Measure from the byte after the call,
`0x95`. The distance is `0xe1 − 0x95 = 0x4c`, so the five bytes
are `e8 4c 00 00 00`. A distance of `0x51` means you measured
from the start of the call.

Inside the wrapper, the compiler already knows the address of
`setup`. For `app` it has only a declaration. It records the place
to patch, then fills in the distance when it reaches the renamed
function.

</details>

<details>
<summary>Build the wrapper and inspect the call</summary>

Save the C file as `wrapper.c` in `forth-bootstrap/`. Use the
[same compiler job](load.md#try-it) as before. Under QEMU, prefix
both `./seed-forth` and `"$work/wrapper"` with `qemu-i386`.

```sh
work=$(mktemp -d)
(
  set -eu
  ./seed-forth forth/010-lib.fth tests/cc/job.fth "$work/wrapper" wrapper.c
  wc -c < "$work/wrapper"
  od -An -tx1 -j144 -N5 "$work/wrapper"
  status=0
  "$work/wrapper" || status=$?
  printf 'exit %s\n' "$status"
)
```

Here `-j144` skips `0x90` bytes. Expect three lines.

```text
315
e8 4c 00 00 00
exit 43
```

</details>

## Change the input, keep the compiler

Compare the call to `main` in all three files. Where does the
last call land?

| Executable | File size | Call at `0x90` |
|---|---:|---|
| `return 42;` | 226 bytes | `e8 2b 00 00 00` |
| Wrapper | 315 bytes | `e8 4c 00 00 00` |
| First TinyCC | 975,624 bytes | `e8 2a 10 00 00` |

<details>
<summary>Decode the call in TinyCC</summary>

There's `2a` again. In `b8 2a 00 00 00` it was the value 42.
Here `e8` tells us to read the next four bytes as a
[call distance](cc-program.md#finish-a-call-after-writing-it).
The bytes `2a 10 00 00` give us `0x102a`, low byte first.
Adding that distance to the offset after the call gives
`0x95 + 0x102a = 0x10bf`. That's where `main` starts in our
first TinyCC.

</details>

The TinyCC job loads the same Forth compiler. Its driver calls
`cc-native-program`, just as [`tool-main` did](load.md#where-does-compilation-end).
That word writes the entry routine first. It can only fill in the
distance once it finds `main` in the C source.

The new input, `tinycc/direct-input.c`, includes `mes-libc.c` first
and TinyCC's `tcc.c` second. The first file supplies the parts of
GNU Mes 0.28's C library TinyCC needs. It starts by including
`tinycc/mes-libc-native.c`, where this project replaces the Mes
startup code. That file defines several functions before `main`.
Look for the wrapper in its last seven lines.

```c
int
main (int argc, char **argv)
{
  __init_io (argc, argv, argv + argc + 1);
  exit (__native_main (argc, argv));
}
#define main __native_main
```

The call at `0x90` reaches the wrapper's `main`. The preprocessor
renames TinyCC's own `main` in `tcc.c` to `__native_main`, just as
it renamed ours to `app`. The wrapper sets up input and output,
passes the command line to TinyCC and gives its result to `exit`.

<details>
<summary>Compare the two Forth jobs</summary>

As in [the small job](load.md), arguments 3 and 4 supply the output
and input paths. Arguments 5 and 6 tell the preprocessor where to
find the Mes headers.

```forth file=tinycc/jobs/tcc-first.fth
\ tinycc/jobs/tcc-first.fth -- the i386 seed's job that compiles the
\ first tcc.
\
\     seed-forth forth/010-lib.fth tinycc/jobs/tcc-first.fth \
\         OUT SOURCE INCLUDE INCLUDE-LINUX
\
\ The library reads this file because it is the second argument, and the
\ four after it are arguments 3 to 6: the file to write, direct-input.c,
\ and Mes libc's include and include/linux/x86, which are pass1.kaem's
\ include paths for Mes libc on x86.  SOURCE is the one file of C the
\ compiler reads, and quoted includes are looked for beside it.  The host
\ (tinycc/build-first-tcc.sh) and the boot
\ (tinycc/one-boot-disk.py) run this job with their own paths.
include forth/layers.fth
: tcc-output  [lit] 3 arg ;
[lit] 4 arg dup zlen cc-prep-source-name
[lit] 5 arg dup zlen cc-prep-add-include
[lit] 6 arg dup zlen cc-prep-add-include
[lit] 4 arg cc-input-file
include tinycc/tcc-compile.fth
```

The first two lines of the body of `tcc-main` match `tool-main`
exactly. The third calls a different file writer. It requests mode
0600 when creating the file. The host build script can now use the
newly built `chmod` to make it executable.

```forth file=tinycc/tcc-compile.fth
\ tinycc/tcc-compile.fth -- the native-mode driver that compiles the
\ i386 first tcc.
\
\ Loaded by the seed's job, tinycc/jobs/tcc-first.fth, after the
\ compiler (forth/layers.fth) and after the job has taken four paths
\ from its command line: tcc-output, a word that pushes the output file's
\ name with its NUL, and the source's name and the two include paths,
\ given to cc-prep-source-name and cc-prep-add-include.  The C the
\ compiler then reads is exactly direct-input.c.  Forth does all the
\ preprocessing and emits one complete static i386 ELF: no assembler,
\ linker or host C compiler takes part.
\
\ The compiled program has ILP32 types (cc/060-cc-types.fth), a private
\ all-stack call ABI, float and double as 8-byte bit patterns only, and
\ the one system call primitive of cc/119-cc-runtime.fth.
[lit] 8388608 cc-arena-map
variable tcc-fd
variable tcc-pointer
variable tcc-count
\ Unlike the legacy single-write helper, check every write and the close.
: tcc-write-output
  tcc-output [lit] 577 [lit] 384 open
  dup 0< if, [lit] 121 die then, tcc-fd !
  cc-out-buf tcc-pointer ! cc-out-pos @ tcc-count !
  begin, tcc-count @ while,
    tcc-fd @ tcc-pointer @ tcc-count @ write
    dup 0< if, [lit] 122 die then,
    dup 0= if, [lit] 123 die then,
    dup tcc-pointer +! tcc-count @ swap - tcc-count !
  repeat,
  tcc-fd @ close if, [lit] 124 die then, ;
: tcc-main
  cc-load-files cc-preprocess cc-out-init cc-globals-init
  cc-emit-elf-header cc-native-program cc-finalize-globals cc-finalize-elf
  tcc-write-output bye ;
tcc-main
```

</details>

So far we've followed the Forth compiler as it writes a program.
Now the program it wrote is itself a C compiler. Give it TinyCC's
source and it can build the next compiler.

## What starts the machine?

In the exercises, Linux was already running. Now start at the top
of [our map](start.md#the-whole-bootstrap-on-one-page). How early
can we use the library's [`cell[]`](library.md#where-the-next-byte-goes)?
Follow it through the boot selected by `--forth`.

The machine's firmware, the BIOS, loads sector 0. Its 512 bytes
are the only program we supply in executable form on the disk.
The code in `boot/sector.s` reads sectors 1 through 256 into
memory, switches the processor to 32-bit mode and starts reading
Forth text. The first eleven words include `:`,
`dup`, `+` and `;`. We could already define `: twice dup + ;` here.
As in the exercises, `21` is decimal and each cell holds 64 bits.
The calling convention is the same too. The top cell lives in
`edx:eax` and a padded return address takes one cell.

Two files extend that dictionary. `boot/primitives.fth` uses
`c,` to write machine code for words such as `*` and `syscall6`.
`boot/reader.fth` supplies `key`, `token` and `find`. Counting only
the 512 bytes would miss some work for a reader. These two files
and `boot/resume.fth` spell out another 296 machine-code bytes as
numbers. Each instruction has a comment. Run `python3 boot/test.py`
with GNU binutils and QEMU to check those instructions. The
test also stops inside the sector's `+` and checks that its return
address leads back to `cell[]` before and after the kernel starts.

Now we can load the same `forth/010-lib.fth` we used on Linux. There's
no file to open yet. [`start-files`](control.md#crossing-a-file-boundary)
sees a zero argument pointer, so `key` keeps reading from memory.

Before we add the assembler, `boot/resume.fth` saves the address
of the newest dictionary entry. Following its links will take us
back through the library all the way to the words in the sector.

### One word on both sides of the kernel

Find `eax ebx mov,` in `boot/kernel.fth`. It tells the assembler to
write an instruction that copies EBX into EAX. Here are the words
that do the work, from the library and `boot/x86.fth`.

```forth
: cell[]  swap 8 * + ;
: reg-no $7 and ;
: modrm, reg-no swap cell[] c, ;
: mov, $89 c, modrm, ;
```

`mov,` emits the opcode `89`. The next byte must name both registers.
The assembler gives EAX the value `C0` and EBX the value `C3`.
Follow `modrm,` with the stack top on the right. All values in
this table are hexadecimal.

| After | Stack | Why |
|---|---|---|
| `eax ebx` | `C0 C3` | The destination comes first. |
| `reg-no` | `C0 03` | Keep the low three bits of the source. |
| `swap` | `03 C0` | Give `cell[]` an index and a base. |
| `cell[]` | `D8` | Adding eight times 3 to `C0` puts 3 in bits 3 through 5. |
| `c,` | empty | Write the byte after `89`. |

The assembler in `boot/assemble.fth` gives `c,` its own output
cursor. The bytes `89 D8` go into the kernel. The dictionary
stays intact. When a jump needs a label farther ahead, the first
pass records label addresses. `resolve` in `boot/passes.fth` resets
the cursor and rewinds the input to the kernel text. On the second
pass the assembler can calculate every jump distance.

Now the kernel starts. It reads files and commands from the disk
starting at sector 257. Here are the two commands for the full build.

```text
/seed-forth /boot/start.fth
/x86/bin/kaem --verbose
```

The kernel reserves file number 4 for `/seed-forth`. Reading it
gives us the **resident dictionary**. These are the definitions
kept in memory starting at `0x30000`. The last cell holds the link
we saved before adding the assembler.

Running `/seed-forth` makes the kernel jump to `enter` in
`boot/resume.fth`. There's no ELF to load. The word `resume` opens
the file named by argument 1. This time `start-files` sees the
argument list and switches `key` to file input.

The first command loads the compiler and builds `/x86/bin/kaem`,
the command runner on the second line. When the compiler reaches
a function body, `cc-native-function` in `cc/117-cc-native-program.fth`
records its address.

```forth excerpt=cc/117-cc-native-program.fth lines=47-47
  cc-here-vaddr nc-id @ cc-sym-val cell[] !
```

The function's address waits underneath the symbol number and
the base of the table. **The same `cell[]` that helped write `D8`**
computes the address of the slot. Then `!` stores the function's
address there.

### What survives a second call?

On each call, the kernel clears the job's working memory.
Some library words still jump to faster versions there. What
would happen if we called one now? We'd jump into cleared memory.
So `resume` first restores the bytes those jumps replaced.

Then `resume` puts the saved link back at the head of the dictionary.
That takes the assembler out of the search. New words start at
`0x0805A000` and link back to the resident words at `0x30000`.
Each job loads the C compiler afresh. The library stays in place,
along with a variable called `runs` that counts the calls.

Try a shorter build that runs `/seed-forth /answer.fth` twice.
Each time, `boot/answer.fth` builds this table and reads one entry.

```forth excerpt=boot/answer.fth lines=3-5
: twice dup + ;
create answers  21 twice ,  22 twice ,
runs @ 1- answers cell[] @
```

What number will it print each time? From `forth-bootstrap/`, use
Python 3, GNU binutils for x86 and `qemu-system-x86_64`. Allow
4 GiB for the guest.

```sh
python3 boot/build.py --run
```

<details>
<summary>Check the two calls</summary>

The commas store 42 and 44 in consecutive cells. On the first
call, `runs @ 1-` gives 0, so the program reads the cell at
`answers` and prints **42**. On the second it gives 1, so the
program reads eight bytes farther on and prints **44**. If the
counter started over with each job, we'd see 42 twice.

</details>

<details>
<summary>Follow the counter in the two source files</summary>

Find `variable runs` below. It allocates one cell before the
kernel starts. Then find `runs @ 1+ runs !` inside `resume`.
This line executes each time the kernel calls Forth.

```forth file=boot/resume.fth
\ The compiler redirects some library words to faster code in its job
\ arena. The kernel clears that arena between jobs. Undo the redirects
\ before using any word that could still jump there.
\
\ One log entry holds two cells, the address and the original eight
\ bytes. A native! writes five bytes. Undo in reverse order in case a
\ word was patched twice. The log at B008 has room for 255 entries.
: used $B000 ;
: slot $B008 used @ + ;
0 used !

: remember
  used @ 4080 = if, 3 die then,
  dup slot !  @ slot 8 + !
  used @ 16 + used ! ;
: apply-patch native! ;
: native!  >r dup remember r> apply-patch ;

\ The only arithmetic used on the way back is the sector's own +.
: unpatch
  used @ 0= ?exit
  used @ -16 + used !
  slot 8 + @  slot @ !
  unpatch ;

\ A job can also redirect the library's deferred literal compiler.
' push-imm64, constant default-literal
' compile-literal defer-code-size + constant literal-hook
variable runs
: resume
  unpatch
  default-literal literal-hook !
  $9710 @ latest !
  $805A000 here-addr !
  0 include-depth !
  1 arg 0 0 open dup 0< if, 1 die then, input !
  runs @ 1+ runs !
  start-files
  interpret ;

\ The kernel jumps here with argc on the stack and argv just above.
code: enter
c{ BE 00 90 05 08 }              \ mov esi, 0x8059000
c{ 8D 44 24 04 }                 \ lea eax, [esp+4]
c{ 89 46 28 }                    \ mov [esi+40], eax
c{ 31 C0 }                       \ xor eax, eax
c{ 99 }                          \ cdq
] resume [

\ File 4 exposes the resident dictionary to the exporter. Its last
\ cell points to the newest header so a reader can follow the links.
\ The kernel reads the first two fields as adjacent 32-bit pointers.
' enter $9700 !
latest @ $9710 !
latest @ ,
here $9704 !
```

The job reads the counter. It never writes it.

```forth file=boot/answer.fth
\ The same job runs twice. Its table is fresh each time, but runs
\ belongs to the dictionary the sector built before starting the kernel.
: twice dup + ;
create answers  21 twice ,  22 twice ,
runs @ 1- answers cell[] @

\ Print the tens digit, then subtract its contribution to get the units.
: print-digit 48 + emit ;
dup 10 / dup print-digit
10 * - print-digit
10 emit
```

</details>

### The first job on either disk

The default boot starts with builder-hex0's 512-byte sector.
It assembles the kernel from hexadecimal text. The kernel runs
one extra command before the two above.

```text
hex0 /seed/000-seed.hex0 /seed-forth
```

Here `/seed-forth` is the 854-byte executable from the exercises.
The kernel's shell can pass only one argument. To give the seed
both the library and the first job, the disk writer puts them in
one file, `/boot/start.fth`, with a newline between them. On the
Forth disk the library is already resident, so that file contains
only the job. In both boots, `2 arg` gives zero on the first call
and the interpreter reads the job that builds `kaem`.

<details>
<summary>How later commands select a different job</summary>

Now look at the start of a later command, run by `kaem`.

```text
/seed-forth /boot/start.fth /tinycc/jobs/tool.fth /x86/bin/catm …
```

This time `2 arg` points to `/tinycc/jobs/tool.fth`. The library
opens that job. If it returns, `boot-only` sees the argument and
exits before it can build `kaem` again.

```forth file=tinycc/jobs/build-kaem.fth
\ tinycc/jobs/build-kaem.fth -- compile kaem on the first Forth run.
\ The seed reads the library and this job together in /boot/start.fth.
\ The resident Forth already has the library, so its file holds just
\ this job.  Later runs must stop here if the job in argument 2 returns.
: boot-only  2 arg if, bye then, ; boot-only
include forth/layers.fth

\ boot-string ( "text" -- zaddr )  Keep the next token with its NUL.
: boot-string  here s, 0 c, ;
boot-string /x86/bin/kaem constant tool-output

\ Read the same unit as tinycc/build-tools.sh.  The last file gives
\ the directory for quoted includes.
boot-string tinycc/m2libc-native.c cc-input-file
boot-string tinycc/m2libc-kaem.c cc-input-file
boot-string vendor/mescc-tools/Kaem/variable.c cc-input-file
boot-string vendor/mescc-tools/Kaem/kaem_globals.c cc-input-file
boot-string vendor/mescc-tools/Kaem/kaem.c
dup cc-input-file dup zlen cc-prep-source-name
include tinycc/tool-compile.fth
```

</details>

By default `kaem` reads `kaem.run` in its current directory, here
`/`. The script calls `/seed-forth` repeatedly to build eleven tools.
Those tools check, unpack and prepare the three source archives.
Forth then runs the TinyCC job on the prepared sources
(`tcc-0.9.26-1147-gee75a10c` and the library). This gives us
the first TinyCC, `/usr/bin/tcc-mes`.

Predict the final value of `runs`. Count one call for `kaem`, eleven
for the installed tools and one for TinyCC. There's a wrinkle.
Before we can build the installed versions of `ungz` and `untar`,
we need early copies to unpack the source of the patching tool.
Those two calls bring the total to **15**. The host follows the
dictionary links to `runs` and checks that count after the boot.

## Compare the right files

Either boot gives us the same `tcc-mes`, built with our compiler
written in Forth. Now compare it with a build from another project.
The live-bootstrap project builds its `tcc-mes` with MesCC, the C
compiler in GNU Mes. Both projects then follow
`steps/tcc-0.9.26/pass1.kaem`.
`tcc-mes` builds `tcc-boot0`, which builds `tcc-boot1`, which builds
`tcc-boot2`. The script installs that last build as `tcc`.

**Read across each row** to compare the two routes. The table
shows the first eight hex digits of each SHA-256 digest from
`tinycc/README.md`. The checks use all 64. Where do the digests
first agree? Which two compilers produced that pair of files?

| File in `/usr/bin` | Forth route | Published by live-bootstrap | Reference for the Forth route |
|---|---|---|---|
| `tcc-mes` | `92d11438` | `2b15c85f` | Local pin |
| `tcc-boot0` | `c1696e57` | `ea464b2f` | Local pin |
| `tcc-boot1` | `d9116def` | `d9116def` | Published digest |
| `tcc` | `b9dce87d` | `b9dce87d` | Published digest |

<details>
<summary>Find the two compilers that produced the first match</summary>

The first match is **`tcc-boot1`**. Look one row up. The Forth
route used the `tcc-boot0` whose digest begins `c1696e57`.
The other route used the one beginning `ea464b2f`.

</details>

How can different compilers write the same bytes? Imagine changing
the message our compiler prints for [error 131](cc-expressions.md#two-other-ways-to-make-42).
The compiler would still give us the same 226 bytes for `return 42;`
because that program never needs the error message. Likewise, two
builds of `tcc-boot0` can agree on this job and disagree on another.

**Read down one column** and the digest changes again. The
script now uses `tcc-boot1` to rebuild the startup code and C
library, then to compile TinyCC again. With a new compiler and
freshly built libraries, the next build can produce different
bytes. Both routes agree on that result too.

A **pin** is an expected digest recorded in advance. Who supplied
the reference for each check?

- The first two files must match this project's own pins in
  `tests/pins/tinycc.sha256`. A change to `tcc-boot0` fails the
  check even if the final `tcc` still matches.
- The last two compilers and six installed library files must match
  live-bootstrap's `tcc-0.9.26.x86.checksums`. Of the 32 files the
  host reads back from the boot, only these eight are checked
  against those published digests.
- Both boots check the same 31 outputs. The **32nd file**,
  `/seed-forth`, depends on the boot. The default checks the ELF
  against the [pin from our first exercise](start.md#try-the-first-file).
  With `--forth` the host checks the resident dictionary at export
  time against the `resident.bin` entry in `boot/pins.sha256`.

Suppose `tcc-boot1` already has the digest of the final `tcc`,
and the final `tcc` still matches. Does the check pass?

<details>
<summary>Check the intermediate build</summary>

It fails at `tcc-boot1`. That row requires the digest beginning
`d9116def`. Getting `b9dce87d` one build early changes the result
we set out to reproduce. The host replay in `tinycc/README.md`
records this outcome when the first TinyCC starts with extra
features enabled.

</details>

<details>
<summary>Reproduce the host comparison or the full boot</summary>

Start in the pinned `forth-bootstrap/` checkout on x86-64 Linux with
Python 3 and `curl`. Only the default boot needs the fourth archive,
builder-hex0. These scripts recreate their own output directories under
`build-out/`.

```sh
git submodule update --init --recursive
python3 tools/fetch-archives.py
```

**On the host.** With native IA32 support, run
`tinycc/build-first-tcc.sh`. Expect a 975,624-byte first compiler
with digest prefix `92d11438`. To check the call at `0x90` (144 in
decimal), run

```sh
od -An -tx1 -j144 -N5 build-out/tinycc/tcc-first
```

Expect `e8 2a 10 00 00`. For the host replay, run `tests/tinycc/junction-check.sh`.
It needs working bubblewrap namespaces. Bash runs the extracted
commands under Linux. This checks the transition to the published
files without booting builder-hex0.

**In one boot.** You can start here directly after fetching the
archives. Allow room for a 4 GiB guest. With native IA32 support and
writable `/dev/kvm`, run `tests/tinycc/one-boot-check.sh`. Otherwise,
with both QEMU user and system emulation installed, run

```sh
I386_RUNNER=qemu-i386 QEMU_ACCEL=tcg tests/tinycc/one-boot-check.sh
```

The first setting runs i386 programs that prepare the disk on the
host. The second runs the guest in software. Either way, look for
`one-boot-check: OK, 32 files`. Adding `--probe` checks prerequisites
without doing the build.

**To start in Forth**, use the same checkout with GNU binutils for
x86. This run needs only the three archives in `tinycc/SOURCES`
and QEMU system emulation. Expect 31 shared outputs, the
resident dictionary and a line beginning `resident Forth: 15 jobs`.

```sh
QEMU_ACCEL=tcg tests/tinycc/one-boot-check.sh --forth
```

To watch `cell[]` run, use `python3 boot/trace.py`. It stops at
the first call during kernel assembly and in each compiler job.
Watch the caller change from `modrm,` to `cc-macro-hash-reset`,
which clears the macro table. The address of `cell[]` stays the
same. This separate run ends inside the job that builds `tcc-mes`.

</details>

We use live-bootstrap's published digests without rerunning MesCC.
Agreement is evidence about the files we checked. Both routes
share sources, build commands and a target, so they could share
a defect.

## Rebuild the path from memory

Start with the 512-byte Forth sector. Draw the steps that lead
to `tcc-boot1`. Where does `cell[]` first help us write an x86
instruction? Which step first compiles C? When does TinyCC take over?

<details>
<summary>Check your sketch</summary>

The sector reads Forth definitions, including the library and the
assembler. The assembler uses `cell[]` to encode register numbers
as it writes the kernel. The kernel calls back into the resident
dictionary to run the first job. That job loads the compiler and
builds `kaem` from C. Under `kaem`, Forth builds the tools that
prepare the sources, then builds `tcc-mes`. Now TinyCC takes over.
`tcc-mes` builds `tcc-boot0`, which builds `tcc-boot1`.

If you drew a separate executable for the compiler written in
Forth, look back at [the job that compiled 42](load.md#where-does-compilation-end).
The job loads and runs those definitions in the same process.

</details>

The first 512 bytes could already double 21. Every time `cell[]`
computes a slot, it still calls the `+` we started with. That
dictionary grew to run the compiler that built our first TinyCC.
Two builds later, the digest of `tcc-boot1` matches the one
live-bootstrap published.
