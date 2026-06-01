#import <Cocoa/Cocoa.h>
#import <Foundation/Foundation.h>

// ============================================================================
// RingView
// ============================================================================
@interface RingView : NSView
@property (nonatomic) double percentage;
@end

@implementation RingView

- (void)drawRect:(NSRect)dirtyRect {
    [super drawRect:dirtyRect];
    CGFloat w = self.bounds.size.width, h = self.bounds.size.height;
    CGFloat size = fmin(w, h), lw = 2.5;
    CGFloat r = (size / 2.0) - lw;
    CGPoint c = CGPointMake(w / 2.0, h / 2.0);

    NSBezierPath *bg = [NSBezierPath bezierPath];
    [bg appendBezierPathWithArcWithCenter:c radius:r startAngle:0 endAngle:360];
    bg.lineWidth = lw; bg.lineCapStyle = NSLineCapStyleRound;
    [[NSColor colorWithWhite:0.55 alpha:1.0] setStroke]; [bg stroke];

    if (self.percentage > 0.01) {
        double start = 90.0, sweep = -(self.percentage / 100.0) * 360.0;
        NSBezierPath *fg = [NSBezierPath bezierPath];
        [fg appendBezierPathWithArcWithCenter:c radius:r startAngle:start endAngle:start + sweep];
        fg.lineWidth = lw; fg.lineCapStyle = NSLineCapStyleRound;

        [NSGraphicsContext saveGraphicsState];
        NSShadow *glow = [[NSShadow alloc] init];
        glow.shadowColor = [NSColor colorWithWhite:1.0 alpha:0.6];
        glow.shadowBlurRadius = 3.5; [glow set];
        [[NSColor whiteColor] setStroke]; [fg stroke];
        [NSGraphicsContext restoreGraphicsState];
        [[NSColor whiteColor] setStroke]; [fg stroke];
    }
}

- (void)setPercentage:(double)p {
    if (fabs(_percentage - p) > 0.01) { _percentage = p; [self setNeedsDisplay:YES]; }
}

@end


// ============================================================================
// AppDelegate
// ============================================================================
@interface AppDelegate : NSObject <NSApplicationDelegate>
@property (strong) NSStatusItem *statusItem;
@property (strong) RingView *ringView;
@property (strong) NSTimer *pollTimer;
@property (strong) NSDictionary *stats;
@property (nonatomic) NSTimeInterval lastDBModTime, lastQueryTime;
@end

static const CGFloat kRingSize = 18.0;
static const CGFloat kItemW    = 20.0;

@implementation AppDelegate

- (void)applicationDidFinishLaunching:(NSNotification *)notification {
    [NSApp setActivationPolicy:NSApplicationActivationPolicyAccessory];
    self.statusItem = [NSStatusBar.systemStatusBar statusItemWithLength:kItemW];

    NSButton *btn = self.statusItem.button;
    btn.title = @"";
    btn.bordered = NO;
    [btn setButtonType:NSButtonTypeMomentaryChange];
    btn.bezelStyle = NSBezelStyleRegularSquare;

    self.ringView = [[RingView alloc] initWithFrame:NSMakeRect(1, 2, kRingSize, kRingSize)];
    self.ringView.percentage = 0;
    [btn addSubview:self.ringView];

    self.statusItem.menu = [self buildMenu];
    self.lastDBModTime = self.lastQueryTime = 0;
    [self refresh]; [self startPolling];
}

- (void)startPolling {
    self.pollTimer = [NSTimer scheduledTimerWithTimeInterval:2.0 repeats:YES block:^(NSTimer *t) {
        [self checkAndRefresh];
    }];
}

- (void)checkAndRefresh {
    NSString *dbPath = [NSHomeDirectory() stringByAppendingPathComponent:@".codex/logs_2.sqlite"];
    NSFileManager *fm = [NSFileManager defaultManager];
    NSTimeInterval now = [[NSDate date] timeIntervalSince1970], dbMtime = 0;
    if ([fm fileExistsAtPath:dbPath]) {
        dbMtime = [[fm attributesOfItemAtPath:dbPath error:nil][NSFileModificationDate] timeIntervalSince1970];
    }
    if ((dbMtime > self.lastDBModTime || now - self.lastQueryTime > 15.0) && now - self.lastQueryTime > 2.0) {
        self.lastDBModTime = dbMtime; [self refresh];
    }
}

- (NSString *)fetchStats {
    NSString *sp = [NSHomeDirectory() stringByAppendingPathComponent:@".codex/plugins/token-monitor/scripts/query_tokens.py"];
    NSTask *task = [[NSTask alloc] init];
    task.executableURL = [NSURL fileURLWithPath:@"/usr/bin/python3"];
    task.arguments = @[sp, @"--json"];
    NSPipe *outPipe = [NSPipe pipe];
    task.standardOutput = outPipe;
    task.standardError = [NSFileHandle fileHandleWithNullDevice];
    @try { [task launch]; [task waitUntilExit];
        if (task.terminationStatus != 0) return nil;
        return [[NSString alloc] initWithData:[outPipe.fileHandleForReading readDataToEndOfFile] encoding:NSUTF8StringEncoding];
    } @catch (NSException *e) { return nil; }
}

