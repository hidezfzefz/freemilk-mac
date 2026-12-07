// Dump every window the WindowServer knows about, on-screen or not.
// Windows exist as independent surfaces, so a window can be captured even when
// the machine has no attached display. Format: id|owner|layer|WxH|name
import Foundation
import CoreGraphics

let opts: CGWindowListOption = [.optionAll]
guard let raw = CGWindowListCopyWindowInfo(opts, kCGNullWindowID) as? [[String: Any]] else {
    FileHandle.standardError.write("window server unavailable\n".data(using: .utf8)!)
    exit(2)
}

print("count=\(raw.count)")
for w in raw {
    let owner = w[kCGWindowOwnerName as String] as? String ?? "?"
    let name = w[kCGWindowName as String] as? String ?? ""
    let num = w[kCGWindowNumber as String] as? Int ?? -1
    let layer = w[kCGWindowLayer as String] as? Int ?? -999
    let onscreen = (w[kCGWindowIsOnscreen as String] as? Bool) ?? false
    let b = w[kCGWindowBounds as String] as? [String: Any] ?? [:]
    let bw = Int((b["Width"] as? Double) ?? 0)
    let bh = Int((b["Height"] as? Double) ?? 0)
    let alpha = (w[kCGWindowAlpha as String] as? Double) ?? -1
    print("\(num)|\(owner)|\(layer)|\(bw)x\(bh)|\(onscreen ? "on" : "off")|\(alpha)|\(name)")
}
