#!/usr/bin/env python3
"""Decode a PNG (8-bit RGB/RGBA, non-interlaced) with the standard library only
and print either stats or an ASCII preview.

Usage: pngpreview.py FILE [--ascii] [--cols N]
"""
import struct
import sys
import zlib

CHARS = " .:-=+*#%@"


def decode(path):
    data = open(path, "rb").read()
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise SystemExit("not a PNG: " + path)
    pos, idat, ihdr = 8, [], None
    while pos < len(data):
        (length,) = struct.unpack(">I", data[pos:pos + 4])
        ctype = data[pos + 4:pos + 8]
        body = data[pos + 8:pos + 8 + length]
        pos += 12 + length
        if ctype == b"IHDR":
            ihdr = struct.unpack(">IIBBBBB", body)
        elif ctype == b"IDAT":
            idat.append(body)
        elif ctype == b"IEND":
            break
    if not ihdr:
        raise SystemExit("no IHDR")
    w, h, depth, color, _, _, interlace = ihdr
    if depth != 8 or interlace:
        raise SystemExit("unsupported PNG (depth=%d interlace=%d)" % (depth, interlace))
    channels = {0: 1, 2: 3, 4: 2, 6: 4}[color]
    raw = zlib.decompress(b"".join(idat))
    stride = w * channels
    out = bytearray(h * stride)
    prev = bytearray(stride)
    p = 0
    for y in range(h):
        f = raw[p]
        p += 1
        line = bytearray(raw[p:p + stride])
        p += stride
        if f == 1:
            for i in range(channels, stride):
                line[i] = (line[i] + line[i - channels]) & 0xFF
        elif f == 2:
            for i in range(stride):
                line[i] = (line[i] + prev[i]) & 0xFF
        elif f == 3:
            for i in range(stride):
                a = line[i - channels] if i >= channels else 0
                line[i] = (line[i] + ((a + prev[i]) >> 1)) & 0xFF
        elif f == 4:
            for i in range(stride):
                a = line[i - channels] if i >= channels else 0
                b = prev[i]
                c = prev[i - channels] if i >= channels else 0
                pa, pb, pc = abs(b - c), abs(a - c), abs(a + b - 2 * c)
                pr = a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
                line[i] = (line[i] + pr) & 0xFF
        out[y * stride:(y + 1) * stride] = line
        prev = line
    return w, h, channels, bytes(out)


def luma(w, h, ch, buf):
    out = []
    for y in range(h):
        row = []
        base = y * w * ch
        for x in range(w):
            i = base + x * ch
            if ch >= 3:
                r, g, b = buf[i], buf[i + 1], buf[i + 2]
                row.append((r * 299 + g * 587 + b * 114) // 1000)
            else:
                row.append(buf[i])
        out.append(row)
    return out


def main():
    path = sys.argv[1]
    ascii_out = "--ascii" in sys.argv
    cols = 64
    if "--cols" in sys.argv:
        cols = int(sys.argv[sys.argv.index("--cols") + 1])
    w, h, ch, buf = decode(path)
    L = luma(w, h, ch, buf)
    flat = [v for row in L for v in row]
    n = len(flat)
    mean = sum(flat) / n
    dark = sum(1 for v in flat if v < 16) * 100.0 / n
    white = sum(1 for v in flat if v > 235) * 100.0 / n
    var = sum((v - mean) ** 2 for v in flat) / n
    print("size=%dx%d ch=%d samples=%d meanLuma=%.1f darkPct=%.1f whitePct=%.1f stdDev=%.1f"
          % (w, h, ch, n, mean, dark, white, var ** 0.5))
    if ascii_out:
        step_x = max(1, w // cols)
        step_y = max(1, step_x * 2)
        for y in range(0, h, step_y):
            print("".join(CHARS[min(9, L[y][x] * 10 // 256)] for x in range(0, w, step_x)))


if __name__ == "__main__":
    main()
