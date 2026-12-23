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

In the exercises Linux ran the seed. For the default boot, start at
the top of [our map](start.md#the-whole-bootstrap-on-one-page). The host
assembles one executable for the disk, the 512-byte boot sector
of **builder-hex0**.

The boot sector assembles the rest of the kernel from hex0 text.
The kernel then reads three commands from the disk.

```text
hex0 /seed/000-seed.hex0 /seed-forth
/seed-forth /boot/start.fth
/x86/bin/kaem --verbose
```

Who writes the program on the third line? The first command,
`hex0`, is part of the kernel. It reads two paths and assembles
the Forth seed. When the shell starts a program, it can pass
only **one argument**. So the second command gives the seed one
file containing both the library and its first job.

That job loads the C compiler and builds the command runner
`kaem` from C. It writes `/x86/bin/kaem`, the program the shell
can now run on the third line.

<details>
<summary>Can the boot sector itself run Forth?</summary>

Yes. Replace the first two rows of the map with one. The BIOS loads
a 512-byte Forth. That Forth reads text from disk and assembles both
the kernel and the 854-byte seed in memory. The kernel already has
a file called `/seed-forth` when it starts reading commands.

**Which command disappears?** Cross out the line beginning with
`hex0`. Keep the other two. The two boots must produce identical
copies of `/seed-forth`, all 854 bytes.

How can the sector encode a jump to a label it hasn't read yet?
As with the call to `main`, we measure from the end of the
instruction. This time we read the source twice. On the first
pass we record the address of each label. On the second we use
those addresses to fill in the distances.

The sector has 16-bit cells and reads hexadecimal numbers. The
seed has 64-bit cells and reads decimal numbers. Give both the
definition `: twice dup + ;`. Which one gets 42 from `21 twice`?

In the sector, `21` means 33, so doubling it gives 66. The seed
gets 42. We can watch it do that on a smaller disk. The kernel
runs just one command, `/seed-forth /answer.fth`, and echoes the
program name and argument on separate lines.

Try it from `forth-bootstrap/` with Python 3, GNU binutils for x86
and `qemu-system-x86_64`. Allow 4 GiB for the guest.

```sh
python3 boot/build.py --run
```

Look for `/seed-forth`, `/answer.fth` and `42` on successive lines.
Find `21 twice` in `boot/answer.fth`. Now open `boot/twice.fth`,
which runs in the sector alone. Why does it say `15 twice`?
The two files double the same number. Hexadecimal `15` is decimal
21. See `boot/README.md` to try the two-sector disk.

</details>

<details>
<summary>How one file gives the seed its first C job</summary>

The disk writer puts a newline between the [library](library.md)
and the job below. At the end of the library, `include-job` checks
for argument 2. On the first run `2 arg` gives zero, so the reader
continues into the job in the same file. The job names the C files
in order and uses the [same driver](load.md#where-does-compilation-end)
that wrote our program for 42.

Now look at the start of a later command, run by `kaem`.

```text
/seed-forth /boot/start.fth /tinycc/jobs/tool.fth /x86/bin/catm …
```

This time `2 arg` points to `/tinycc/jobs/tool.fth`. The library
opens that job. If it returns, `boot-only` sees the argument and
exits before it can build `kaem` again.

```forth file=tinycc/jobs/build-kaem.fth
\ tinycc/jobs/build-kaem.fth -- compile kaem on the first seed run.
\ The disk writer appends this job to forth/010-lib.fth.  The shell
\ passes only that file.  Later runs pass a second argument, the job
\ the library has just read, and must stop here if that job returns.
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
`/`. The script starts the seed repeatedly to build eleven tools. Those tools check, unpack and prepare the three source
archives. The seed then runs the TinyCC job on the prepared sources
(`tcc-0.9.26-1147-gee75a10c` and the library). This gives us
the first TinyCC, `/usr/bin/tcc-mes`.

## Compare the right files

The live-bootstrap project builds its `tcc-mes` with MesCC, the
C compiler in GNU Mes. We build ours with the compiler written in
Forth. Both routes then follow `steps/tcc-0.9.26/pass1.kaem`.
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
- The guest also sends back `/seed-forth`. The host checks its
  digest against the [same pin we used at the start](start.md#try-the-first-file).
  In the default boot two hex0 assemblers read the same text.
  In the direct Forth boot the sector assembles the seed from
  Forth source. All three results must match the same digest.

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
Python 3 and `curl`. The fourth archive is builder-hex0, used to make
the disk. These scripts recreate their own output directories under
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
and QEMU system emulation. It checks the same 32 files.

```sh
QEMU_ACCEL=tcg tests/tinycc/one-boot-check.sh --forth
```

</details>

We use live-bootstrap's published digests without rerunning MesCC.
Agreement is evidence about the files we checked. Both routes
share sources, build commands and a target, so they could share
a defect.

## Rebuild the path from memory

Start with the default 512-byte boot sector. Draw the steps that lead to
`tcc-boot1`. At each arrow, name the program that runs and what it
writes. Which step first compiles C? When does TinyCC take over?

<details>
<summary>Check your sketch</summary>

The boot sector assembles the kernel. The kernel assembles the
Forth seed. The seed loads the Forth definitions of the C compiler.
Its first C job builds the command runner `kaem`.
Under `kaem` the seed builds the tools that prepare the sources,
then builds `tcc-mes`. Now TinyCC takes over. `tcc-mes` builds
`tcc-boot0`, which builds `tcc-boot1`.

If you drew a separate executable for the compiler written in
Forth, look back at [the job that compiled 42](load.md#where-does-compilation-end).
The seed loads and runs those definitions in the same process.

</details>

We began by asking an 854-byte seed to add 21 and 21. That same
seed ran the Forth words that wrote the instructions for
`return 42;` and built our first TinyCC. Two builds later, the
digest of our `tcc-boot1` matches the one live-bootstrap published.
