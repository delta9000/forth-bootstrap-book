# Where the two builds agree

The C startup code we supply has a `main`. So does TinyCC.
Let's try the same arrangement in a program we can trace by hand.

Our one-line program takes **226 bytes**. The first TinyCC takes
**975,624 bytes**. In both files the call to `main` starts at
**`0x90`**. Which bytes change when we move `main`?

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
adds the 1 from `setup` to the 42 from `app`. The wrapper returns **43**.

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
[same compiler job](load.md#rebuild-the-reference) as before.

```sh
(
  set -eu
  wrapper_dir=$(mktemp -d)
  python3 boot/lesson.py cc wrapper.c -o "$wrapper_dir/wrapper"
  od -An -tx1 -j144 -N5 "$wrapper_dir/wrapper"
  python3 boot/lesson.py exec "$wrapper_dir/wrapper"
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

In the last row, read the four bytes after `e8`, low byte first.
Add that distance to `0x95`. Where does TinyCC's call land?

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

Which `main` did we just find? The compiler reads one file,
`tinycc/direct-input.c`. It includes `mes-libc.c`, then TinyCC's
`tcc.c`. The first brings in the parts of GNU Mes 0.28's C library
that TinyCC needs. It starts with our own startup code in
`tinycc/mes-libc-native.c`. Just as we declared
`app` before calling it, this file declares `int __native_main ();`
before the wrapper. Here are its final seven lines.

```c
int
main (int argc, char **argv)
{
  __init_io (argc, argv, argv + argc + 1);
  exit (__native_main (argc, argv));
}
#define main __native_main
```

The call at `0x90` reaches the wrapper's `main`. The `#define`
comes *after* that definition. As with
[`values.h`](cc-prep.md#move-one-definition-to-a-header),
the preprocessor remembers the macro when it returns from the
include. By the time it reads `tcc.c`, `main` means `__native_main`.
The wrapper sets up input and output and passes the command line
to TinyCC.

Our small wrapper returned 43 to the entry routine at `0x95`.
This one calls `exit` with TinyCC's result. We can still find
the exit instructions at `0x95`, but we never reach them on
that path.

<details>
<summary>Compare the two Forth jobs</summary>

[The small job](load.md#where-does-compilation-end) names `/out`
and `/src/input.c` in Forth.
This job gets its output and input paths from arguments 3 and 4.
Arguments 5 and 6 tell the preprocessor where to find the Mes headers.

```forth file=tinycc/jobs/tcc-first.fth
\ tinycc/jobs/tcc-first.fth -- the Forth job that compiles the
\ first tcc.
\
\     /seed-forth /boot/start.fth /tinycc/jobs/tcc-first.fth \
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
0600 when creating the file. The guest kernel ignores the mode,
so `kaem` can run `tcc-mes` as soon as Forth closes the file.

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

Compiling TinyCC is Forth's **last** job. Who prepares the
sources and asks Forth to compile them?

On the short disk [our kernel](boot.md#one-word-on-both-sides-of-the-kernel)
ran `/answer.fth` twice. On the full disk it reads these two
commands instead.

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
But its own source is inside the live-bootstrap archive. After
job 10, `sha256sum` checks all three archives. The early tools
can unpack enough of live-bootstrap for job 11. Why unpack
the same archive again after job 13?

The early `untar` reads only the 100-byte name field. The path to
`simple-patch.c` fits in 97 bytes. The path to TinyCC's patch
`remove-fileopen.before` needs 110. Two versions of TinyCC
have a file with that name. The patched `untar` joins the prefix
and the name, so the two files land in different directories.

</details>

After job 14, `kaem` runs the tools to unpack and patch TinyCC,
prepare the Mes headers and copy `tinycc/direct-input.c` to
`/direct-input.c`. On **job 15**, Forth compiles TinyCC
(`tcc-0.9.26-1147-gee75a10c`) with the Mes library. The result
is the 975,624-byte `tcc-mes`.

Forth has built a working TinyCC. If we let TinyCC rebuild
itself, how long will the choice of the first compiler leave
a trace in the files?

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

Which compiler will be the first to match? Could two different
copies of `tcc-boot0` write identical files?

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

Two different copies of `tcc-boot0` produced the **first
matching compiler**, `tcc-boot1`. To check that
result yourself, [run the boot](#reproduce-the-boot). To finish
on paper, [draw the path from memory](#rebuild-the-path-from-memory).

## Reproduce the boot

Start in the pinned `forth-bootstrap/` checkout on x86-64 Linux.
Use Python 3.11 or later, Bash, Git, `curl` and
`qemu-system-x86_64` with SeaBIOS. The checks use GNU binutils,
coreutils, `awk`, `sed`, `grep` and `diff`. Allow 4 GiB for the
guest.

**Save any previous results you want to keep.** The build removes
and recreates `build-out/boot/tinycc/`, including its logs and exports.

```sh
git submodule update --init vendor/stage0-posix vendor/mescc-tools
git -C vendor/stage0-posix submodule update --init M2libc mescc-tools-extra
git -C vendor/mescc-tools submodule update --init M2libc
python3 tools/fetch-archives.py
./check-all.sh
```

Expect `resident Forth: 15 jobs` and `one-boot-check: OK, 32 files`.
The script builds a fresh disk under `build-out/boot/tinycc/`.
The guest overwrites its first sectors with the results.
Compare the first four lines of `export.sha256` in that directory
with the first four in `published.sha256`. The first two pairs
should differ and the last two should match.

Can you find the call to `main` in the guest's first compiler?
The first export starts with the 28-byte line
`src 975624 /usr/bin/tcc-mes` including its newline. Skip that
line and another 144 bytes to get to offset `0x90` in the file.

```sh
od -An -tx1 -j172 -N5 build-out/boot/tinycc/disk.img
```

Expect `e8 2a 10 00 00`. That's the call we worked out at the
start of the chapter.

In the [sector exercise](boot.md#what-can-one-sector-do) we
doubled 21 in Forth. Give the installed `tcc` the same calculation
in C. Where will the system call that ends this program come from?

```c
int twice(int n) { return n + n; }
int main(void) { return twice(21); }
```

Run `python3 tests/tinycc/answer.py` after the build. It checks the
six files it needs against the published digests, then puts them
and the C source on a fresh exercise disk. TinyCC links our
functions with the startup files and libraries. The guest kernel
runs the result. Look for `guest TinyCC: twice(21) exited 42`.
The test script itself exits with zero when the check passes.

<details>
<summary>Compare the startup code before and after linking</summary>

Did TinyCC change the instructions that ask the kernel to exit?
The test normally deletes the executable when it finishes. Use
Python's debugger to pause at the success message on line 65
of `tests/tinycc/answer.py`. Ask `readelf` which calls the linker
has to fill in. Then print the bytes from `crt1.o` and from
the program that just ran.

```sh
python3 -m pdb -c 'break 65' -c continue tests/tinycc/answer.py <<'PDB'
!rc = subprocess.call(['readelf', '-r', folder / 'crt1.o'])
p (folder / 'crt1.o').read_bytes()[0x68:0x76].hex(' ')
p program.read_bytes()[0xa8:0xb6].hex(' ')
continue
quit
PDB
```

Find the row ending in `main`. It tells the linker to patch a
four-byte field at offset `0x35` in the code section. Back up
one byte to find the call opcode at `0x34`.

The code starts at file offset `0x34` in the object and `0x74`
in the executable. Add `0x34` to each to get `0x68` and `0xa8`,
the starts of these two rows.

```text
e8 fc ff ff ff 89 c3 b8 01 00 00 00 cd 80
e8 22 00 00 00 89 c3 b8 01 00 00 00 cd 80
```

Why does the object hold `fc ff ff ff`, or −4? The linker
measures from the start of the field (`R_386_PC32`). The processor
counts from the end, four bytes later. The −4 makes up the
difference.

In the executable the field starts at `0xa9`. The linker wrote
`0xcf − 0xa9 − 4 = 0x22`. Add that to the next instruction's
offset, `0xad`, and we land at `main` at `0xcf`. The bytes
after the call are identical. Compare them with
[our first exit](cc-first.md#work-backward-from-exit).

</details>

<details>
<summary>How does Forth start TinyCC with eleven arguments?</summary>

The built-in shell gives a program just one argument after its
name. But a Forth job can ask the kernel to replace it with a
different program. That's system call 11, `execve`. We supply the
name of the executable, a list of pointers to argument strings
and an empty list of environment strings.

```forth file=tests/tinycc/answer.fth
\ execve reads consecutive four-byte pointers. Each ! stores a pointer
\ and four zero bytes, so the list always ends with a null pointer.
create args 12 4 * allot
variable next-arg
args next-arg !
: arg,  here s, 0 c, next-arg @ ! 4 next-arg +! ;
arg, /tcc
arg, -nostdlib arg, -static arg, -o arg, /out
arg, /crt1.o arg, /crti.o arg, /answer.c
arg, /libc.a arg, /libtcc1.a arg, /crtn.o
args ptr@ args next-arg @ 0 0 0 11 syscall6
1 die
```

Why does `next-arg` advance by **four** when `!` writes **eight**?
The guest uses 32-bit pointers. The low half of the cell holds
the address of the string we just copied. Its high half is zero.
The next pointer overwrites those zeros. After the last argument,
`next-arg @` points to the final zero, so it also serves as the
address of the empty environment list.

`args ptr@` reads the pointer to `/tcc`. The first argument is
that same name. On success TinyCC takes over and the Forth job
never reaches `1 die`. When TinyCC exits, the kernel can run
`/out` just as it did in the [first C lesson](cc-first.md).

</details>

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

<details id="the-first-job-on-either-disk">
<summary>Read the job that builds kaem</summary>

The library stays in memory. The disk writer puts the following
job in `/boot/start.fth`. On the first call, `2 arg` gives zero. Forth reads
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
\ Only the appendix boot puts the library in /boot/start.fth too.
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

Back to [our first question](start.md). Where does the call to
the kernel come from? In both programs, `main` returns 42 to
its caller. **The startup code asks the kernel to exit.**

In our 226-byte program Forth put the call to `main`
at [file offset `0x90`](cc-program.md#start-the-executable).
TinyCC linked in `_start` from `crt1.o` and put the call at
`0xa8`. Each call saves the address of the next instruction,
five bytes on. So `main` returns to the code at `0x95` in the
first file and `0xad` in the last.

At both places we find the [nine bytes we wrote by hand](cc-first.md#work-backward-from-exit).
`89 c3` moves the answer from `eax` to `ebx`. This time it
came from `twice(21)`.
`b8 01 00 00 00` puts 1 in `eax`. At `cd 80` the kernel gets
the same request we made in [Forth with `syscall6`](reader.md#crossing-into-the-kernel).
Exit with **42**.
