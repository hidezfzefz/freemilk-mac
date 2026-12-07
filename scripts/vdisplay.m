// Create a real (virtual) display in the WindowServer using the private
// CGVirtualDisplay API. Headless Macs use this to get a canvas that Screen
// Sharing (and any window capture) can actually render into.
//
// Build: clang -fobjc-arc -framework Foundation -framework CoreGraphics \
//              -framework AppKit -o vdisplay vdisplay.m
// Usage: ./vdisplay [width height]
#import <Foundation/Foundation.h>
#import <CoreGraphics/CoreGraphics.h>
#import <AppKit/AppKit.h>
#import <objc/message.h>
#import <dlfcn.h>
#import <unistd.h>

@interface CGVirtualDisplayDescriptor : NSObject
- (void)setName:(NSString *)n;
- (void)setMaxPixelsWide:(unsigned)w;
- (void)setMaxPixelsHigh:(unsigned)h;
- (void)setSizeInMillimeters:(CGSize)s;
- (void)setSerialNum:(unsigned)n;
- (void)setProductID:(unsigned)n;
- (void)setVendorID:(unsigned)n;
- (void)setQueue:(dispatch_queue_t)q;
- (void)setTerminationHandler:(id)h;
@end

@interface CGVirtualDisplayMode : NSObject
- (instancetype)initWithWidth:(unsigned)w height:(unsigned)h refreshRate:(double)r;
@end

@interface CGVirtualDisplaySettings : NSObject
- (void)setHiDPI:(BOOL)b;
- (void)setModes:(NSArray *)m;
@end

@interface CGVirtualDisplay : NSObject
- (instancetype)initWithDescriptor:(CGVirtualDisplayDescriptor *)d;
- (BOOL)applySettings:(CGVirtualDisplaySettings *)s;
@end

static Class cls(const char *name) {
    Class c = NSClassFromString([NSString stringWithUTF8String:name]);
    if (!c) {
        dlopen("/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics", RTLD_NOW);
        c = NSClassFromString([NSString stringWithUTF8String:name]);
    }
    return c;
}

int main(int argc, char **argv) {
    @autoreleasepool {
        unsigned W = argc > 2 ? (unsigned)atoi(argv[1]) : 1600;
        unsigned H = argc > 2 ? (unsigned)atoi(argv[2]) : 1000;

        Class descC = cls("CGVirtualDisplayDescriptor");
        Class modeC = cls("CGVirtualDisplayMode");
        Class setC  = cls("CGVirtualDisplaySettings");
        Class dispC = cls("CGVirtualDisplay");
        if (!descC || !modeC || !setC || !dispC) {
            fprintf(stderr, "CGVirtualDisplay private classes unavailable\n");
            return 3;
        }

        CGVirtualDisplayDescriptor *d = [[descC alloc] init];
        [d setName:@"FreeMilk Virtual"];
        [d setMaxPixelsWide:W];
        [d setMaxPixelsHigh:H];
        [d setSizeInMillimeters:CGSizeMake(W * 0.26, H * 0.26)]; // ~ 250 px/inch
        [d setSerialNum:0x1234];
        [d setProductID:0x5678];
        [d setVendorID:0x9ABC];
        [d setQueue:dispatch_get_main_queue()];

        CGVirtualDisplay *v = [[dispC alloc] initWithDescriptor:d];
        if (!v) { fprintf(stderr, "initWithDescriptor failed\n"); return 4; }

        CGVirtualDisplayMode *m = [[modeC alloc] initWithWidth:W height:H refreshRate:60.0];
        CGVirtualDisplaySettings *s = [[setC alloc] init];
        [s setHiDPI:NO];
        [s setModes:@[m]];
        BOOL ok = [v applySettings:s];
        fprintf(stdout, "applySettings=%s display=%ux%u\n", ok ? "true" : "false", W, H);
        fflush(stdout);
        if (!ok) return 5;

        // keep the object alive so the display persists while we run
        fprintf(stdout, "virtual display live for 1800s (pid %d)\n", getpid());
        fflush(stdout);
        [NSThread sleepForTimeInterval:1800];
        (void)v;
    }
    return 0;
}
