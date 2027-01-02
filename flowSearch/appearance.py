"""GTK styling from DMS Material colors. No UI service is needed for the fallback."""

from functools import lru_cache
import re

import dms_bridge
from nf_language import tr

# Simple 24px outline symbols with consistent stroke widths across GTK icon themes.
SYMBOLS = {
    "play": '<rect x="2" y="5" width="20" height="14" rx="4"/><path d="m10 9 5 3-5 3z"/>',
    "ai": '<path d="M10 4q1.5 8 8 9-6.5 1-8 9-1.5-8-8-9 6.5-1 8-9zM18 2v6m-3-3h6"/>',
    "pdf": '<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8zm0 0v6h6M8 17l4-7 4 7-8-2"/>',
    "sheet": '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M3 10h18M3 15h18M10 10v10"/>',
    "gear": '<circle cx="12" cy="12" r="3"/><path d="m10 2 4 0 .6 2.4 2 1.2 2.5-.6 2 3.4-1.8 1.8v3.6l1.8 1.8-2 3.4-2.5-.6-2 1.2L14 22h-4l-.6-2.4-2-1.2-2.5.6-2-3.4 1.8-1.8v-3.6L2.9 8.4l2-3.4 2.5.6 2-1.2z"/>',
    "search": '<circle cx="10.5" cy="10.5" r="7"/><path d="m16 16 5 5"/>',
    "all": '<rect x="3" y="3" width="7" height="7" rx="1.6"/><rect x="14" y="3" width="7" height="7" rx="1.6"/><rect x="3" y="14" width="7" height="7" rx="1.6"/><rect x="14" y="14" width="7" height="7" rx="1.6"/>',
    "app": '<path d="M8 3 3 8l5 5 5-5zm8 8-5 5 5 5 5-5zM15 4h5v5h-5zM4 15h5v5H4z"/>',
    "files": '<path d="M3 7V5a1 1 0 0 1 1-1h5l2.5 3H20a1 1 0 0 1 1 1v10a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7zm0 3h18"/>',
    "doc": '<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8zm0 0v6h6M8 12h8m-8 4h5"/>',
    "w": '<rect x="3" y="4" width="14" height="12" rx="2"/><path d="M7 8h6m8 1v9a2 2 0 0 1-2 2H8"/>',
    "web": '<circle cx="12" cy="12" r="9.5"/><ellipse cx="12" cy="12" rx="4" ry="9.5"/><path d="M3 12h18"/>',
    "clip": '<rect x="8" y="2" width="8" height="4" rx="1.5"/><path d="M7 4H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V6a2 2 0 0 0-2-2h-1M8 11h8m-8 4h6"/>',
    "emoji": '<circle cx="12" cy="12" r="9.5"/><path d="M8 14q4 5 8 0M9 9v.7M15 9v.7"/>',
    "settings": '<path d="M3 7h4m5 0h9M3 17h9m5 0h4"/><circle cx="9.5" cy="7" r="2.5"/><circle cx="14.5" cy="17" r="2.5"/>',
    "copy": '<rect x="4" y="2" width="16" height="20" rx="3"/><path d="M8 7h8m-8 5h1m3 0h.1m3 0h1M8 17h1m3 0h.1m3 0h1"/>',
    "fx": '<path d="M4 7h16l-4-4m4 14H4l4 4M4 7v3m16 7v-3"/>',
    "command": '<rect x="2" y="4" width="20" height="16" rx="3"/><path d="m6 9 3 3-3 3m6 0h5"/>',
    "picture": '<rect x="3" y="3" width="18" height="18" rx="3"/><circle cx="9" cy="9" r="1.6"/><path d="m4 18 5-5 3 3 4-5 5 5"/>',
    "close": '<path d="m6 6 12 12M6 18 18 6"/>',
    "code": '<path d="m8 7-5 5 5 5m8-10 5 5-5 5m-3-13-2 16"/>',
}
SCOPE = (
    ("all", tr("All")),
    ("app", tr("Apps")),
    ("files", tr("Files")),
    ("doc", tr("Contents")),
    ("w", tr("Windows")),
    ("web", tr("Web")),
    ("settings", tr("Settings")),
)
TYPES = {
    "app": ("app", tr("Apps")),
    "window": ("w", tr("Windows")),
    "tab": ("settings", tr("Settings")),
    "settings": ("settings", tr("Settings")),
    "settings_search": ("settings", tr("Settings")),
    "clip": ("clip", tr("Clipboard")),
    "clipboard": ("clip", tr("Clipboard")),
    "emoji": ("emoji", tr("Emoji")),
    "command": ("command", tr("Command")),
    "url": ("web", tr("Web")),
    "prefix": ("web", tr("Search engine")),
    "copy": ("copy", tr("Calculator")),
    "notice": ("settings", tr("Notice")),
}


