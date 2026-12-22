# Where the two builds agree

We could spot the [difference between 42 and 298](cc-program.md#one-byte-the-shell-cannot-see)
because we knew which byte to look at. Our next executable is a
975,624-byte C compiler. This time we have another way to test it.
We can ask it to rebuild itself and compare the results with a
published build.

## Change the input, keep the compiler

The Forth job for TinyCC still takes one C file. Instead of the line
that returns 42, we give it `tinycc/direct-input.c`. Its includes
bring together TinyCC 0.9.26 (`tcc-0.9.26-1147-gee75a10c`), the parts
of GNU Mes 0.28's C library it needs, and the system call wrappers in
`tinycc/mes-libc-native.c`. Compiling them together lets every function
use the same calling convention, with eight-byte argument slots and
four-byte pointers.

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

Compare `tcc-main` below with `tool-main`. Both use the same parser
and instruction writers. The TinyCC driver creates the file with
mode 0600. The build script can now use the newly built `chmod` to
make it executable.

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

On Linux, `tinycc/build-first-tcc.sh` produces
`build-out/tinycc/tcc-first`. The boot puts the corresponding
compiler at `/usr/bin/tcc-mes`. To see how it gets there, go back
to the first row of [our map](start.md#the-whole-bootstrap-on-one-page).

## What starts the machine?

In the exercises Linux ran the seed. For the boot, the host assembles
one executable for the disk, the 512-byte boot sector of **builder-hex0**.

1. The boot sector assembles the rest of the kernel from hex0 text.
   The kernel assembles the Forth seed and a small command runner,
   `kaem-optional-seed`.
2. The runner starts the seed with the library and a job to build
   `kaem`. This new command runner takes over.
3. `kaem` starts the seed repeatedly to build eleven tools. The tools
   check, unpack and prepare the three source archives on the disk.
4. The seed runs the TinyCC job. From here, TinyCC can compile its
   own source.

## Compare the right files

The live-bootstrap project builds its first TinyCC with MesCC,
the C compiler in GNU Mes. We build ours with Forth. Both routes
then follow `steps/tcc-0.9.26/pass1.kaem`. Each compiler builds
the next. The script installs the last build, `tcc-boot2`, as `tcc`.

Read down the two middle columns. Which pair of **different**
compilers first produces a matching pair?

| File in `/usr/bin` | Forth route | Published by live-bootstrap | Reference for the Forth route |
|---|---|---|---|
| `tcc-mes` | `92d11438` | `2b15c85f` | Local pin |
| `tcc-boot0` | `c1696e57` | `ea464b2f` | Local pin |
| `tcc-boot1` | `d9116def` | `d9116def` | Published digest |
| `tcc` | `b9dce87d` | `b9dce87d` | Published digest |

The two copies of `tcc-boot0` differ. **They produce matching copies
of `tcc-boot1`.** The installed `tcc` also matches.

The table shows the first eight digits of the SHA-256 digests from
`tinycc/README.md`. The checks use the full digests. A **pin** is
an expected digest recorded in advance. Its source matters.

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
`tinycc/build-first-tcc.sh`. Expect a 975,624-byte first compiler with
the first digest prefix above. For the host replay, run `tests/tinycc/junction-check.sh`.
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

The check reads published digests without rerunning MesCC. Both
routes share sources, build commands and a target, so they could
share a defect.

At the start we gave the seed `21 21 +`. By teaching it one word
at a time, we built a compiler that could translate `return 42;`
and then TinyCC itself. Two builds later, at `tcc-boot1`, we have
a result we can check against bytes published by another project.
