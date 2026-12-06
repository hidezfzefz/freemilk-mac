#!/usr/bin/env python3
"""Report basic scene statistics for an uncompressed BMP (sips can produce one).

Used by the workflow to answer a concrete question: does the macOS console
actually contain visible pixels, or is it a black framebuffer? Works without
PIL/numpy, which the CI image and this workstation do not have.
"""
import struct
import sys


def load_bmp(path):
    data = open(path, "rb").read()
    if data[:2] != b"BM":
        raise ValueError("not a BMP: %r" % data[:2])
    offset = struct.unpack_from("<I", data, 10)[0]
    width = struct.unpack_from("<i", data, 18)[0]
    height = struct.unpack_from("<i", data, 22)[0]
    bpp = struct.unpack_from("<H", data, 28)[0]
    if bpp not in (24, 32):
        raise ValueError("unsupported %d bpp" % bpp)
    stride = ((width * bpp + 31) // 32) * 4
    bottom_up = height > 0
    height = abs(height)
    return data, offset, width, height, bpp, stride, bottom_up


def stats(path, sample_step=7):
    data, offset, width, height, bpp, stride, bottom_up = load_bmp(path)
    step = bpp // 8
    total = 0
    luma_sum = 0.0
    white = dark = colored = 0
    for y in range(0, height, sample_step):
        row = y if bottom_up else height - 1 - y
        base = offset + row * stride
        for x in range(0, width, sample_step):
            i = base + x * step
            b, g, r = data[i], data[i + 1], data[i + 2]
            luma = (r + g + b) / 3.0
            luma_sum += luma
            total += 1
            if luma > 235:
                white += 1
            if luma < 40:
                dark += 1
            if max(r, g, b) - min(r, g, b) > 25:
                colored += 1
    return {
        "size": "%dx%d" % (width, height),
        "bpp": bpp,
        "samples": total,
        "meanLuma": round(luma_sum / total, 1),
        "whitePct": round(100.0 * white / total, 1),
        "darkPct": round(100.0 * dark / total, 1),
        "colorPct": round(100.0 * colored / total, 1),
    }


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: bmpstats.py FILE.bmp")
    s = stats(sys.argv[1])
    print(", ".join("%s=%s" % kv for kv in s.items()))