def describe(row):
    kind = row["kind"]
    if kind == "setting":
        return "settings", tr("Settings")
    if kind in ("url", "prefix") and row.get("engine"):
        engine = row["engine"]
        if engine in ("gpt", "cl"):
            return "ai", tr("AI chat")
        return {"yt": "play", "gh": "code"}.get(engine, "web"), tr("Web")
    if kind == "local":
        if row["icon"] == "material:folder":
            return "files", tr("Folder")
        if row.get("snippet"):
            return "doc", tr("Contents")
        ext = row["name"].rsplit(".", 1)[-1].lower() if "." in row["name"] else ""
        if ext == "pdf":
            return "pdf", "PDF"
        if ext in ("csv", "xlsx", "xls", "ods"):
            return "sheet", ext.upper()
        if ext in ("png", "svg", "gif", "jpeg", "jpg", "webp"):
            return "picture", tr("Image")
        if ext in ("kdl", "py", "sh", "json", "js", "qml", "rs", "toml", "css", "html", "yaml"):
            return "code", ext.upper()
        return "doc", ext.upper() if re.fullmatch(r"[a-z0-9]{1,5}", ext) else tr("Files")
    if kind == "clip" and row.get("image"):
        return "picture", tr("Clipboard")
    if row.get("icon") == "material:currency_exchange":
        return "fx", tr("Exchange rate")
    return TYPES.get(kind, ("search", ""))


@lru_cache(maxsize=96)
def svg(name, color, size):
    body = SYMBOLS[name]
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{size * 2}" height="{size * 2}" '
        f'viewBox="0 0 24 24" fill="none" stroke="{color}" stroke-width="1.8" '
        f'stroke-linejoin="round" stroke-linecap="round">{body}</svg>'
    ).encode()


def mix(a, b, t):
    return "#" + "".join(
        f"{round(int(a[i : i + 2], 16) * (1 - t) + int(b[i : i + 2], 16) * t):02x}" for i in (1, 3, 5)
    )


def colors(prefs):
    mode, dms = dms_bridge.theme()
    light = mode == "light"
    base = dms.get(
        "surface_container_lowest" if light else "surface_container", "#faf9ff" if light else "#1c1d29"
    )
    ink = dms.get("on_surface", "#1e2030" if light else "#f2effc")
    accent = dms.get("primary", "#5543a1" if light else "#c3b2ff")
    tint = mix(base, accent, 0.04 if light else 0.065)
    auto = mix(tint, accent, 0.115 if light else 0.16)
    selected = prefs["selection"] if prefs["selection"] != "auto" else auto
    fg = prefs["foreground"]
    if fg == "auto":
        lum = sum(w * int(selected[i : i + 2], 16) for i, w in [(1, 0.299), (3, 0.587), (5, 0.114)])
        fg = ink if selected == auto else "#141622" if lum > 151 else "#ffffff"
    return dict(
        base=base,
        tint=tint,
        ink=ink,
        accent=accent,
        muted=mix(ink, tint, 0.29),
        faint=mix(ink, tint, 0.43),
        line=mix(ink, tint, 0.86),
        hover=mix(tint, ink, 0.065),
        chip=mix(tint, accent, 0.145),
        selected=selected,
        fg=fg,
        glow=mix(tint, accent, 0.065),
        border=mix(tint, ink, 0.195),
        key=mix(tint, ink, 0.075),
        shade="0.10" if light else "0.17",
        dark=not light,
    )


