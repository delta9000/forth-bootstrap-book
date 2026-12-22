# Where the two builds agree

The compiler that translated `return 42;` can also build TinyCC.
In both executables the call to `main` starts at offset `0x90`.
Line up the five bytes of each call.

| Executable | File size | Call at `0x90` |
|---|---:|---|
| `return 42;` | 226 bytes | `e8 2b 00 00 00` |
| First TinyCC | 975,624 bytes | `e8 2a 10 00 00` |

There's `2a` again. In `b8 2a 00 00 00` it was the value 42.
Here `e8` tells us to read the next four bytes as a
[call distance](cc-program.md#finish-a-call-after-writing-it).
The bytes `2a 10 00 00` give us `0x102a`, low byte first.
Adding that distance to the offset after the call gives
`0x95 + 0x102a = 0x10bf`. That's where `main` starts in our
first TinyCC.

## Change the input, keep the compiler

How did `main` move from `0xc0` to `0x10bf` while the call stayed
at `0x90`? The TinyCC job loads the same Forth compiler. Its driver
calls `cc-native-program`, just as [`tool-main` did](load.md#where-does-compilation-end).
That word writes the entry routine first. It can only fill in the
distance once it finds `main` in the C source.

The new input, `tinycc/direct-input.c`, includes `mes-libc.c` first
and TinyCC's `tcc.c` second. The first file brings in the parts of
GNU Mes 0.28's C library TinyCC needs. Its first include,
`tinycc/mes-libc-native.c`, defines several functions before
`main`. Here are the last seven lines of that file.

```c
int
main (int argc, char **argv)
{
  __init_io (argc, argv, argv + argc + 1);
  exit (__native_main (argc, argv));
}
#define main __native_main
```

The macro takes effect **after** the function above. When the
preprocessor reaches TinyCC's own `main` in `tcc.c`, it substitutes
`__native_main`. The call at `0x90` reaches the library's `main`.
That function sets up input and output, passes the command line
to TinyCC and gives TinyCC's result to `exit`.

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

The [small program](cc-program.md#one-byte-the-shell-cannot-see)
let us check a load and a return. To test whether the new TinyCC
can read headers, generate code and write files, we'll ask it to
build another copy of itself.

## What starts the machine?

In the exercises Linux ran the seed. For the boot, start at the top
of [our map](start.md#the-whole-bootstrap-on-one-page). The host
assembles one executable for the disk, the 512-byte boot sector
of **builder-hex0**.

1. The boot sector assembles the rest of the kernel from hex0 text.
   The kernel assembles the Forth seed and a small command runner,
   `kaem-optional-seed`.
2. The runner starts the seed with the library and a job to build
   `kaem`. This new command runner takes over.
3. `kaem` starts the seed repeatedly to build eleven tools. The tools
   check, unpack and prepare the three source archives on the disk.
4. The seed runs the TinyCC job on the prepared sources
   (`tcc-0.9.26-1147-gee75a10c` and the library). The first compiler
   goes in `/usr/bin/tcc-mes`.

## Compare the right files

The live-bootstrap project builds its `tcc-mes` with MesCC, the
C compiler in GNU Mes. We build ours with the compiler written in
Forth. Both routes then follow `steps/tcc-0.9.26/pass1.kaem`.
`tcc-mes` builds `tcc-boot0`, which builds `tcc-boot1`, which builds
`tcc-boot2`. The script installs that last build as `tcc`.

Read down the two middle columns. The table shows the first eight
hex digits of each SHA-256 digest from `tinycc/README.md`. The
checks use all 64. Where do the two columns first agree?

| File in `/usr/bin` | Forth route | Published by live-bootstrap | Reference for the Forth route |
|---|---|---|---|
| `tcc-mes` | `92d11438` | `2b15c85f` | Local pin |
| `tcc-boot0` | `c1696e57` | `ea464b2f` | Local pin |
| `tcc-boot1` | `d9116def` | `d9116def` | Published digest |
| `tcc` | `b9dce87d` | `b9dce87d` | Published digest |

The first match is **`tcc-boot1`**. Look one row up. The compilers
that produced those matching files differ.

Why do we check the first two rows if we expect them to differ?
A **pin** is an expected digest recorded in advance. Its source
matters.

- The first two files must match this project's own pins in
  `tests/pins/tinycc.sha256`. A change to `tcc-boot0` fails the
  check even if the final `tcc` still matches.
- The last two compilers and six installed library files must match
  live-bootstrap's `tcc-0.9.26.x86.checksums`. Of the 33 files the
  host reads back from the boot, only these eight are checked
  against those published digests.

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
`one-boot-check: OK, 33 files`. Adding `--probe` checks prerequisites
without doing the build.

</details>

We use live-bootstrap's published digests without rerunning MesCC.
Both routes share sources, build commands and a target, so they
could share a defect.

We began by asking a 1,020-byte seed to add 21 and 21. The same
seed ran the Forth compiler that turned `return 42;` into machine
code and built our first TinyCC. Two builds later, the digest of
our `tcc-boot1` matches the one live-bootstrap published.
