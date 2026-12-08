#!/usr/bin/env python3
"""Live view of the Mac's display without Screen Sharing.

Screen Sharing (ARD) sends a black framebuffer on a headless VM, but
`screencapture` reads the same display fine. This serves those captures as a
live JPEG stream over plain HTTP, and injects mouse/keyboard events with
CGEventPost so the page can actually drive the app.

    python3 livescreen.py [port]      # default 8081

Endpoints: / (viewer page), /frame (latest jpeg), /move?x=&y=, /click?x=&y=&b=l|r,
/scroll?dy=, /key?code=, /text?s=, /preflight, /size
"""
import ctypes
import ctypes.util
import json
import os
import subprocess
import sys
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

FRAME = "/private/tmp/livescreen.jpg"
LOCK = threading.Lock()
FRAME_INFO = {"w": 0, "h": 0}

CG = ctypes.CDLL(ctypes.util.find_library("CoreGraphics") or
                 "/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics")
CF = ctypes.CDLL(ctypes.util.find_library("CoreFoundation") or
                 "/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")


class CGPoint(ctypes.Structure):
    _fields_ = [("x", ctypes.c_double), ("y", ctypes.c_double)]


CG.CGEventCreateMouseEvent.argtypes = [ctypes.c_void_p, ctypes.c_uint32, CGPoint, ctypes.c_uint32]
CG.CGEventCreateMouseEvent.restype = ctypes.c_void_p
CG.CGEventCreateKeyboardEvent.argtypes = [ctypes.c_void_p, ctypes.c_uint16, ctypes.c_bool]
CG.CGEventCreateKeyboardEvent.restype = ctypes.c_void_p
CG.CGEventPost.argtypes = [ctypes.c_uint32, ctypes.c_void_p]
CG.CGEventSetFlags.argtypes = [ctypes.c_void_p, ctypes.c_uint64]
CG.CGEventKeyboardSetUnicodeString.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_void_p]
CG.CGEventCreateScrollWheelEvent.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32,
                                             ctypes.c_int32]
CG.CGEventCreateScrollWheelEvent.restype = ctypes.c_void_p
CG.CGEventCreate.argtypes = [ctypes.c_void_p]
CG.CGEventCreate.restype = ctypes.c_void_p
CF.CFStringCreateWithCString.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_uint32]
CF.CFStringCreateWithCString.restype = ctypes.c_void_p
CF.CFRelease.argtypes = [ctypes.c_void_p]

try:
    CG.CGPreflightPostEventAccess.restype = ctypes.c_bool
    PREFLIGHT = CG.CGPreflightPostEventAccess
except AttributeError:
    PREFLIGHT = lambda: None

KCG_HID_EVENT_TAP = 0
KCG_SESSION_EVENT_TAP = 1
LEFT_DOWN, LEFT_UP, RIGHT_DOWN, RIGHT_UP, MOVE, DRAG = 1, 2, 3, 4, 5, 6
MOUSE_DOWN, MOUSE_UP = 5, 6


def post(ev, tap=KCG_HID_EVENT_TAP):
    if not ev:
        return False
    CG.CGEventPost(tap, ev)
    CF.CFRelease(ev)
    return True


def post_to_both(ev_factory):
    """HID tap covers the console; session tap is the fallback on some VMs."""
    ok = post(ev_factory(), KCG_HID_EVENT_TAP)
    ok = post(ev_factory(), KCG_SESSION_EVENT_TAP) or ok
    return ok


def mouse(kind, x, y):
    p = CGPoint(float(x), float(y))
    return post(CG.CGEventCreateMouseEvent(None, kind, p, 0))


def click(x, y, button="l"):
    down, up = (LEFT_DOWN, LEFT_UP) if button != "r" else (RIGHT_DOWN, RIGHT_UP)
    mouse(MOVE, x, y)
    time.sleep(0.03)
    mouse(down, x, y)
    time.sleep(0.05)
    mouse(up, x, y)
    return True


