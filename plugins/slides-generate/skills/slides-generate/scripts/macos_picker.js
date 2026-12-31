// macOS JavaScript for Automation. Use AppKit directly, without scripting Finder or Chrome.
ObjC.import("AppKit");

function panelOrigin(screens, point, size) {
    for (var i = 0; i < screens.count; i++) {
        var screen = screens.objectAtIndex(i);
        var f = screen.frame;
        if (point.x < f.origin.x || point.x >= f.origin.x + f.size.width ||
            point.y < f.origin.y || point.y >= f.origin.y + f.size.height) continue;
        var area = screen.visibleFrame;
        return {
            x: area.origin.x + Math.max(0, (area.size.width - size.width) / 2),
            y: area.origin.y + Math.max(0, (area.size.height - size.height) / 2)
        };
    }
    return null;
}

function run(argv) {
    var app = $.NSApplication.sharedApplication;
    app.setActivationPolicy($.NSApplicationActivationPolicyAccessory);
    var panel = $.NSOpenPanel.openPanel;
    panel.message = "選擇簡報輸出資料夾";
    panel.prompt = "選擇資料夾";
    panel.canChooseFiles = false;
    panel.canChooseDirectories = true;
    panel.allowsMultipleSelection = false;
    if (argv.length) panel.directoryURL = $.NSURL.fileURLWithPath(argv[0]);
    // Placement is optional. Keep the native panel usable if display information is unavailable.
    try {
        var origin = panelOrigin($.NSScreen.screens, $.NSEvent.mouseLocation, panel.frame.size);
        if (origin) panel.setFrameOrigin($.NSMakePoint(origin.x, origin.y));
    } catch (_) {}
    app.activateIgnoringOtherApps(true);
    if (panel.runModal !== 1) return "";  // NSModalResponseOK
    return ObjC.unwrap(panel.URL.path);
}
