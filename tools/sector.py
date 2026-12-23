#!/usr/bin/env python3
"""Print boot/sector.s alongside the bytes the BIOS loads at 7C00."""

import argparse
from hashlib import sha256
from pathlib import Path
import re
import subprocess
import tempfile


def render(source: Path) -> str:
    boot = source / "boot"
    asm = boot / "sector.s"
    with tempfile.TemporaryDirectory() as temp:
        listing = Path(temp) / "sector.lst"
        obj = Path(temp) / "sector.o"
        image = Path(temp) / "sector.bin"
        subprocess.run(["as", "--32", "--fatal-warnings", f"-al={listing}",
                        "-o", obj, asm], check=True)
        subprocess.run(["ld", "-m", "elf_i386", "-Ttext", "0x7c00", "-e", "start",
                        "--oformat", "binary", "-o", image, obj], check=True)
        data = image.read_bytes()
        # Use as for line offsets only. Addresses in its byte column still
        # need relocation, so read the actual bytes from the linked image.
        starts = [(int(line), int(offset, 16)) for line, offset in
                  re.findall(r"^ *(\d+) ([0-9a-fA-F]{4}) ", listing.read_text(), re.M)]

    if len(data) != 512 or data[-2:] != b"\x55\xaa":
        raise ValueError("expected a 512-byte sector with the BIOS signature")
    pins = (boot / "pins.sha256").read_text().splitlines()
    if f"{sha256(data).hexdigest()}  sector.bin" not in pins:
        raise ValueError("sector.bin differs from boot/pins.sha256")

    lines = asm.read_text().splitlines()
    if not starts or starts[0][1] != 0:
        raise ValueError("assembler listing must start at offset zero")
    starts.append((len(lines) + 1, len(data)))
    prefixes = {}
    for (line, lo), (next_line, hi) in zip(starts, starts[1:]):
        if not 1 <= line < next_line or not 1 <= hi - lo <= 8:
            raise ValueError(f"boot/sector.s line {line} needs one row of 1 to 8 bytes")
        octets = data[lo:hi].hex(" ").upper()
        prefixes[line] = f"{0x7c00 + lo:04X}  {octets:<23}  "

    rows = []
    for number, line in enumerate(lines, 1):
        prefix = prefixes.get(number, " " * 31)
        rows.append(prefix + line if line else prefix.rstrip())
    return "\n".join(rows) + "\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="root of the forth-bootstrap checkout")
    print(render(parser.parse_args().source), end="")