def scroll(dy):
    return post(CG.CGEventCreateScrollWheelEvent(None, 1, 1, int(dy)))


def keycode(code, down):
    return post(CG.CGEventCreateKeyboardEvent(None, int(code), bool(down)))


def type_text(text):
    ok = False
    for ch in text:
        buf = ctypes.create_string_buffer(ch.encode("utf-16-le"), 8)
        for down in (True, False):
            ev = CG.CGEventCreateKeyboardEvent(None, 0, down)
            if not ev:
                continue
            CG.CGEventKeyboardSetUnicodeString(ev, 1, ctypes.cast(buf, ctypes.c_void_p))
            CG.CGEventPost(KCG_HID_EVENT_TAP, ev)
            CF.CFRelease(ev)
            ok = True
            time.sleep(0.01)
    return ok


INDEX = """<!doctype html><meta charset=utf-8>
<title>FreeMilk · live screen</title>
<style>
 html,body{margin:0;height:100%;background:#0b0b0c;overflow:hidden;font:13px -apple-system,system-ui,sans-serif}
 #wrap{position:fixed;inset:0;display:flex;align-items:center;justify-content:center}
 img{max-width:100%;max-height:100%;cursor:crosshair;image-rendering:auto}
 #hud{position:fixed;left:8px;bottom:8px;color:#8a8a8f;background:#0009;padding:4px 8px;border-radius:6px}
 #hud b{color:#e8e8ea}
 #type{position:fixed;left:8px;top:8px;right:8px;display:none;padding:8px;border-radius:8px;border:1px solid #333;background:#111;color:#eee;font:14px ui-monospace,monospace}
</style>
<div id=wrap><img id=screen alt=screen></div>
<div id=hud>live · <b id=fps>–</b> fps · click to control · press <b>t</b> to type</div>
<input id=type placeholder="type here, Enter sends">
<script>
const img = document.getElementById('screen');
const hud = document.getElementById('fps');
let w = 0, h = 0, count = 0, t0 = performance.now(), last = 0;
async function tick() {
  try {
    const r = await fetch('/frame?t=' + Date.now(), {cache:'no-store'});
    if (r.ok) {
      const b = await r.blob();
      const url = URL.createObjectURL(b);
      const prev = img.dataset.url;
      img.onload = () => { if (prev) URL.revokeObjectURL(prev); };
      img.dataset.url = url;
      img.src = url;
      count++;
      const now = performance.now();
      if (now - t0 > 1000) { hud.textContent = (count * 1000 / (now - t0)).toFixed(1); count = 0; t0 = now; }
    }
  } catch (e) {}
  setTimeout(tick, 120);
}
async function dims() {
  const r = await fetch('/size', {cache:'no-store'});
  const j = await r.json(); w = j.w; h = j.h;
}
img.addEventListener('click', (e) => {
  const r = img.getBoundingClientRect();
  const x = Math.round((e.clientX - r.left) * (w / r.width));
  const y = Math.round((e.clientY - r.top) * (h / r.height));
  fetch('/click?x=' + x + '&y=' + y + '&b=' + (e.button === 2 ? 'r' : 'l'));
});
img.addEventListener('contextmenu', e => e.preventDefault());
let lastMove = 0;
img.addEventListener('mousemove', (e) => {
  const now = performance.now(); if (now - lastMove < 120) return; lastMove = now;
  const r = img.getBoundingClientRect();
  const x = Math.round((e.clientX - r.left) * (w / r.width));
  const y = Math.round((e.clientY - r.top) * (h / r.height));
  fetch('/move?x=' + x + '&y=' + y).catch(() => {});
});
img.addEventListener('wheel', (e) => {
  e.preventDefault();
  fetch('/scroll?dy=' + (e.deltaY > 0 ? -1 : 1)).catch(() => {});
}, {passive: false});
const field = document.getElementById('type');
addEventListener('keydown', (e) => {
  if (document.activeElement === field) return;
  if (e.key === 't') { e.preventDefault(); field.style.display = 'block'; field.focus(); return; }
});
field.addEventListener('keydown', (e) => {
  if (e.key === 'Escape') { field.style.display = 'none'; field.blur(); return; }
  if (e.key === 'Enter') { fetch('/text?s=' + encodeURIComponent(field.value)); field.value = ''; }
});
setInterval(dims, 3000);
dims(); tick();
</script>
"""


