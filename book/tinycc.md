# Where the two builds agree

Suppose two people hand you a C compiler called `tcc`. One built it with
the Forth compiler you have just read. The other used MesCC, the C
compiler in the GNU Mes project. You compare the files. They differ.

Has the bootstrap failed? First ask **which build of TinyCC** you have
in your hands. Our [two small executables](cc-program.md#one-byte-the-shell-cannot-see)
gave the same exit status and differed by one byte. This time we can
go further. We can ask each compiler to build another compiler, then
compare the files they produce.

## Change the input, keep the compiler

The small job in [Run the compiler](load.md) gave the compiler one C
file. The job for TinyCC does the same. That file, `tinycc/direct-input.c`,
includes Janneke's bootstrap fork of TinyCC 0.9.26
(`tcc-0.9.26-1147-gee75a10c`) and the parts of GNU Mes 0.28's C library
needed to build it. The file `tinycc/mes-libc-native.c` supplies the
system call wrappers. The preprocessor follows those includes. Building
one unit lets the compiler use its own calling convention everywhere,
with eight bytes per argument and four bytes per pointer.

<details>
<summary>The first TinyCC job and driver</summary>

Compare arguments 3 and 4 with the small job. The two extra paths at
5 and 6 tell the preprocessor where to find Mes headers.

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

`tcc-main` uses the same parsing and emission words as `tool-main`.
The first TinyCC driver requests mode 384 (octal 0600) when creating
the file. The host build script runs the newly built `chmod` to make the
result executable. The earlier driver had to create executable tools
before `chmod` existed.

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

The host script `tinycc/build-first-tcc.sh` builds the tools, prepares
the sources and runs this job. Its output is `build-out/tinycc/tcc-first`.
The boot builds the corresponding file at `/usr/bin/tcc-mes`. The
name comes from the place it occupies in live-bootstrap's script.

## Compare the right files

A **pin** is an expected digest recorded before a test runs. A matching
digest gives strong evidence that two files have the same bytes. What
you learn depends on where the expected digest came from.

Here are the recorded SHA-256 prefixes from `tinycc/README.md`. The
checks use full digests. Follow each column down. In both builds,
live-bootstrap's `steps/tcc-0.9.26/pass1.kaem` gives us the sequence.
`tcc-mes` builds `tcc-boot0`. That compiler builds `tcc-boot1`,
which builds `tcc-boot2`. The script installs the last one as `tcc`.

Find the first row that agrees. Which **two different executables**
built the matching files?

| File in `/usr/bin` | Forth route | Published by live-bootstrap | Reference for the Forth route |
|---|---|---|---|
| `tcc-mes` | `92d11438` | `2b15c85f` | Local pin |
| `tcc-boot0` | `c1696e57` | `ea464b2f` | Local pin |
| `tcc-boot1` | `d9116def` | `d9116def` | Published digest |
| `tcc` | `b9dce87d` | `b9dce87d` | Published digest |

The two copies of `tcc-boot0` differ, yet they produce matching
copies of `tcc-boot1`. That's the meeting point on our
[map](start.md#the-whole-bootstrap-on-one-page).

The first two rows check that this route still makes the same files
as before. Their pins live in `tests/pins/tinycc.sha256`. The last two
and six installed library files must match the published checksums in
`tcc-0.9.26.x86.checksums`. The first compiler can choose different
instructions for the same C. Once the two builds are using TinyCC's
code generator, their outputs can converge. The test measures where
that happens. Even the working directory matters when debug information
records a path.

Suppose a change preserves the last row but changes `tcc-boot0`.
Should the check pass?

<details>
<summary>Check both comparisons</summary>

The published result still agrees, but this route has lost an
intermediate result it promised to reproduce. The default comparison
fails. Inspect the changed inputs and generated bytes before changing
a pin. Conversely, matching both local pins says nothing yet about the
files that live-bootstrap publishes.

</details>

## What starts the machine?

In the host exercises Linux ran the seed. In the boot the host assembles
one executable for the disk, the 512-byte first stage of **builder-hex0**.
That boot sector assembles the second stage from hex0 text. The
kernel's own assembler then builds the Forth seed and a small command
runner named `kaem-optional-seed`. The runner starts the seed on the
library and a job to build `kaem`, which runs the remaining commands.

The new `kaem` starts the seed repeatedly to build eleven tools.
One checks the three source archives on the disk. Others unpack and
prepare them. The seed builds the first TinyCC. From there the boot
uses live-bootstrap's build commands with that compiler in place.
The host reads back 33 files. Those include the ten in the comparison
above, the seed itself, and tools and intermediate results with their
own checks. Only eight of the 33 use the published TinyCC checksums.

## Reproduce a comparison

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

These checks read live-bootstrap's published digests. They do not run
MesCC again. The two routes share sources, build commands and a target.
Both could reproduce the same defect. What you can now ask of any
bootstrap is precise. Which program ran first? Which bytes crossed
each boundary? Who supplied the expected result?
