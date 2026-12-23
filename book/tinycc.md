# Where the two builds agree

Our one-line C program takes **226 bytes**. The first TinyCC takes
**975,624 bytes**. In both files the call to `main` starts at
**`0x90`**. How can the call stay put when `main` moves?

Try it on paper with one extra function before `main`. Then we'll
find the call at that same offset in TinyCC.

## Move main by one function

The last line is our original program. Above it we've added
`setup` and a **wrapper**, a function that calls the original and
does some work of its own. Predict the exit status. Which `main`
does the entry routine call?

```c example=compiler status=43
int app(void);
int setup(void) { return 1; }
int main(void) { return setup() + app(); }

#define main app
int main(void) { return 42; }
```

The first line declares `app`. The preprocessor replaces `main`
with `app` only **after** it sees `#define main app`.

<details>
<summary>Check the exit status</summary>

The first `main` keeps its name. The preprocessor renames the
second one to `app`. The entry routine calls the wrapper, which
adds the 1 from `setup` to the 42 from `app`. The shell sees **43**.

</details>

Now predict the five bytes at `0x90`. Start with our
[original call](cc-program.md#finish-a-call-after-writing-it),
`e8 2b 00 00 00`. How much farther must it reach?

The compiler writes functions back to back in source order. The
declaration of `app` takes no space. At `0xc0`, `setup` takes 12
bytes for the prologue, 12 for the explicit return and 9 for the
fallback return.

<details>
<summary>Check the distance to the wrapper</summary>

`setup` occupies 33 bytes, or `0x21`. Add that to the old distance
and you get `0x2b + 0x21 = 0x4c`. The call is **`e8 4c 00 00 00`**.

Check it a second way. The wrapper starts at `0xc0 + 0x21 = 0xe1`.
Measure from the byte after the call, `0x95`. The distance is
`0xe1 − 0x95 = 0x4c`. If you got `0x51`, you measured from the
start of the call.

</details>

<details>
<summary>Which call inside the wrapper needs a fixup?</summary>

The compiler already knows the address of
`setup`. For `app` it has only a declaration. It records the place
to patch [in the arena](arena.md#reserving-space-for-the-compiler),
then fills in the distance when it reaches the renamed function.

</details>

<details>
<summary>Build the wrapper and inspect the call</summary>

Save the C file as `wrapper.c` in `forth-bootstrap/`. Use the
[same compiler job](load.md#try-it) as before. Under QEMU, prefix
both `./seed-forth` and `"$wrapper_dir/wrapper"` with `qemu-i386`.

```sh
wrapper_dir=$(mktemp -d)
(
  set -eu
  ./seed-forth forth/010-lib.fth tests/cc/job.fth "$wrapper_dir/wrapper" wrapper.c
  wc -c < "$wrapper_dir/wrapper"
  od -An -tx1 -j144 -N5 "$wrapper_dir/wrapper"
  status=0
  "$wrapper_dir/wrapper" || status=$?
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

Read the last row. Start at `0x95` and add the distance in the
four bytes after `e8`. Where does TinyCC's call land?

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

Why does the call stay put? All three jobs use the same Forth
compiler. [`cc-native-program`](load.md#where-does-compilation-end)
writes the entry routine **first**. The compiler records the address
of `main` when it finds the definition. After it reads the whole
file it fills in the four bytes after `e8`.

Which `main` did we just find? In `tinycc/direct-input.c`,
`mes-libc.c` comes before TinyCC's `tcc.c`. It supplies the parts of
GNU Mes 0.28's C library TinyCC needs. It begins by including our
startup code, `tinycc/mes-libc-native.c`. After several functions,
that file ends with these seven lines.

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
: tcc-output  3 arg ;
4 arg dup zlen cc-prep-source-name
5 arg dup zlen cc-prep-add-include
6 arg dup zlen cc-prep-add-include
4 arg cc-input-file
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
8388608 cc-arena-map
variable tcc-fd
variable tcc-pointer
variable tcc-count
\ Unlike the legacy single-write helper, check every write and the close.
: tcc-write-output
  tcc-output 577 384 open
  dup 0< if, 121 die then, tcc-fd !
  cc-out-buf tcc-pointer ! cc-out-pos @ tcc-count !
  begin, tcc-count @ while,
    tcc-fd @ tcc-pointer @ tcc-count @ write
    dup 0< if, 122 die then,
    dup 0= if, 123 die then,
    dup tcc-pointer +! tcc-count @ swap - tcc-count !
  repeat,
  tcc-fd @ close if, 124 die then, ;
: tcc-main
  cc-load-files cc-preprocess cc-out-init cc-globals-init
  cc-emit-elf-header cc-native-program cc-finalize-globals cc-finalize-elf
  tcc-write-output bye ;
tcc-main
```

</details>

## The first job on the full disk

We've seen the file Forth writes on its **last** job. To see how
the guest gets there, go back to the first job.

Return to [the kernel that Forth built](boot.md#one-word-on-both-sides-of-the-kernel).
On the short disk, the kernel ran `/answer.fth` twice. On the full
disk it reads these two commands instead.

```text
/seed-forth /boot/start.fth
/x86/bin/kaem --verbose
```

On the first line, `enter` passes the argument list to Forth
and calls `resume`. That word opens the file named by argument 1,
`/boot/start.fth`. Now `start-files` sees the argument list and
switches `key` to file input.

The first command **builds the program on the second line**.
The job in `/boot/start.fth` loads the C compiler and builds
`/x86/bin/kaem`, a command runner.

As the compiler loads, it calls the same `cell[]` that helped
the assembler write `D8`. Now it needs the address of each entry
in a table of macros.

<details>
<summary>Follow cell[] from the assembler into the first job</summary>

Before the compiler reads C, it clears the table. Here is the loop from
`cc/040-cc-prep.fth`. Each bucket holds the start of a list, or zero
if the bucket is empty.

```forth excerpt=cc/040-cc-prep.fth lines=248-252
: cc-macro-hash-reset
  0 begin, dup cc-name-buckets < while,
    0 over cc-macro-bucket cell[] !  1+
  repeat, drop ;
cc-macro-hash-reset
```

The last line runs the loop as the compiler loads. The loop keeps
the bucket number on the stack. `0 over`
puts a zero and a copy of the number above it. Then `cell[]`
computes the address for `!`.
If the first bucket starts at `0x86D8521`, which address will
the loop clear next?

On the [full build](#reproduce-the-boot), `python3 boot/trace.py`
follows the same call from `cell[]` at `0x305B3` to `+` at `0x7D83`.
Here are the first register number and the first two bucket numbers
it observes. The first instruction that needs `modrm,` uses register
0. Our [example with register 3](boot.md#one-word-on-both-sides-of-the-kernel)
comes later.

```text
kernel   0xc0      + 8 * 0 = 0xc0
kaem     0x86d8521 + 8 * 0 = 0x86d8521
         0x86d8521 + 8 * 1 = 0x86d8529
```

Bucket 1 starts eight bytes later at **`0x86D8529`**.

</details>

### Count the calls in the full build

After the first job, `runs` holds 1. The second shell command
starts `kaem`, which reads `/kaem.run`. Each `/seed-forth` line in
that script adds one to `runs`. Argument 1 still names
`/boot/start.fth`. This time argument 2 names a job, so the
[library opens that file](control.md#crossing-a-file-boundary)
before it can build `kaem` again. Each job loads the compiler afresh.

Count one call for `kaem`, eleven for the installed tools and one
for TinyCC. That makes 13. The last row says 15. Find the two
tools we build twice. What do we gain on the first pass?

| `runs` | What Forth builds |
|---|---|
| 1 | `kaem` |
| 2–8 | `catm`, `sha256sum`, `mkdir`, `cp`, `chmod`, `rm`, `match` |
| 9–10 | Early copies of `ungz` and `untar` in `/boot` |
| 11 | `simple-patch` |
| 12–13 | Patched copies of `ungz` and `untar` in `/x86/bin` |
| 14 | `checksum-transcriber` |
| 15 | `/usr/bin/tcc-mes`, the first TinyCC |

<details>
<summary>Account for the two extra jobs</summary>

We need `simple-patch` to change the source of `ungz` and `untar`.
But the source of `simple-patch` is inside an archive. The two
early copies unpack it. Jobs 9 and 10 make job 11 possible.
Job 11 gives us the tool we need for jobs 12 and 13.

</details>

The tools check, unpack and prepare three source archives. On
**job 15**, Forth compiles TinyCC (`tcc-0.9.26-1147-gee75a10c`)
with the Mes library. The result is the 975,624-byte `tcc-mes`.

**Pause at job 15.** We have a working C compiler. When you
[pick up here](#compare-the-right-files), ask which compiler
builds the next one and whether `runs` will change again.

## Compare the right files

With `runs` at 15, `kaem` runs `tcc-mes` to build `tcc-boot0`.
Each TinyCC builds the next one.

```text
Forth → tcc-mes → tcc-boot0 → tcc-boot1 → tcc-boot2
```

The script installs `tcc-boot2` as `tcc`. The counter stays at 15
because none of those later compilations calls Forth.

<details>
<summary>How the host checks the final count</summary>

At the end, the guest exports the results. This time it **reads**
`/seed-forth`. Reading file 4 copies the resident dictionary
starting at `0x30000`. The last cell holds the link saved before
we added the assembler. The host follows the links to `runs` and
checks that it holds 15. The snapshot leaves out the last job's
definitions and the sector itself. Even the `+` that `cell[]`
calls is outside those bytes.

</details>

We built `tcc-mes` with Forth and supplied our own startup and
system call code. The live-bootstrap project builds its first
TinyCC with MesCC, the C compiler in GNU Mes. How far do those
differences carry? We can compare the results using live-bootstrap's
[published digests](https://github.com/fosslinux/live-bootstrap/blob/a49273cbb5c381b851198bc1e53c294702f4f7c9/steps/tcc-0.9.26/tcc-0.9.26.x86.checksums)
without rerunning MesCC.

From `tcc-mes` onward both builds follow the compiler stages in
`steps/tcc-0.9.26/pass1.kaem`.

Before you look, predict where the builds first agree. Could
two different copies of `tcc-boot0` write identical files?

**Read across each row.** Find the first matching pair. Then
look one row up to identify the compilers that made those files.
The table shows eight digits of each SHA-256 digest from
`tinycc/README.md`. The host checks all 64 digits against the
reference in the last column. A **pin** is an expected digest
recorded in advance.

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
The routes share sources, build commands and a target, so they
could also share a defect.

**Read down one column** and the digest changes again. The
script now uses `tcc-boot1` to rebuild the startup code and C
library, then to compile TinyCC again. With a new compiler and
freshly built libraries, the next build can produce different
bytes. Both routes agree on that result too.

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
<summary>Account for all 32 files the host checks</summary>

- The first two files must match this project's own pins in
  `tests/pins/tinycc.sha256`. A change to `tcc-boot0` fails the
  check even if the final `tcc` still matches.
- The last two compilers and six installed startup and library files
  must match live-bootstrap's published digests. These six files
  come from the final compiler. It builds five as `tcc-boot2`, then
  builds `libgetopt.a` under its installed name, `tcc`.
- Another 21 tools and intermediate files have local pins. That
  makes 23 local checks and eight published ones.
- The **remaining file** of the 32 exports,
  `/seed-forth`, holds the resident dictionary on the direct boot.
  The host checks it against `resident.bin` in `boot/pins.sha256`.

</details>

**Pause at the first agreement.** Two different copies of
`tcc-boot0` produced matching `tcc-boot1` files. To check that
result yourself, [run the boot](#reproduce-the-boot). To finish
on paper, [draw the path from memory](#rebuild-the-path-from-memory).

## Reproduce the boot

Start in the pinned `forth-bootstrap/` checkout on x86-64 Linux
with Python 3, Bash, Git, GNU binutils, coreutils, `curl` and QEMU
system emulation. Allow 4 GiB for the guest. **Save any previous
results you want to keep.** The build removes and recreates
`build-out/boot/tinycc/`, including its logs and exports.

```sh
git submodule update --init vendor/stage0-posix vendor/mescc-tools
git -C vendor/stage0-posix submodule update --init M2libc mescc-tools-extra
git -C vendor/mescc-tools submodule update --init M2libc
python3 tools/fetch-archives.py $(awk '{print $2}' tinycc/SOURCES)
./check-all.sh --forth
```

Expect `resident Forth: 15 jobs` and `one-boot-check: OK, 32 files`.
The script builds a fresh disk under `build-out/boot/tinycc/`.
The guest overwrites its first sectors with the results.
Compare the first four lines of `export.sha256` in that directory
with the first four in `published.sha256`. The first two pairs
should differ and the last two should match.

In the [sector exercise](boot.md#what-can-one-sector-do) we
doubled 21 in Forth. Give the installed `tcc` the same calculation
in C. Where will the system call that ends this program come from?

```c
int twice(int n) { return n + n; }
int main(void) { return twice(21); }
```

With QEMU user emulation installed, run `python3 tests/tinycc/answer.py`
on your own successful build. This part runs on the host with
your permissions. The script checks the six files it
needs against the published digests, then runs the guest's TinyCC
under `qemu-i386`. TinyCC links our functions with the guest's
startup files and libraries. The script runs the resulting program
under `qemu-i386` too. Look for `guest TinyCC: twice(21) exited 42`.

<details>
<summary>Catch the first TinyCC in memory before Forth writes it</summary>

For a separate run with breakpoints, try `python3 boot/trace.py`.
It follows `cell[]` through the assembler and all fifteen jobs.
Watch the caller change from `modrm,` to `cc-macro-hash-reset`.
The last stop is `write` in the job that builds `tcc-mes`.
Remember its stack effect, `( fd address count -- result )`?
Before the kernel writes a byte, the debugger can read the count
and the address of the whole executable from the stack. It hashes
those 975,624 bytes in memory. Look for `92d11438` again.

</details>

<details>
<summary>Compare with the Linux exercises or the default builder-hex0 boot</summary>

For these commands, fetch the rest of the submodules and the
builder-hex0 archive.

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

**Boot builder-hex0.** Allow room for a 4 GiB guest. With native IA32 support and
writable `/dev/kvm`, run `tests/tinycc/one-boot-check.sh`. Otherwise,
with both QEMU user and system emulation installed, run

```sh
I386_RUNNER=qemu-i386 QEMU_ACCEL=tcg tests/tinycc/one-boot-check.sh
```

The first setting runs i386 programs that prepare the disk on the
host. The second runs the guest in software. Either way, look for
`one-boot-check: OK, 32 files`. Adding `--probe` checks prerequisites
without doing the build.

</details>

<details id="the-first-job-on-either-disk">
<summary>How the default builder-hex0 boot selects the same jobs</summary>

On the direct boot (`--forth`), the library stays in memory and
`/boot/start.fth` holds just the job that builds `kaem`.

The default boot starts with builder-hex0's 512-byte sector.
It assembles the kernel from hexadecimal text. Before the two
shell commands above, this kernel runs one extra command.

```text
hex0 /seed/000-seed.hex0 /seed-forth
```

Here `/seed-forth` is the 854-byte executable from the exercises.
The host checks it against [the seed pin](start.md#try-the-first-file).
Both boots use Forth to build `tcc-mes` and check the same 31
build products. Only `/seed-forth` differs.
The shell can pass only one argument, so the disk writer puts the
library and the first job in `/boot/start.fth`, separated by a
newline.

On either disk, `2 arg` gives zero on the first call. Forth reads
the job that builds `kaem`. Compare the start of the next call,
this time from `kaem`.

```text
/seed-forth /boot/start.fth /tinycc/jobs/tool.fth /x86/bin/catm …
```

Now `2 arg` points to `/tinycc/jobs/tool.fth`. The library opens
that job. If it returns, `boot-only` sees the argument and exits
before it can build `kaem` again.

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

## Rebuild the path from memory

Start with the 512-byte Forth sector. Draw the steps that lead
to `tcc-boot1`. Where does `cell[]` first help us write an x86
instruction? Which step first compiles C? When does TinyCC take over?

<details>
<summary>Check your sketch</summary>

The sector reads Forth definitions, including the library and the
assembler. The assembler uses `cell[]` to encode register numbers
as it writes the kernel. The kernel calls back into the resident
dictionary to run the first job. Each job loads the C compiler
afresh. The first builds `kaem` from C. Under `kaem`, Forth builds
the tools that prepare the sources, then builds `tcc-mes`.
Now TinyCC takes over.
`tcc-mes` builds `tcc-boot0`, which builds `tcc-boot1`.

If you drew a separate executable for the compiler written in
Forth, look back at [the job that compiled 42](load.md#where-does-compilation-end).
The job loads and runs those definitions in the same process.

</details>

On the full boot, `cell[]` called the sector's `+` in all fifteen
jobs. That's the `+` we used to double 21 in the sector exercise.
The last job built our first TinyCC.
Two builds later, the digest of `tcc-boot1` matched the one
live-bootstrap published.

Back to [our first question](start.md). Where did the system
call go? In the 226-byte program, `main` returned to
[`0x95` in the entry routine](cc-program.md#start-the-executable).
That routine handed 42 to Linux. We could move `main` and still
come back to the same place.

In our last program, the startup code and C library that TinyCC
linked in handle the exit. All `main` has to do is return the
value of `twice(21)`. The program exits with **42**. The test
script receives that number and exits with zero to report success.
