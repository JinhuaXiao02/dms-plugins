.pragma library

// Central place for everything meant to be tuned. Nothing here touches the system.

var pluginId = "displayOutput";

var ui = {
    popoutWidth: 420,
    // Width of the "Save changes?" dialog.
    confirmWidth: 400,
    // The list grows with the number of monitors and only scrolls past this height.
    maxListHeight: 640,
    // Space kept free for the bar, header and preset bar when the list grows to
    // the screen height.
    screenReserve: 300,
    // Width of the label column inside a card ("Mode", "Scale", ...).
    labelWidth: 84,
    rowHeight: 36,
    // Share of the mode row given to the resolution dropdown (the rest is refresh rate).
    resolutionShare: 0.58,
    // Rows of a monitor card, top to bottom. Remove or reorder entries to customise.
    // Known rows: mode, scale, rotation, mirror, brightness, contrast.
    cardRows: ["mode", "scale", "rotation", "mirror", "brightness", "contrast"],
    // Sections above the monitor cards: quick layouts and drag-to-arrange
    // (with Identify). Set to false for a cards-only popout.
    showPresets: true,
    showArrangement: true,
    // Height of the drag-to-arrange canvas.
    arrangementHeight: 132,
    // Quick layout buttons at the top of the popout, in order.
    presets: ["internal", "extend", "mirror", "external"]
};

var scale = {
    min: 0.5,
    max: 3.0,
    step: 0.25
};

var timing = {
    // Wait after a change before re-reading outputs, so the compositor has applied it.
    refreshDelayMs: 500,
    // After a hotplug, wait for the output to settle (and for DMS to apply its profile).
    hotplugDelayMs: 1200,
    // A freshly plugged monitor needs a moment before it answers DDC/CI.
    ddcRescanDelayMs: 3000,
    // While the popout is open, re-read outputs this often to stay in sync.
    openPollMs: 3000,
    // Slider moves are coalesced; only the last value inside this window is sent.
    ddcDebounceMs: 250,
    // "Save changes?" countdown before reverting.
    confirmSeconds: 15,
    // How long the Identify overlay stays up.
    identifyMs: 3000,
    // After the setup becomes normal again, wait this long before moving
    // workspaces home (outputs and DMS profiles settle first).
    workspaceRestoreDelayMs: 900,
    // After turning an output on, check the kernel lit it (see checkSignal).
    signalCheckDelayMs: 1500,
    signalRetries: 2,
    // Longest wait for a newly enabled output before turning others off.
    waitLitMs: 9000,
    // Re-send the rules of an output that has not lit up after this long.
    waitLitKickMs: 2500,
    // DMS's automatic display profile selection stays held this long after a
    // change (it reacts to the new set of outputs with a delay).
    dmsHoldMs: 2500,
    // A newly lit output must stay lit this long before others turn off.
    litStableMs: 1200,
    // Change guard: re-apply a change undone within this window (see guardCheck).
    guardMs: 8000,
    guardDelayMs: 3000,
    guardRetries: 2,
    // Changes without a "Save changes?" dialog are saved to DMS after this.
    autoSaveDelayMs: 1500,
    ddcDetectTimeoutMs: 20000
};

// Notifications shown by the plugin (its own cards, not DMS toasts).
var notice = {
    width: 360,
    timeoutMs: 4500,
    errorTimeoutMs: 7000,
    // Older cards are dropped once this many are on screen.
    maxVisible: 3
};

var fallback = {
    enabledByDefault: true,
    // Prefer the laptop panel when turning a display back on.
    preferInternal: true
};

var internalPrefixes = ["eDP", "LVDS", "DSI"];

function isInternal(name) {
    for (var i = 0; i < internalPrefixes.length; i++)
        if (name.indexOf(internalPrefixes[i]) === 0)
            return true;
    return false;
}

var compositorNames = {
    hyprland: "Hyprland",
    niri: "niri"
};