- (void)refresh {
    self.lastQueryTime = [[NSDate date] timeIntervalSince1970];
    dispatch_async(dispatch_get_global_queue(DISPATCH_QUEUE_PRIORITY_DEFAULT, 0), ^{
        NSString *json = [self fetchStats];
        dispatch_async(dispatch_get_main_queue(), ^{
            if (!json) return;
            NSDictionary *p = [NSJSONSerialization JSONObjectWithData:[json dataUsingEncoding:NSUTF8StringEncoding] options:0 error:nil];
            if (p) { self.stats = p; [self updateDisplay]; [self rebuildMenu]; }
        });
    });
}

- (NSString *)formatNum:(NSInteger)n {
    if (n >= 1000000) return [NSString stringWithFormat:@"%.1fM", n / 1000000.0];
    if (n >= 1000)    return [NSString stringWithFormat:@"%.1fK", n / 1000.0];
    return [NSString stringWithFormat:@"%ld", (long)n];
}

- (void)updateDisplay {
    if (!self.stats) return;
    NSDictionary *ctx = self.stats[@"context"];
    double pct = 0;
    if (ctx && ctx[@"usage_pct"] != [NSNull null]) pct = [ctx[@"usage_pct"] doubleValue];
    self.ringView.percentage = pct;
}

