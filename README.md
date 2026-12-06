# FreeMilk on a real M1 Mac

Boots a hosted Apple Silicon Mac (macOS 26) desktop, installs FreeMilk from the
official DMG, and exposes the screen over VNC. Run the `FreeMilk on a real M1 Mac`
workflow from the Actions tab, then connect with any VNC client.

No Tailscale key is required: the job prints its public IP. If a
`TAILSCALE_AUTHKEY` secret exists it also joins that tailnet.