def grab_loop(interval=0.45):
    while True:
        started = time.time()
        try:
            subprocess.run(["/usr/sbin/screencapture", "-x", "-t", "jpg", FRAME],
                           check=False, timeout=10,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            if os.path.exists(FRAME):
                with LOCK:
                    FRAME_INFO["at"] = time.time()
        except Exception:
            pass
        time.sleep(max(0.05, interval - (time.time() - started)))


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def _send(self, body, ctype):
        if isinstance(body, str):
            body = body.encode()
        self.send_response(200)
        self.send_header("content-type", ctype)
        self.send_header("cache-control", "no-store")
        self.send_header("content-length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        q = urllib.parse.parse_qs(u.query)
        try:
            if u.path == "/":
                return self._send(INDEX, "text/html; charset=utf-8")
            if u.path == "/frame":
                try:
                    with LOCK:
                        data = open(FRAME, "rb").read()
                except OSError:
                    data = b""
                return self._send(data, "image/jpeg")
            if u.path == "/size":
                return self._send(json.dumps(size_of()), "application/json")
            if u.path == "/preflight":
                return self._send(json.dumps({"postEventAccess": PREFLIGHT(),
                                              "screencapture": os.path.exists(FRAME)}),
                                  "application/json")
            if u.path == "/move":
                mouse(MOVE, float(q.get("x", ["0"])[0]), float(q.get("y", ["0"])[0]))
                return self._send("ok", "text/plain")
            if u.path == "/click":
                click(float(q.get("x", ["0"])[0]), float(q.get("y", ["0"])[0]),
                      q.get("b", ["l"])[0])
                return self._send("ok", "text/plain")
            if u.path == "/scroll":
                scroll(q.get("dy", ["1"])[0])
                return self._send("ok", "text/plain")
            if u.path == "/key":
                code = int(q.get("code", ["0"])[0])
                keycode(code, True)
                time.sleep(0.03)
                keycode(code, False)
                return self._send("ok", "text/plain")
            if u.path == "/text":
                type_text(q.get("s", [""])[0])
                return self._send("ok", "text/plain")
        except Exception as exc:  # keep the stream alive whatever the client sends
            return self._send("error: %s" % exc, "text/plain")
        self.send_response(404)
        self.send_header("content-length", "0")
        self.end_headers()


def size_of():
    """Read the JPEG's SOF header for the real display size."""
    try:
        with LOCK:
            data = open(FRAME, "rb").read()
        i = 2
        while i < len(data) - 9:
            if data[i] != 0xFF:
                i += 1
                continue
            marker = data[i + 1]
            if marker in (0xC0, 0xC1, 0xC2):
                h = (data[i + 5] << 8) | data[i + 6]
                w = (data[i + 7] << 8) | data[i + 8]
                return {"w": w, "h": h}
            seglen = (data[i + 2] << 8) | data[i + 3]
            i += 2 + seglen
    except Exception:
        pass
    return {"w": FRAME_INFO.get("w", 0), "h": FRAME_INFO.get("h", 0)}


def main():
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8081
    threading.Thread(target=grab_loop, daemon=True).start()
    time.sleep(1.2)
    print("live screen on http://127.0.0.1:%d size=%s postEventAccess=%s"
          % (port, size_of(), PREFLIGHT()), flush=True)
    ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()


if __name__ == "__main__":
    main()