// All user-facing text.
function labels(i18n) {
    return {
        title: i18n.trFor("displayOutput", "Display Output"),
        unsupported: i18n.trFor("displayOutput", "Unsupported compositor"),
        connected: function (n) {
            return n === 1 ? i18n.trFor("displayOutput", "1 display connected") : n + i18n.trFor("displayOutput", " displays connected");
        },
        noDisplays: i18n.trFor("displayOutput", "No displays found"),
        off: i18n.trFor("displayOutput", "Off"),
        builtIn: i18n.trFor("displayOutput", "Built-in display"),
        rows: {
            mode: i18n.trFor("displayOutput", "Resolution"),
            scale: i18n.trFor("displayOutput", "Scale"),
            rotation: i18n.trFor("displayOutput", "Rotation"),
            mirror: i18n.trFor("displayOutput", "Mirror"),
            brightness: i18n.trFor("displayOutput", "Brightness"),
            contrast: i18n.trFor("displayOutput", "Contrast")
        },
        rotations: [i18n.trFor("displayOutput", "Normal"), "90°", "180°", "270°", i18n.trFor("displayOutput", "Flipped"), i18n.trFor("displayOutput", "Flipped 90°"), i18n.trFor("displayOutput", "Flipped 180°"), i18n.trFor("displayOutput", "Flipped 270°")],
        presets: {
            internal: { label: i18n.trFor("displayOutput", "Built-in"), icon: "laptop" },
            extend: { label: i18n.trFor("displayOutput", "Extend"), icon: "splitscreen_right" },
            mirror: { label: i18n.trFor("displayOutput", "Mirror"), icon: "screen_share" },
            external: { label: i18n.trFor("displayOutput", "External"), icon: "monitor" }
        },
        arrangement: i18n.trFor("displayOutput", "Arrangement"),
        arrangementHint: i18n.trFor("displayOutput", "Drag to arrange"),
        identify: i18n.trFor("displayOutput", "Identify"),
        confirm: {
            title: i18n.trFor("displayOutput", "Keep these display settings?"),
            body: function (s) {
                return s + i18n.trFor("displayOutput", " s until revert");
            },
            keep: i18n.trFor("displayOutput", "Keep"),
            revert: i18n.trFor("displayOutput", "Revert")
        },
        mirrorNone: i18n.trFor("displayOutput", "Disabled"),
        mirroring: function (src) {
            return i18n.trFor("displayOutput", "Mirroring ") + src;
        },
        refresh: i18n.trFor("displayOutput", "Refresh"),
        close: i18n.trFor("displayOutput", "Disabled"),
        settings: i18n.trFor("displayOutput", "Settings"),
        cannotDisableLast: i18n.trFor("displayOutput", "Keep at least one display on"),
        // Notification titles; bodies are built from the monitor involved.
        notice: {
            connected: i18n.trFor("displayOutput", "Display connected"),
            disconnected: i18n.trFor("displayOutput", "Display disconnected"),
            blocked: i18n.trFor("displayOutput", "Changes not applied"),
            rejected: i18n.trFor("displayOutput", "Compositor rejected the change"),
            fallback: i18n.trFor("displayOutput", "All displays are off"),
            fallbackBody: function (label) {
                return label + i18n.trFor("displayOutput", " was turned back on");
            },
            wlMirrorMissing: i18n.trFor("displayOutput", "wl-mirror is missing"),
            wlMirrorMissingBody: i18n.trFor("displayOutput", "Install wl-mirror to mirror displays on Niri"),
            presetApplied: function (label) {
                return label;
            },
            reverted: i18n.trFor("displayOutput", "Display settings restored"),
            kept: i18n.trFor("displayOutput", "Display settings saved"),
            workspacesRestored: i18n.trFor("displayOutput", "Workspaces restored"),
            workspacesRestoredBody: function (n) {
                return n === 1 ? i18n.trFor("displayOutput", "1 workspace returned to its original display") : n + i18n.trFor("displayOutput", " workspaces returned to their original displays");
            },
            workspacesMoved: i18n.trFor("displayOutput", "Workspaces moved"),
            workspacesMovedBody: function (n, to) {
                return (n === 1 ? i18n.trFor("displayOutput", "1 workspace") : n + i18n.trFor("displayOutput", " workspaces")) + i18n.trFor("displayOutput", " moved to ") + to;
            },
            noSignal: function (names) {
                return names + i18n.trFor("displayOutput", " has no signal");
            },
            noSignalBody: i18n.trFor("displayOutput", "Turn the display off and on again"),
            mirrorStopped: i18n.trFor("displayOutput", "Mirroring stopped"),
            saved: i18n.trFor("displayOutput", "Display profile saved"),
            savedBody: i18n.trFor("displayOutput", "This profile will apply when these displays reconnect"),
            saveFailed: i18n.trFor("displayOutput", "Could not save display settings"),
            readOnly: i18n.trFor("displayOutput", "DMS display settings are read-only with Hyprland configuration files"),
            mirrorStoppedBody: function (target) {
                return i18n.trFor("displayOutput", "Display ") + target + i18n.trFor("displayOutput", " stopped mirroring");
            }
        }
    };
}
