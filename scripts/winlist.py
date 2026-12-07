#!/usr/bin/env python3
"""Window inventory with no compiler and no third-party modules.

Calls CoreGraphics/CoreFoundation through ctypes, so it runs on any macOS
Python 3 even when clang or swift is unavailable.

Output: id|owner|layer|WxH|on/off|alpha|name  and  count=N (stderr)
"""
import ctypes
import ctypes.util
import sys

CG = ctypes.CDLL(ctypes.util.find_library("CoreGraphics") or
                 "/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics")
CF = ctypes.CDLL(ctypes.util.find_library("CoreFoundation") or
                 "/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")

CFIndex = ctypes.c_long
CFTypeRef = ctypes.c_void_p
CFArrayRef = ctypes.c_void_p
CFDictRef = ctypes.c_void_p
CFStringRef = ctypes.c_void_p
CFNumberRef = ctypes.c_void_p
Boolean = ctypes.c_ubyte

CF.CFArrayGetCount.argtypes = [CFArrayRef]
CF.CFArrayGetCount.restype = CFIndex
CF.CFArrayGetValueAtIndex.argtypes = [CFArrayRef, CFIndex]
CF.CFArrayGetValueAtIndex.restype = CFTypeRef
CF.CFDictionaryGetValue.argtypes = [CFDictRef, ctypes.c_void_p]
CF.CFDictionaryGetValue.restype = ctypes.c_void_p
CF.CFStringGetCString.argtypes = [CFStringRef, ctypes.c_char_p, CFIndex, ctypes.c_uint32]
CF.CFStringGetCString.restype = Boolean
CF.CFNumberGetValue.argtypes = [CFNumberRef, ctypes.c_int, ctypes.c_void_p]
CF.CFNumberGetValue.restype = Boolean
CG.CGWindowListCopyWindowInfo.argtypes = [ctypes.c_uint32, ctypes.c_uint32]
CG.CGWindowListCopyWindowInfo.restype = CFArrayRef


def cf_key(name):
    """Address of an exported CFStringRef global such as kCGWindowOwnerName."""
    return ctypes.c_void_p.in_dll(CG, name).value


KEYS = {
    key: cf_key(key)
    for key in ("kCGWindowOwnerName", "kCGWindowName", "kCGWindowNumber",
                "kCGWindowLayer", "kCGWindowBounds", "kCGWindowIsOnscreen",
                "kCGWindowAlpha")
}


def as_str(ref):
    if not ref:
        return ""
    buf = ctypes.create_string_buffer(4096)
    if CF.CFStringGetCString(CFStringRef(ref), buf, 4096, 0x08000100):  # UTF-8
        return buf.value.decode("utf-8", "replace")
    return ""


def as_num(ref, kind=ctypes.c_longlong):
    if not ref:
        return 0
    val = kind()
    size = 8 if kind in (ctypes.c_longlong, ctypes.c_double) else 8
    # kCFNumberSInt64Type = 4, kCFNumberDoubleType = 13
    cftype = 13 if kind is ctypes.c_double else 4
    CF.CFNumberGetValue(CFNumberRef(ref), cftype, ctypes.byref(val))
    return val.value


def main():
    # kCGWindowListOptionAll = 0, kCGNullWindowID = 0
    arr = CG.CGWindowListCopyWindowInfo(0, 0)
    if not arr:
        print("count=0 (window server unavailable)", file=sys.stderr)
        return 2
    n = CF.CFArrayGetCount(arr)
    print("count=%d" % n, file=sys.stderr)
    for i in range(n):
        win = CF.CFArrayGetValueAtIndex(arr, i)
        get = lambda k: CF.CFDictionaryGetValue(win, KEYS[k])
        bounds = get("kCGWindowBounds")
        bw = bh = 0
        if bounds:
            # kCGWindowBounds is a dictionary with Width/Height numbers
            bw = as_num(CF.CFDictionaryGetValue(bounds, make_cfstring(b"Width")))
            bh = as_num(CF.CFDictionaryGetValue(bounds, make_cfstring(b"Height")))
        print("%d|%s|%d|%dx%d|%s|%.2f|%s" % (
            as_num(get("kCGWindowNumber")),
            as_str(get("kCGWindowOwnerName")),
            as_num(get("kCGWindowLayer")),
            bw, bh,
            "on" if as_num(get("kCGWindowIsOnscreen")) else "off",
            as_num(get("kCGWindowAlpha"), ctypes.c_double),
            as_str(get("kCGWindowName")),
        ))
    return 0


CF.CFStringCreateWithCString.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_uint32]
CF.CFStringCreateWithCString.restype = CFStringRef


def make_cfstring(b):
    return CF.CFStringCreateWithCString(None, b, 0x08000100)


if __name__ == "__main__":
    sys.exit(main())
