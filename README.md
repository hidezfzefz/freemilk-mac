# FreeMilk on a real M1 Mac

Boots a hosted Apple Silicon Mac (macOS 26) desktop, installs FreeMilk from the
official DMG, and exposes the screen over VNC. Run the `FreeMilk on a real M1 Mac`
workflow from the Actions tab, then connect with any VNC client.

No Tailscale key is required: the job prints its public IP. If a
`TAILSCALE_AUTHKEY` secret exists it also joins that tailnet.

## Working remote desktop (verified)

Screen Sharing (ARD) on a headless macOS VM sends a black framebuffer, so VNC cannot show
anything. The fix is two parts:

1. **Virtual display** — `scripts/vdisplay.m` creates a real display via `CGVirtualDisplay`
   (`applySettings=true`, 1920x1080), so the WindowServer has a canvas to render into.
2. **Live screen server** — `scripts/livescreen.py` captures that display with `screencapture`
   and serves it as a live JPEG stream over any 443 tunnel, injecting mouse/keyboard events with
   `CGEventPost` (`postEventAccess: true` on the runner).

Open the `live screen:` URL printed on the connection card in issue #1. Click to control,
`t` to type. Screenshots: `docs/freemilk-login.jpg`, `docs/remote-control.jpg`.

Expiry: each run lasts `hours` (default 1). Re-run **FreeMilk on a real M1 Mac** to get a fresh
URL — the tunnel, virtual display and app launch all happen automatically.