- (NSMenu *)buildMenu {
    NSMenu *menu = [[NSMenu alloc] init];
    menu.autoenablesItems = NO;

    NSDictionary *ctx = self.stats[@"context"];
    NSDictionary *today = self.stats[@"today"];
    NSDictionary *cache = self.stats[@"cache"];

    if (!ctx || ctx[@"estimated_tokens"] == [NSNull null]) {
        NSMenuItem *mi = [[NSMenuItem alloc] initWithTitle:@"⏳ 等待数据..." action:nil keyEquivalent:@""];
        mi.enabled = NO; [menu addItem:mi];
        [self addActionsToMenu:menu]; return menu;
    }

    // --- Context ---
    double pct = [ctx[@"usage_pct"] doubleValue];
    NSString *icon = pct > 80 ? @"🔴" : pct > 50 ? @"🟡" : @"🟢";
    {
        NSString *t = [NSString stringWithFormat:@"%@ 上下文占用: %.1f%%", icon, pct];
        NSMenuItem *mi = [[NSMenuItem alloc] initWithTitle:t action:nil keyEquivalent:@""];
        mi.enabled = NO; [menu addItem:mi];
    }
    {
        NSString *t = [NSString stringWithFormat:@"   %@ / %@ tokens",
            [self formatNum:[ctx[@"estimated_tokens"] integerValue]],
            [self formatNum:[ctx[@"context_limit"] integerValue]]];
        NSMenuItem *mi = [[NSMenuItem alloc] initWithTitle:t action:nil keyEquivalent:@""];
        mi.enabled = NO;
        mi.attributedTitle = [[NSAttributedString alloc] initWithString:t attributes:@{NSFontAttributeName: [NSFont menuFontOfSize:11]}];
        [menu addItem:mi];
    }
    if (ctx[@"model"] && ctx[@"model"] != [NSNull null]) {
        NSString *t = [NSString stringWithFormat:@"   模型: %@", ctx[@"model"]];
        NSMenuItem *mi = [[NSMenuItem alloc] initWithTitle:t action:nil keyEquivalent:@""];
        mi.enabled = NO;
        mi.attributedTitle = [[NSAttributedString alloc] initWithString:t attributes:@{NSFontAttributeName: [NSFont menuFontOfSize:11]}];
        [menu addItem:mi];
    }
    [menu addItem:[NSMenuItem separatorItem]];

    // --- Today ---
    if (today) {
        {
            NSString *t = [NSString stringWithFormat:@"💰 今日 Token: %@", [self formatNum:[today[@"total_tokens"] integerValue]]];
            NSMenuItem *mi = [[NSMenuItem alloc] initWithTitle:t action:nil keyEquivalent:@""];
            mi.enabled = NO; [menu addItem:mi];
        }
        {
            NSString *t = [NSString stringWithFormat:@"   %@ 个会话", today[@"thread_count"]];
            NSMenuItem *mi = [[NSMenuItem alloc] initWithTitle:t action:nil keyEquivalent:@""];
            mi.enabled = NO;
            mi.attributedTitle = [[NSAttributedString alloc] initWithString:t attributes:@{NSFontAttributeName: [NSFont menuFontOfSize:11]}];
            [menu addItem:mi];
        }
        NSDictionary *byModel = today[@"by_model"];
        if (byModel && byModel.count > 0) {
            for (NSString *model in [byModel keysSortedByValueUsingComparator:^NSComparisonResult(NSNumber *a, NSNumber *b) { return [b compare:a]; }]) {
                NSString *sm = model.length > 25 ? [[model substringToIndex:22] stringByAppendingString:@"..."] : model;
                NSString *t = [NSString stringWithFormat:@"   %@: %@", sm, [self formatNum:[byModel[model] integerValue]]];
                NSMenuItem *mi = [[NSMenuItem alloc] initWithTitle:t action:nil keyEquivalent:@""];
                mi.enabled = NO;
                mi.attributedTitle = [[NSAttributedString alloc] initWithString:t attributes:@{NSFontAttributeName: [NSFont menuFontOfSize:11]}];
                [menu addItem:mi];
            }
        }
    }
    [menu addItem:[NSMenuItem separatorItem]];

    // --- Cache Stats ---
    if (cache && [cache[@"total_input_tokens"] integerValue] > 0) {
        double hr = [cache[@"hit_rate_pct"] doubleValue];
        NSString *hrIcon = hr > 80 ? @"💚" : hr > 50 ? @"💛" : @"❤️";
        {
            NSString *t = [NSString stringWithFormat:@"%@ 缓存命中率: %.1f%%", hrIcon, hr];
            NSMenuItem *mi = [[NSMenuItem alloc] initWithTitle:t action:nil keyEquivalent:@""];
            mi.enabled = NO; [menu addItem:mi];
        }
        {
            NSString *t = [NSString stringWithFormat:@"   命中: %@ tokens", [self formatNum:[cache[@"cached_input_tokens"] integerValue]]];
            NSMenuItem *mi = [[NSMenuItem alloc] initWithTitle:t action:nil keyEquivalent:@""];
            mi.enabled = NO;
            mi.attributedTitle = [[NSAttributedString alloc] initWithString:t attributes:@{NSFontAttributeName: [NSFont menuFontOfSize:11]}];
            [menu addItem:mi];
        }
        if ([cache[@"non_cached_input_tokens"] integerValue] > 0) {
            NSString *t = [NSString stringWithFormat:@"   未命中: %@ tokens", [self formatNum:[cache[@"non_cached_input_tokens"] integerValue]]];
            NSMenuItem *mi = [[NSMenuItem alloc] initWithTitle:t action:nil keyEquivalent:@""];
            mi.enabled = NO;
            mi.attributedTitle = [[NSAttributedString alloc] initWithString:t attributes:@{NSFontAttributeName: [NSFont menuFontOfSize:11]}];
            [menu addItem:mi];
        }
        {
            NSString *t = [NSString stringWithFormat:@"   输出: %@ tokens", [self formatNum:[cache[@"output_tokens"] integerValue]]];
            NSMenuItem *mi = [[NSMenuItem alloc] initWithTitle:t action:nil keyEquivalent:@""];
            mi.enabled = NO;
            mi.attributedTitle = [[NSAttributedString alloc] initWithString:t attributes:@{NSFontAttributeName: [NSFont menuFontOfSize:11]}];
            [menu addItem:mi];
        }
    }

    [menu addItem:[NSMenuItem separatorItem]];
    [self addActionsToMenu:menu];
    return menu;
}

- (void)addActionsToMenu:(NSMenu *)menu {
    NSMenuItem *ri = [[NSMenuItem alloc] initWithTitle:@"🔄 立即刷新" action:@selector(refresh) keyEquivalent:@"r"];
    ri.target = self; [menu addItem:ri];
    NSMenuItem *di = [[NSMenuItem alloc] initWithTitle:@"📊 打开仪表盘" action:@selector(openDashboard) keyEquivalent:@"d"];
    di.target = self; [menu addItem:di];
    [menu addItem:[NSMenuItem separatorItem]];
    NSMenuItem *qi = [[NSMenuItem alloc] initWithTitle:@"退出 Token Monitor" action:@selector(quitApp) keyEquivalent:@"q"];
    qi.target = self; [menu addItem:qi];
}

- (void)rebuildMenu { self.statusItem.menu = [self buildMenu]; }
- (void)openDashboard { [[NSWorkspace sharedWorkspace] openURL:[NSURL URLWithString:@"http://localhost:9876"]]; }
- (void)quitApp { [self.pollTimer invalidate]; [[NSStatusBar systemStatusBar] removeStatusItem:self.statusItem]; [NSApp terminate:nil]; }
- (void)dealloc { [self.pollTimer invalidate]; }

@end

static AppDelegate *gDelegate;
int main() { NSApplication *app = [NSApplication sharedApplication]; gDelegate = [[AppDelegate alloc] init]; app.delegate = gDelegate; [app run]; return 0; }
