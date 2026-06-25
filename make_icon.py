"""
Generate claude_pet.ico from the pixel sprite, with NO third-party libraries.
Builds an RGBA PNG (stdlib zlib) and wraps it in an ICO container
(Windows supports PNG-compressed icons).
"""
import os
import zlib
import struct

CELL = 16  # px per sprite cell -> 16*16 grid = 256x256 icon

RGBA = {
    "O": (0xD9, 0x77, 0x57, 255),
    "L": (0xE8, 0x99, 0x7B, 255),
    "D": (0xA8, 0x49, 0x2B, 255),
    "E": (0x2B, 0x1A, 0x12, 255),
    "W": (0xF4, 0xE4, 0xDC, 255),
    ".": (0, 0, 0, 0),
}

GRID = [
    "................",
    "...DDDDDDDDDD...",
    "..DLLLLLLLLLLD..",
    "..DOOOOOOOOOOD..",
    "OODOOEEOOEEOODOO",
    "OODOOEWOOEWOODOO",
    "..DOOOOOOOOOOD..",
    "..DOOOOOOOOOOD..",
    "..DOOOOOOOOOOD..",
    "..DOOOOOOOOOOD..",
    "..DOOOOOOOOOOD..",
    "..DDDDDDDDDDDD..",
    "...O..O..O..O...",
    "...D..D..D..D...",
    "................",
    "................",
]

W = H = len(GRID) * CELL


def png_bytes():
    raw = bytearray()
    for gy in range(len(GRID)):
        for _ in range(CELL):                       # repeat each row CELL times
            raw.append(0)                           # PNG filter byte (none)
            for gx in range(len(GRID[gy])):
                r, g, b, a = RGBA.get(GRID[gy][gx], (0, 0, 0, 0))
                raw.extend((r, g, b, a) * CELL)     # repeat each pixel CELL times

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    sig = b"\x89PNG\r\n\x1a\n"
    ihdr = struct.pack(">IIBBBBB", W, H, 8, 6, 0, 0, 0)   # 8-bit RGBA
    idat = zlib.compress(bytes(raw), 9)
    return sig + chunk(b"IHDR", ihdr) + chunk(b"IDAT", idat) + chunk(b"IEND", b"")


def main():
    png = png_bytes()
    here = os.path.dirname(os.path.abspath(__file__))
    out = os.path.join(here, "claude_pet.ico")
    # ICONDIR (6 bytes) + one ICONDIRENTRY (16 bytes) + PNG payload
    header = struct.pack("<HHH", 0, 1, 1)
    entry = struct.pack(
        "<BBBBHHII",
        0 if W >= 256 else W,   # width  (0 == 256)
        0 if H >= 256 else H,   # height (0 == 256)
        0, 0, 1, 32,            # colors, reserved, planes, bpp
        len(png), 6 + 16,       # size, offset
    )
    with open(out, "wb") as fh:
        fh.write(header + entry + png)
    print("wrote", out, "(", len(png) + 22, "bytes )")


if __name__ == "__main__":
    main()
