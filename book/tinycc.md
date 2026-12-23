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
That word writes the entry routine first. The compiler records the
address of `main` when it finds the definition and fills in the call
distance after parsing the whole file.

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

We now have a TinyCC that can compile its own source. So far we've
relied on Linux to run Forth. How do we build that first TinyCC on
a machine that has no operating system yet?

## What starts the machine?

Return to the top of [our map](start.md#the-whole-bootstrap-on-one-page). How early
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

### What can one sector do?

Give the sector the same definition we used in the exercises.
Before it reads a single line of the library, it can compile
`twice` and leave 42 on the stack.

```forth
: twice dup + ;
21 twice
```

Where did it put the code for `+`? Here are **all 28 bytes**
added to the dictionary. Addresses and bytes are hexadecimal.

```text
30000  d7 7d 00 00            link back to the header for :
30004  00 05 74 77 69 63 65   tag, length and the name twice
3000b  6a 00 e8 3b 7d fd ff   push zero and call dup
30012  6a 00 e8 6a 7d fd ff   push zero and call +
30019  c2 04 00               return and skip the padding
```

<details>
<summary>Find the destination of the second call</summary>

Take the four bytes after `E8`. In little-endian order they give
`FFFD7D6A`, a signed displacement of `−0x28296`. The processor counts
from the next instruction. Subtract `0x28296` from `0x30019` and
you land at **`0x7D83`**, inside the boot sector. The dictionary
grew by a call. The code for addition is still where the BIOS put it.

</details>

<details>
<summary>Find 7D83 in the complete boot sector</summary>

Each row pairs a load address and the actual linked bytes with the
line of `boot/sector.s` that supplied them. At `7D83`, find the
addition of the low halves. The next instruction adds the high
halves and the carry. At `7DFE`, look for the BIOS signature.

```text file=boot/sector.s
                               # Link at 0x7c00, where the BIOS puts this sector. DL identifies the disk.
                               # The source is trusted. It must balance both stacks and keep growing
                               # definitions clear of unread input. No memory bounds are checked.
                               .intel_syntax noprefix
                               .code16
                               .equ sys, 0x8059000
                               .global start
                               start:
7C00  FA                           cli
7C01  31 C0                        xor ax,ax
7C03  8E D8                        mov ds,ax
7C05  8E D0                        mov ss,ax
7C07  BC 00 7C                     mov sp,0x7c00
7C0A  FB                           sti
                                   # BIOS extended reads take a disk address packet at DS:SI.
                                   # Save CX, SI and DL around each read. The BIOS must preserve DS.
                                   # Read 64 sectors each from LBA 1, 65, 129 and 193. They form one
                                   # contiguous input stream at 0x40000 through 0x5ffff in RAM.
7C0B  BE 38 7D                     mov si,offset dap
7C0E  B9 04 00                     mov cx,4
                               read:
7C11  B4 42                        mov ah,0x42
7C13  60                           pusha
7C14  CD 13                        int 0x13
7C16  61                           popa                     # Preserve the carry flag from the BIOS.
7C17  72 20                        jc fail
                                   # One addition updates two adjacent bytes in the packet. Add 8 to
                                   # the segment's high byte (32 KiB) and 64 to the low byte of the LBA.
                                   # The LBA byte wraps only after the final read.
7C19  81 44 07 08 40               add word ptr [si+7],0x4008
7C1E  E2 F1                        loop read

                                   # Enable A20 via the PC's fast gate. CR0 bit 0 starts clear in real
                                   # mode, so INC sets just that bit. The far jump loads the code selector.
7C20  FA                           cli
7C21  FC                           cld
7C22  E4 92                        in al,0x92
7C24  0C 02                        or al,2
7C26  E6 92                        out 0x92,al
7C28  0F 01 16 3B 7C               lgdt [gdt]
7C2D  0F 20 C0                     mov eax,cr0
7C30  40                           inc ax
7C31  0F 22 C0                     mov cr0,eax
7C34  EA 51 7C 08 00               ljmp 8,boot32

                               # The unused first GDT entry shares eight bytes with the error path and
                               # the GDT pointer. Selectors 8 and 16 map code and data from address zero.
                               gdt0:
                               fail:
7C39  FA                           cli
7C3A  F4                           hlt
                               gdt:
7C3B  17 00                        .word 23
7C3D  39 7C 00 00                  .long gdt-2
7C41  FF FF 00 00 00 9A CF 00      .quad 0xcf9a000000ffff
7C49  FF FF 00 00 00 92 CF 00      .quad 0xcf92000000ffff

                               .code32
                               boot32:
7C51  B1 10                        mov cl,16                # LOOP left CX zero. Selectors use its low 16 bits.
7C53  8E D9                        mov ds,ecx
7C55  8E D1                        mov ss,ecx
7C57  8E C1                        mov es,ecx
                                   # Flat 32-bit physical addresses, paging off. The return stack grows
                                   # down from 0x30000 and new code grows up from there toward the input.
                                   # The data stack grows down from sys. Provide RAM through sys+47.
7C59  BC 00 00 03 00               mov esp,0x30000
7C5E  BE 00 90 05 08               mov esi,sys
7C63  89 F7                        mov edi,esi
7C65  31 C0                        xor eax,eax
7C67  6A 0C                        push 12
7C69  59                           pop ecx
                                   # Clear six eight-byte cells. Each small store leaves the rest zero.
                                   # +0 mode (0 interpret, 1 compile)    +8 newest header
                                   # +16 next free byte (HERE)         +24 saved by find in reader.fth
                                   # +32 next input byte               +40 BIOS drive
7C6A  F3 AB                        rep stosd
7C6C  88 56 28                     mov [esi+40],dl
7C6F  66 C7 46 08 D7 7D            mov word ptr [esi+8],offset hcolon
7C75  89 66 10                     mov [esi+16],esp
7C78  C6 46 22 04                  mov byte ptr [esi+34],4     # Byte 2 of the input address makes 0x40000.
7C7C  EB 08                        jmp next

                               # Forth calling convention. EDX:EAX holds the top 64-bit cell, high:low.
                               # ESI points at the cell beneath it, low half first. EBX, ECX, EDI and
                               # EBP are scratch. Keep DF clear. PUSH 0 pads a 32-bit return address to
                               # one cell on the ESP stack. Every Forth word returns with RET 4.
                               run:
                                   # Restore the top saved by next before executing the matched word.
7C7E  AD                           lodsd
7C7F  92                           xchg edx,eax
7C80  AD                           lodsd
7C81  92                           xchg edx,eax
7C82  6A 00                        push 0
7C84  FF D3                        call ebx
                               next:
                                   # Save the top so the scanner can reuse its registers. At startup
                                   # this saves a dummy cell beneath the empty logical stack.
7C86  6A 00                        push 0
7C88  E8 C0 00 00 00               call dpush
                               pushed:
                                   # Save the data stack pointer while ESI points into the input.
7C8D  56                           push esi
7C8E  E8 77 00 00 00               call token
7C93  8B 5D 08                     mov ebx,[ebp+8]

                               # Walk from newest to oldest. Each header is a tag byte, a length byte,
                               # the exact name bytes and then executable code. A name wins even when
                               # all its characters are digits. POPAD preserves the comparison flags.
                               search:
7C96  85 DB                        test ebx,ebx
7C98  74 29                        jz number
7C9A  0F B6 03                     movzx eax,byte ptr [ebx]
7C9D  38 4B 01                     cmp [ebx+1],cl
7CA0  75 09                        jne miss
7CA2  8D 7B 02                     lea edi,[ebx+2]
7CA5  60                           pushad
7CA6  F3 A6                        repe cmpsb
7CA8  61                           popad
7CA9  74 0B                        je found
                               miss:
                                   # Bits 1..7 give the distance back in bytes. A zero distance means
                                   # the previous header's absolute address is stored before the tag.
7CAB  D1 E8                        shr eax,1
7CAD  75 03                        jnz shortlink
7CAF  8B 5B FC                     mov ebx,[ebx-4]
                               shortlink:
7CB2  29 C3                        sub ebx,eax
7CB4  EB E0                        jmp search
                               found:
                                   # Bit 0 marks immediate words. In mode 0 run any word. In mode 1
                                   # run immediate words and compile calls to the others.
7CB6  5E                           pop esi
7CB7  8D 1C 0F                     lea ebx,[edi+ecx]
7CBA  24 01                        and al,1
7CBC  3A 45 00                     cmp al,[ebp]
7CBF  73 BD                        jae run
7CC1  EB 24                        jmp compile

                               # No match. Accumulate unsigned decimal digits modulo 2^64. For a value
                               # hi*2^32 + lo, only the low 32 bits of hi*10 can affect the result.
                               number:
7CC3  F7 E3                        mul ebx                  # EBX=0 on failed lookup, so EDX:EAX=0.
                               digit:
7CC5  93                           xchg eax,ebx             # Park lo. EAX now holds zero or the previous digit.
7CC6  AC                           lodsb
7CC7  2C 30                        sub al,48
7CC9  3C 09                        cmp al,9
7CCB  77 3C                        ja error
7CCD  93                           xchg eax,ebx
7CCE  6B FA 0A                     imul edi,edx,10          # Keep hi*10 while MUL overwrites EDX:EAX.
7CD1  6A 0A                        push 10
7CD3  5A                           pop edx
7CD4  F7 E2                        mul edx                  # Full 64-bit product of previous low part and 10.
7CD6  01 D8                        add eax,ebx              # Fold in this digit.
7CD8  11 FA                        adc edx,edi              # Add high part and carry, wrapping modulo 2^64.
7CDA  E2 E9                        loop digit
7CDC  5E                           pop esi
                                   # ECX is now zero. In interpret mode the number is already on top.
                                   # Otherwise save lo and compile a call to dup before loading the number.
7CDD  39 4D 00                     cmp [ebp],ecx
7CE0  74 A4                        je next
7CE2  50                           push eax
7CE3  66 BB 4D 7D                  mov bx,offset dpush      # Upper half of EBX is still zero.

                               # Emit 6A 00 E8 followed by a four-byte displacement. Back up one byte
                               # to overwrite the spare zero. CALL measures from the end of that field,
                               # so the displacement is target - (EDI + 4).
                               compile:
7CE7  8B 7D 10                     mov edi,[ebp+16]
7CEA  B8 6A 00 E8 00               mov eax,0xe8006a
7CEF  AB                           stosd
7CF0  4F                           dec edi
7CF1  8D 43 FC                     lea eax,[ebx-4]
7CF4  29 F8                        sub eax,edi
7CF6  AB                           stosd
7CF7  49                           dec ecx                  # Only a number arrived with ECX zero.
7CF8  79 0A                        jns advance
                               literal:
7CFA  B0 B8                        mov al,0xb8              # Emit MOV EAX,lo32 and MOV EDX,hi32.
7CFC  AA                           stosb
7CFD  58                           pop eax
7CFE  AB                           stosd
7CFF  B0 BA                        mov al,0xba
7D01  AA                           stosb
7D02  92                           xchg eax,edx
7D03  AB                           stosd
                               advance:
7D04  89 7D 10                     mov [ebp+16],edi
7D07  EB 84                        jmp pushed               # Compiling left the saved stack untouched.
                               error:
7D09  F4                           hlt

                               # Scan in place. Return the token start in ESI, length in ECX and sys
                               # in EBP. Consume one delimiter (byte <= 32) and save the next address.
                               # Use names of 1..255 bytes. End the source with whitespace and zero
                               # padding. A leading backslash skips through a required line feed.
                               token:
7D0A  BD 00 90 05 08               mov ebp,sys
7D0F  8B 75 20                     mov esi,[ebp+32]
                               skip:
7D12  AC                           lodsb
7D13  84 C0                        test al,al
7D15  74 F2                        jz error
7D17  3C 20                        cmp al,32
7D19  76 F7                        jbe skip
7D1B  3C 5C                        cmp al,92
7D1D  74 12                        je comment
7D1F  56                           push esi                 # Just past the first character.
7D20  31 C9                        xor ecx,ecx
                               collect:
7D22  FE C1                        inc cl                   # A name length must fit in one byte.
7D24  74 E3                        jz error                 # Stop on the 256th byte, before writing a header.
7D26  AC                           lodsb
7D27  3C 20                        cmp al,32
7D29  77 F7                        ja collect
7D2B  89 75 20                     mov [ebp+32],esi
7D2E  5E                           pop esi
7D2F  4E                           dec esi                  # Point at the first character.
7D30  C3                           ret
                               comment:
7D31  AC                           lodsb
7D32  3C 0A                        cmp al,10
7D34  75 FB                        jne comment
7D36  EB DA                        jmp skip

                               # Built-ins fit within 127 bytes of the preceding header. The assembler
                               # computes each distance from the tags and the length from the name.
                               .macro word prev,name,imm=0
                                   .byte (.-\prev)*2+\imm
                                   .byte 2f-1f
                               1:  .ascii "\name"
                               2:
                               .endm

                               # Packet size and reserved byte, sector count, offset, segment, then LBA.
                               # The upper four bytes of the LBA double as dup's null previous pointer.
                               .balign 4
                               dap:
7D38  10 00 40 00 00 00 00 40      .word 16,64,0,0x4000
7D40  01 00 00 00 00 00 00 00      .quad 1
                               hdup:
7D48  00 03 64 75 70               word hdup,dup
                               dpush:
7D4D  83 EE 08                     sub esi,8
7D50  89 06                        mov [esi],eax
7D52  89 56 04                     mov [esi+4],edx
7D55  EB 65                        jmp done
                               hswap:
7D57  1E 04 73 77 61 70            word hdup,swap
7D5D  87 06                        xchg eax,[esi]
7D5F  87 56 04                     xchg edx,[esi+4]
7D62  EB 58                        jmp done

                               # Addresses use the low 32 bits of a cell. Fetch reads the high half
                               # first because the low half replaces the address in EAX. Both stores
                               # consume the entire value below the address, even for a one-byte write.
                               hfetch:
7D64  1A 01 40                     word hswap,@
7D67  8B 50 04                     mov edx,[eax+4]
7D6A  8B 00                        mov eax,[eax]
7D6C  EB 4E                        jmp done
                               hstore:
7D6E  14 01 21                     word hfetch,!
7D71  97                           xchg eax,edi
7D72  A5                           movsd
7D73  A5                           movsd
7D74  EB 2C                        jmp drop
                               hcstore:
7D76  10 02 63 21                  word hstore,c!
7D7A  97                           xchg eax,edi
7D7B  AD                           lodsd
7D7C  AA                           stosb
7D7D  AD                           lodsd
7D7E  EB 22                        jmp drop

                               # Combine the top two cells in memory, then drop to reload the result.
                               # ADC carries overflow from the low half into the high half.
                               hadd:
7D80  14 01 2B                     word hcstore,+
7D83  01 06                        add [esi],eax
7D85  11 56 04                     adc [esi+4],edx
7D88  EB 18                        jmp drop
                               hnand:
7D8A  14 04 6E 61 6E 64            word hadd,nand
7D90  21 06                        and [esi],eax
7D92  21 56 04                     and [esi+4],edx
7D95  F7 16                        not dword ptr [esi]
7D97  F7 56 04                     not dword ptr [esi+4]
7D9A  EB 06                        jmp drop
                               hdrop:
7D9C  24 04 64 72 6F 70            word hnand,drop
                               drop:
7DA2  AD                           lodsd
7DA3  92                           xchg eax,edx
7DA4  AD                           lodsd
7DA5  92                           xchg eax,edx
7DA6  EB 14                        jmp done
                               hstate:
7DA8  18 05 73 74 61 74 65         word hdrop,state
7DAF  6A 00                        push 0
7DB1  E8 97 FF FF FF               call dpush
7DB6  B8 00 90 05 08               mov eax,sys
7DBB  99                           cdq                      # sys is positive, so its high half is zero.
                               done:
7DBC  C2 04 00                     ret 4

                               # The immediate semicolon (ASCII 59) appends C2 04 00, the encoding
                               # of RET 4. The fourth byte written by STOSD is free for the next use.
                               # The source must use semicolon only while compiling.
                               hsemi:
7DBF  2F 01 3B                     .byte (.-hstate)*2+1,1,59
7DC2  60                           pushad
7DC3  BD 00 90 05 08               mov ebp,sys
7DC8  8B 7D 10                     mov edi,[ebp+16]
7DCB  B8 C2 04 00 00               mov eax,0x4c2
7DD0  AB                           stosd
7DD1  4F                           dec edi
7DD2  FE 4D 00                     dec byte ptr [ebp]
7DD5  EB 1E                        jmp update

                               # Colon reads the new name, writes a full 32-bit link and points LATEST
                               # at the following tag. Publishing the header before compiling the body
                               # lets the definition call itself. PUSHAD protects the caller's data stack.
                               hcolon:
7DD7  30 01 3A                     word hsemi,:
7DDA  60                           pushad
7DDB  E8 2A FF FF FF               call token
7DE0  8B 7D 10                     mov edi,[ebp+16]
7DE3  8B 45 08                     mov eax,[ebp+8]
7DE6  AB                           stosd
7DE7  89 7D 08                     mov [ebp+8],edi
7DEA  31 C0                        xor eax,eax
7DEC  88 CC                        mov ah,cl
7DEE  66 AB                        stosw
7DF0  F3 A4                        rep movsb
7DF2  FE 45 00                     inc byte ptr [ebp]
                               update:
7DF5  89 7D 10                     mov [ebp+16],edi
7DF8  61                           popad
7DF9  EB C1                        jmp done
                               end:
7DFB  00 00 00                 .org 510
7DFE  55 AA                    .word 0xaa55                 # BIOS signature bytes 55 AA.
```

From the book checkout, run `tools/tangle.sh extract /tmp/first-forth`
with a fresh destination. The listing gives you both `boot/sector.s`
and `boot/sector.bin` there. The static check validates every address,
the signature and the digest. The full check rebuilds the listing
with GNU binutils and compares every row.

</details>

### Extending the sector

Two files extend the sector's dictionary. `boot/primitives.fth`
uses `c,` to write machine code for words such as `*` and `syscall6`.
`boot/reader.fth` supplies `key`, `token` and `find`.

How much machine code do we need to check? Beyond the 512 bytes
in the sector, these two files and `boot/resume.fth` spell out
297 instruction bytes as numbers. The library and compiler add
more. Each of those 297 bytes belongs to an instruction with a
comment. To check them against the comments, run
`python3 boot/test.py` in the pinned `forth-bootstrap/` checkout
with GNU binutils and QEMU. The test also stops inside the
sector's `+` and checks that its return
address leads back to `cell[]` before and after the kernel starts.

<details>
<summary>How text on disk adds machine instructions to the dictionary</summary>

Look at `: code: : 0 state ! ;`. The first `:` defines `code:`.
The second compiles a call to the sector's `:`. Later, `code: c@`
runs that call to create a header for `c@`, then switches back to
interpretation. Now `15 c, 182 c, 0 c,` writes `0F B6 00`, the
instruction that reads a byte. Follow `code:` to the end of the
second file. What changes about the way it reads a name?

```forth file=boot/primitives.fth
\ The sector's colon creates a header and turns compilation on.
\ Switch back to interpretation and write machine code at HERE.
: code: : 0 state ! ;
: c, state 16 + @ c! state 16 + dup @ 1 + swap ! ;

\ EDX:EAX holds the top cell. ESI points to the next one.
\ Every call has a zero above its return address. RET 4 skips it.

\ ( addr -- byte )
code: c@
15 c, 182 c, 0 c,          \ movzx eax, byte ptr [eax]
153 c,                     \ cdq
194 c, 4 c, 0 c,           \ ret 4

\ ( x -- ) Move x beneath this word's return address and padding.
code: >r
91 c,                      \ pop ebx
89 c,                      \ pop ecx
82 c,                      \ push edx
80 c,                      \ push eax
81 c,                      \ push ecx
83 c,                      \ push ebx
173 c,                     \ lodsd
146 c,                     \ xchg eax, edx
173 c,                     \ lodsd
146 c,                     \ xchg eax, edx
194 c, 4 c, 0 c,           \ ret 4

\ ( -- x ) Save the old top and recover x from the return stack.
code: r>
131 c, 238 c, 8 c,         \ sub esi, 8
137 c, 6 c,                \ mov [esi], eax
137 c, 86 c, 4 c,          \ mov [esi+4], edx
91 c,                      \ pop ebx
89 c,                      \ pop ecx
88 c,                      \ pop eax
90 c,                      \ pop edx
81 c,                      \ push ecx
83 c,                      \ push ebx
194 c, 4 c, 0 c,           \ ret 4

\ ( a b -- product ) Add the cross terms to the high half of a_low*b_low.
code: *
145 c,                     \ xchg eax, ecx
173 c,                     \ lodsd
147 c,                     \ xchg eax, ebx
173 c,                     \ lodsd
15 c, 175 c, 193 c,        \ imul eax, ecx
15 c, 175 c, 211 c,        \ imul edx, ebx
1 c, 208 c,                \ add eax, edx
145 c,                     \ xchg eax, ecx
247 c, 227 c,              \ mul ebx
1 c, 202 c,                \ add edx, ecx
194 c, 4 c, 0 c,           \ ret 4

\ ( a b -- quotient ) Unsigned division. Shift each dividend bit
\ into EDI:EBX. A successful subtraction sets the new quotient bit.
code: /
49 c, 219 c,               \ xor ebx, ebx
49 c, 255 c,               \ xor edi, edi
106 c, 64 c,               \ push 64
89 c,                      \ pop ecx
209 c, 38 c,               \ 1: shl dword ptr [esi], 1
209 c, 86 c, 4 c,          \ rcl dword ptr [esi+4], 1
17 c, 219 c,               \ adc ebx, ebx
17 c, 255 c,               \ adc edi, edi
41 c, 195 c,               \ sub ebx, eax
25 c, 215 c,               \ sbb edi, edx
115 c, 6 c,                \ jae 2f
1 c, 195 c,                \ add ebx, eax
17 c, 215 c,               \ adc edi, edx
235 c, 2 c,                \ jmp 3f
255 c, 6 c,                \ 2: inc dword ptr [esi]
226 c, 231 c,              \ 3: loop 1b
173 c,                     \ lodsd
146 c,                     \ xchg eax, edx
173 c,                     \ lodsd
146 c,                     \ xchg eax, edx
194 c, 4 c, 0 c,           \ ret 4

\ ( x -- flag ) True is all 64 bits set.
code: 0=
9 c, 208 c,                \ or eax, edx
131 c, 248 c, 1 c,         \ cmp eax, 1
25 c, 192 c,               \ sbb eax, eax
153 c,                     \ cdq
194 c, 4 c, 0 c,           \ ret 4

\ ( a b c d e f number -- result ) Save EBP before loading argument f.
code: syscall6
85 c,                      \ push ebp
139 c, 46 c,               \ mov ebp, [esi]
139 c, 126 c, 8 c,         \ mov edi, [esi+8]
139 c, 86 c, 24 c,         \ mov edx, [esi+24]
139 c, 78 c, 32 c,         \ mov ecx, [esi+32]
139 c, 94 c, 40 c,         \ mov ebx, [esi+40]
86 c,                      \ push esi
139 c, 118 c, 16 c,        \ mov esi, [esi+16]
205 c, 128 c,              \ int 0x80
94 c,                      \ pop esi
93 c,                      \ pop ebp
131 c, 198 c, 48 c,        \ add esi, 48
153 c,                     \ cdq
194 c, 4 c, 0 c,           \ ret 4

\ ( flag -- ) A true flag skips the return into the enclosing word.
code: ?exit
9 c, 208 c,                \ or eax, edx
116 c, 3 c,                \ jz 1f
131 c, 196 c, 8 c,         \ add esp, 8
173 c,                     \ 1: lodsd
146 c,                     \ xchg eax, edx
173 c,                     \ lodsd
146 c,                     \ xchg eax, edx
194 c, 4 c, 0 c,           \ ret 4

\ Keep the BIOS drive before the library uses ARGV. Zero means
\ there is no file to open yet. INPUT still points into the disk text.
state 40 + @ 38680 !
0 state 40 + !
```

Initially the sector's `:` takes names from the text in memory.
In the next file, `header` calls `token`, which gets each byte
through `key`. Once the kernel runs, we can switch to a file
without rewriting `header`.

```forth file=boot/reader.fth
\ INPUT holds a pointer into the source in RAM. At the terminating
\ zero leave the pointer in place. A new INPUT takes effect at once.
: input state 32 + ;
: key input @ c@ dup 0= ?exit input dup @ 1 + swap ! ;

\ Use the compiler itself to lay down a call inside a native word.
\ The immediate bit is bit zero of the newest header's tag.
: latest state 8 + ;
: [ 0 state ! ;
1 latest @ c!
: ] 1 state ! ;

\ There are no system calls yet. An oversized token stops the boot.
\ The wrapper leaves room for a jump. Once the kernel can write to
\ the console, resume redirects too-long to the library's unknown.
code: halt
244 c,                        \ hlt
: too-long halt ;

\ ( -- addr u ) Save the old top and keep the length in ECX.
\ Call key with the buffer address on top. This leaves the address
\ beneath the byte, even when the library redirects key to file-key.
code: token
131 c, 238 c, 8 c,            \ sub esi, 8
137 c, 6 c,                   \ mov [esi], eax
137 c, 86 c, 4 c,             \ mov [esi+4], edx
49 c, 201 c,                  \ xor ecx, ecx
189 c, 0 c, 144 c, 5 c, 8 c,  \ 1: mov ebp, 0x8059000
141 c, 69 c, 48 c,            \ lea eax, [ebp+48]
153 c,                        \ cdq
81 c,                         \ push ecx
85 c,                         \ push ebp
] key [
93 c,                         \ pop ebp
89 c,                         \ pop ecx
139 c, 62 c,                  \ mov edi, [esi]
133 c, 201 c,                 \ test ecx, ecx
120 c, 18 c,                  \ js 3f
133 c, 192 c,                 \ test eax, eax
116 c, 6 c,                   \ jz 2f
60 c, 32 c,                   \ cmp al, 32
119 c, 28 c,                  \ ja 7f
227 c, 17 c,                  \ jecxz 5f
\ LOOP subtracts one. Only a lone backslash starts a comment.
226 c, 19 c,                  \ 2: loop 6f
128 c, 63 c, 92 c,            \ cmp byte ptr [edi], 92
117 c, 14 c,                  \ jne 6f
73 c,                         \ dec ecx
\ The count is now -1. Include the delimiter in the test for LF.
133 c, 192 c,                 \ 3: test eax, eax
116 c, 4 c,                   \ jz 4f
60 c, 10 c,                   \ cmp al, 10
117 c, 1 c,                   \ jne 5f
65 c,                         \ 4: inc ecx
173 c,                        \ 5: lodsd
173 c,                        \ lodsd
235 c, 199 c,                 \ jmp 1b
\ Undo LOOP's decrement, even for an empty token at end of input.
65 c,                         \ 6: inc ecx
145 c,                        \ xchg eax, ecx
194 c, 4 c, 0 c,              \ ret 4
136 c, 4 c, 15 c,             \ 7: mov [edi+ecx], al
65 c,                         \ inc ecx
132 c, 237 c,                 \ test ch, ch
116 c, 239 c,                 \ jz 5b
\ The address is already on the stack. Put 256 on top for unknown.
145 c,                        \ xchg eax, ecx
] too-long [

\ ( addr u -- xt | 0 ) The zero high half of LATEST acts as a tag
\ with a full link. For a short link, bits 1..7 hold the distance
\ back to the previous tag. A match leaves EDI just past the name.
code: find
189 c, 0 c, 144 c, 5 c, 8 c,  \ mov ebp, 0x8059000
139 c, 22 c,                  \ mov edx, [esi]
131 c, 198 c, 8 c,            \ add esi, 8
86 c,                         \ push esi
147 c,                        \ xchg eax, ebx
141 c, 69 c, 12 c,            \ lea eax, [ebp+12]
15 c, 182 c, 8 c,             \ 1: movzx ecx, byte ptr [eax]
209 c, 233 c,                 \ shr ecx, 1
117 c, 3 c,                   \ jnz 2f
139 c, 64 c, 252 c,           \ mov eax, [eax-4]
41 c, 200 c,                  \ 2: sub eax, ecx
116 c, 21 c,                  \ jz 3f
15 c, 182 c, 72 c, 1 c,       \ movzx ecx, byte ptr [eax+1]
57 c, 217 c,                  \ cmp ecx, ebx
117 c, 234 c,                 \ jne 1b
141 c, 120 c, 2 c,            \ lea edi, [eax+2]
137 c, 214 c,                 \ mov esi, edx
243 c, 166 c,                 \ repe cmpsb
117 c, 225 c,                 \ jne 1b
137 c, 69 c, 24 c,            \ mov [ebp+24], eax
151 c,                        \ xchg eax, edi
94 c,                         \ 3: pop esi
49 c, 210 c,                  \ xor edx, edx
194 c, 4 c, 0 c,              \ ret 4

\ The full link takes four bytes. LATEST points at the zero tag
\ just after it. The name length and bytes follow without padding.
: here state 16 + @ ;
: link, dup c, 256 / dup c, 256 / dup c, 256 / c, ;
: name, dup 0= ?exit
  swap dup c@ c, 1 + swap 0 dup nand + name, ;
: header token latest @ link, here latest ! 0 c, dup c,
  name, drop drop 1 state ! ;

\ Both defining words now read names through the replaceable key.
: : header ;
: code: : 0 state ! ;
```

</details>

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

The second time through, `resolve` leaves the input alone. Forth
reaches `boot/gate.fth` and writes a short routine at `0xA100`.
The last two words, `gate execute`, call that address. The routine
switches back to real mode so the kernel can use the BIOS, sets up
a stack, restores the boot drive number in `dl` and jumps to the
kernel at **`0x7E00`**.

How can the kernel call back into the Forth that built it?
Before assembly, `boot/resume.fth` saved the address of `enter` at
`0x9700`. The kernel gives file number 4 the name `/seed-forth`.
When asked to run that file, the kernel uses the saved address like
a function pointer in C. It jumps to `enter` without loading the
854-byte ELF from the Linux exercises.

The kernel reads files and commands from sector 257 onward.
Here are the two commands for the full build.

```text
/seed-forth /boot/start.fth
/x86/bin/kaem --verbose
```

On the first line, `enter` passes the argument list to Forth
and calls `resume`. That word opens the file named by argument 1,
`/boot/start.fth`. Now `start-files` sees the argument list and
switches `key` to file input.

The job in that file loads the compiler and builds `/x86/bin/kaem`,
the command runner on the second line. Before the compiler reads C,
it clears a table used to look up macros. Here is the loop from
`cc/040-cc-prep.fth`. Each bucket holds the start of a list, or zero
if the bucket is empty.

```forth excerpt=cc/040-cc-prep.fth lines=248-252
: cc-macro-hash-reset
  [lit] 0 begin, dup cc-name-buckets < while,
    [lit] 0 over cc-macro-bucket cell[] !  1+
  repeat, drop ;
cc-macro-hash-reset
```

The last line runs the loop as the compiler loads. The loop keeps
the bucket number on the stack. `[lit] 0 over`
puts a zero and a copy of the number above it. Then **the same
`cell[]` that helped write `D8`** computes the address for `!`.
If the first bucket starts at `0x86D8521`, which address will
the loop clear next?

<details>
<summary>Follow the call all the way back to the sector</summary>

Bucket 1 starts eight bytes later at **`0x86D8529`**. With the
[full build inputs](#reproduce-the-boot), run
`python3 boot/trace.py` from `forth-bootstrap/`. Here are three
calculations from this edition.

```text
kernel   0xc0      + 8 * 0 = 0xc0
kaem     0x86d8521 + 8 * 0 = 0x86d8521
         0x86d8521 + 8 * 1 = 0x86d8529
```

The first instruction that needs `modrm,` uses register 0.
Our example with register 3 comes later. On both sides of the
kernel, the debugger stops at `cell[]` at `0x305B3`, follows
its last call to `+` at **`0x7D83`** and checks the result on
return. That's the address we decoded from `twice`.

</details>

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

\ Leave the words on this path unpatched. Only the sector's own +
\ does arithmetic here. Even 1- might still jump into cleared code.
: unpatch
  used @ 0= ?exit
  used @ -16 + used !
  slot 8 + @  slot @ !
  unpatch ;

\ A job can also redirect the library's deferred literal compiler.
' push-imm64, constant default-literal
' compile-literal defer-code-size + constant literal-hook
\ Both ends of this redirect live in the resident dictionary.
\ Like key, the token error handler switches when files become usable.
' too-long constant overflow-xt
' unknown constant unknown-xt
variable runs
: resume
  unpatch
  default-literal literal-hook !
  $9710 @ latest !
  $805A000 here-addr !
  0 include-depth !
  1 arg 0 0 open dup 0< if, 1 die then, input !
  overflow-xt unknown-xt apply-patch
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

### Count the calls in the full build

The short boot ends with `runs` at 2. On a fresh boot with the
full disk, the first call builds `kaem`. The second shell command
runs `kaem`, which reads `/kaem.run`. Each `/seed-forth` line
in that script adds one to `runs`.

Count one call for `kaem`, eleven for the installed tools and one
for TinyCC. That makes 13. Which two tools do we have to build twice?

| `runs` | What Forth builds |
|---|---|
| 1 | `kaem` |
| 2–8 | `catm`, `sha256sum`, `mkdir`, `cp`, `chmod`, `rm`, `match` |
| 9–10 | Early copies of `ungz` and `untar` in `/boot` |
| 11 | `simple-patch` |
| 12–13 | Patched copies of `ungz` and `untar` in `/x86/bin` |
| 14 | `checksum-transcriber` |
| 15 | `/usr/bin/tcc-mes`, the first TinyCC |

We need `simple-patch` to change the source of `ungz` and `untar`.
But the source of `simple-patch` is inside an archive. The two
early copies unpack it. That brings us to **15 calls** in all.

The tools check, unpack and prepare three source archives.
On the last call, Forth compiles TinyCC
(`tcc-0.9.26-1147-gee75a10c`) with the Mes library. After the
build the guest exports the results. This time it **reads**
`/seed-forth`. Reading file 4 copies the resident dictionary
starting at `0x30000`. The last cell holds the link saved before
we added the assembler. The host follows the links to `runs` and
checks that it holds 15. The snapshot leaves out the last job's
definitions and the sector itself. Even the `+` that `cell[]`
calls is outside those bytes.

<details id="the-first-job-on-either-disk">
<summary>Compare the two boots and how they select a job</summary>

On the direct boot (`--forth`), the library stays in memory and
`/boot/start.fth` holds just the job that builds `kaem`.

The default boot starts with builder-hex0's 512-byte sector.
It assembles the kernel from hexadecimal text. Before the two
shell commands above, this kernel runs one extra command.

```text
hex0 /seed/000-seed.hex0 /seed-forth
```

Here `/seed-forth` is the 854-byte executable from the exercises.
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

## Compare the right files

Both of our boots use the Forth compiler to build `tcc-mes` and
check it against the same digest. Now change **which compiler
builds the first TinyCC**. The live-bootstrap project uses MesCC,
the C compiler in GNU Mes. We can compare the results using its
[published digests](https://github.com/fosslinux/live-bootstrap/blob/a49273cbb5c381b851198bc1e53c294702f4f7c9/steps/tcc-0.9.26/tcc-0.9.26.x86.checksums)
without rerunning MesCC.

From `tcc-mes` onward both builds follow the compiler stages in
`steps/tcc-0.9.26/pass1.kaem`.
`tcc-mes` builds `tcc-boot0`, which builds `tcc-boot1`, which builds
`tcc-boot2`. The script installs that last build as `tcc`.

**Read across each row** to compare the two routes. The table
shows the first eight hex digits of each SHA-256 digest from
`tinycc/README.md`. The last column names the reference used for
each full 64-digit check. A **pin** is an expected digest recorded
in advance. Where do the digests first agree? Which two compilers
produced that pair of files?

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

Which files does the host check after the boot?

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

## Reproduce the boot

Start in the pinned `forth-bootstrap/` checkout on x86-64 Linux
with Python 3, Bash, Git, GNU binutils, coreutils, `curl` and QEMU
system emulation. Allow 4 GiB for the guest. Here's the full path
from the Forth sector to TinyCC.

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

Now give your new compiler the example we gave the boot sector.

```c
int twice(int n) { return n + n; }
int main(void) { return twice(21); }
```

With QEMU user emulation installed, run `python3 tests/tinycc/answer.py`
on your own successful build. The script checks the six files it
needs against the published digests, then runs the guest's TinyCC
under `qemu-i386`. It links the program with the guest's startup
files and libraries. Look for `guest TinyCC: twice(21) exited 42`.

For a separate run with breakpoints, try `python3 boot/trace.py`.
It follows `cell[]` through the assembler and all fifteen jobs.
Watch the caller change from `modrm,` to `cc-macro-hash-reset`.
The last stop is `write` in the job that builds `tcc-mes`.
Remember its stack effect, `( fd address count -- result )`?
Before the kernel writes a byte, the debugger can read the count
and the address of the whole executable from the stack. It hashes
those 975,624 bytes in memory. Look for `92d11438` again.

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

Agreement is evidence about the files we checked. The Forth and
MesCC routes share sources, build commands and a target, so they
could share a defect.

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

The first 512 bytes could already double 21. In all fifteen jobs
we watched `cell[]` call the same `+` that added 21 to itself.
The last job used that dictionary to build our first TinyCC.
Two builds later, the digest of `tcc-boot1` matches the one
live-bootstrap published.
