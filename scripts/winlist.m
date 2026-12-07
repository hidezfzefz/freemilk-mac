// Window inventory via CGWindowListCopyWindowInfo (ObjC + clang: no swift needed).
// Output: "id|owner|layer|WxH|on/off|alpha|name" lines, then "count=N" on stderr out.
#import <Foundation/Foundation.h>
#import <CoreGraphics/CoreGraphics.h>

int main(void) {
    @autoreleasepool {
        CFArrayRef arr = CGWindowListCopyWindowInfo(kCGWindowListOptionAll, kCGNullWindowID);
        if (!arr) { fprintf(stderr, "no window list\n"); return 2; }
        NSArray *list = (__bridge_transfer NSArray *)arr;
        fprintf(stderr, "count=%lu\n", (unsigned long)list.count);
        for (NSDictionary *w in list) {
            NSString *owner = w[(id)kCGWindowOwnerName] ?: @"?";
            NSString *name = w[(id)kCGWindowName] ?: @"";
            NSNumber *num = w[(id)kCGWindowNumber] ?: @(-1);
            NSNumber *layer = w[(id)kCGWindowLayer] ?: @(-999);
            NSNumber *on = w[(id)kCGWindowIsOnscreen] ?: @NO;
            NSNumber *alpha = w[(id)kCGWindowAlpha] ?: @(-1);
            NSDictionary *b = w[(id)kCGWindowBounds] ?: @{};
            int bw = [b[@"Width"] intValue], bh = [b[@"Height"] intValue];
            printf("%d|%s|%d|%dx%d|%s|%.2f|%s\n", num.intValue,
                   owner.UTF8String, layer.intValue, bw, bh,
                   on.boolValue ? "on" : "off", alpha.doubleValue, name.UTF8String);
        }
        fflush(stdout);
    }
    return 0;
}