def panel_size(prefs, width, height):
    # Sizes use GTK logical pixels on the monitor under the pointer.
    width = min(prefs["width"], max(240, width - 36))
    top = max(14, int(height * 0.185))
    return width, top, max(1, height - top - 20)


def stylesheet(c):
    return (
        """
window {background: transparent; color: %(ink)s;}
#veil {background: rgba(7,8,15,%(shade)s);}
#panel {background: linear-gradient(160deg, %(glow)s 0%%, %(tint)s 42%%, %(base)s 100%%);
        border-radius: 25px; border: 1px solid %(border)s; padding: 0;
        box-shadow: 0 18px 48px rgba(6,7,19,.32), 0 3px 10px rgba(6,7,19,.15);}
#header {padding: 13px 18px 8px 23px;}
#query {color: %(ink)s; font-size: 21px; font-weight: 500; min-height: 42px; padding: 0;}
#query, #query text, #query:focus-within, #query text:focus {background:none;border:none;outline:none;box-shadow:none;}
#query placeholder {color: %(muted)s; opacity:1;}
#query selection {background:%(accent)s; color:%(base)s;}
button, button:focus, button:checked {background:none; border:0; outline:none; box-shadow:none; text-shadow:none;
  padding:0; min-height:0; min-width:0; color:%(muted)s; border-radius:12px;}
#header button {padding:8px;}
#header button:hover, #scopes button:hover {background:%(hover)s;}
#header button.active, #scopes button.active {background:%(chip)s; color:%(accent)s;}
#scopes {padding: 1px 17px 13px;}
#scopes button {padding:7px 12px; border-radius:14px; font-size:13px; font-weight:500;}
#scopes button.active {font-weight:700;}
popover > contents, popover > arrow {background:%(tint)s; color:%(ink)s; border-color:%(border)s;}
popover > contents {border-radius:18px; padding:8px;}
popover label, popover button {color:%(ink)s;}
popover entry, popover entry text {background:%(base)s; color:%(ink)s;}
separator {background:%(line)s; min-height:1px;}
#header separator {min-width:1px; margin:8px 3px;}
list, list:focus {background:none; outline:none; padding:0;}
#results {margin:9px 10px 9px;}
row {border-radius:15px; padding:9px 14px; margin:1px 0; color:%(ink)s; outline:none;}
row:hover {background:%(hover)s;}
row:selected, row:selected:hover {background:%(selected)s; color:%(fg)s;}
row label {color:inherit;}
row .name {font-size:16px; font-weight:600;}
row .sub {font-size:13px; color:%(muted)s;}
row .kind {font-size:12px; color:%(faint)s;}
row:selected .kind, row:selected .sub {color:alpha(%(fg)s,.80);}
row .value {font-size:22px; font-weight:600;}
.tile {border-radius:11px; min-width:38px; min-height:38px;}
#footer {padding: 12px 23px 14px; font-size:12px; color:%(muted)s;}
.keycap {background:%(key)s; padding:2px 6px; min-width:10px; border-radius:6px; font-size:12px;}
#message {padding:23px 20px; color:%(muted)s;}
#footer .count {color:%(faint)s;}
#panel.dense {border-radius:19px;}
.dense #header {padding:9px 13px 4px 17px;}
.dense #header button {padding:6px;}
.dense #query {font-size:18px; min-height:36px;}
.dense #scopes {padding:0 12px 9px;}
.dense #scopes button {padding:5px 4px; border-radius:11px;}
.dense #results {margin:6px 7px;}
.dense row {border-radius:12px; padding:6px 10px;}
.dense row .name {font-size:15px;}
.dense row .sub {font-size:12px;}
.dense .tile {min-width:32px; min-height:32px; border-radius:9px;}
.dense #footer {padding:8px 16px 10px;}
.dense .keycap {padding:1px 5px;}
"""
        % c
    )
