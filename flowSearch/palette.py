"""Single-box ranking and actions for the standalone NiriFlow launcher."""

import hashlib
import ipaddress
import json
import math
import os
from pathlib import Path
import re
import shlex
import shutil
import tempfile
import time
from urllib.parse import urlsplit

import dms_bridge
import documents as docs
import quick
import search
from nf_language import tr

# DMS settings tab IDs, searchable in Chinese and English.
TABS = {
    "plugin:flowSearch": "搜索设置 搜索目录 NiriFlow search",
    "personalization": "个性化 外观",
    "theme": "主题 深色 配色",
    "theme_icons": "图标",
    "theme_cursor": "光标 指针",
    "theme_fonts": "字体",
    "wallpaper_folders": "壁纸文件夹 背景",
    "dankbar": "状态栏 顶栏",
    "dock": "程序坞",
    "launcher": "启动器",
    "notifications": "通知 勿扰",
    "audio": "声音 音量 麦克风 sound",
    "displays": "显示器 屏幕 分辨率",
    "keybinds": "快捷键 按键",
    "keyboard": "键盘",
    "fcitx5": "输入法 拼音",
    "mouse_touchpad": "鼠标 触摸板",
    "power_battery": "电源 电池 休眠",
    "network": "网络",
    "network_wifi": "无线网络 wifi",
    "network_vpn": "虚拟专用网络 VPN",
    "lock_screen": "锁屏",
    "greeter": "登录界面",
    "default_apps": "默认应用",
    "autostart": "开机启动 自启动",
    "window_rules": "窗口规则",
    "date_time": "日期 时间",
    "locale": "语言 地区",
    "clipboard": "剪贴板",
    "screenshot": "截图",
    "printers": "打印机",
    "plugins": "插件",
    "updater": "更新",
    "about": "关于",
}
TAB_LABELS = {
    "plugin:flowSearch": "Search",
    "personalization": "Personalization",
    "theme": "Theme",
    "theme_icons": "Icons",
    "theme_cursor": "Cursor",
    "theme_fonts": "Fonts",
    "wallpaper_folders": "Wallpapers",
    "dankbar": "Top bar",
    "dock": "Dock",
    "launcher": "Launcher",
    "notifications": "Notifications",
    "audio": "Audio",
    "displays": "Displays",
    "keybinds": "Shortcuts",
    "keyboard": "Keyboard",
    "fcitx5": "Input method",
    "mouse_touchpad": "Mouse and touchpad",
    "power_battery": "Power and battery",
    "network": "Network",
    "network_wifi": "Wi-Fi",
    "network_vpn": "VPN",
    "lock_screen": "Lock screen",
    "greeter": "Greeter",
    "default_apps": "Default apps",
    "autostart": "Autostart",
    "window_rules": "Window rules",
    "date_time": "Date and time",
    "locale": "Language and region",
    "clipboard": "Clipboard",
    "screenshot": "Screenshots",
    "printers": "Printers",
    "plugins": "Plugins",
    "updater": "Updates",
    "about": "About"
}
SUFFIXES = set(
    "com org net cn edu gov io dev app ai me co xyz top ms site cc cloud tech info"
    " blog de uk jp us ca ru tw hk au nz it tv space rs website online".split()
)


def address(text):
    if re.search(r"[\s\\\x00-\x1f]", text):
        return
    explicit = "://" in text
    try:
        parts = urlsplit(text if explicit else "//" + text)
        host = parts.hostname
        if (
            not host
            or parts.username is not None
            or (explicit and parts.scheme not in ("https", "http"))
        ):
            return
        if parts.port == 0:
            return
        try:
            ipaddress.ip_address(host)
            local = True
        except ValueError:
            local = host == "localhost"
            if not re.fullmatch(r"[\w-]+(?:\.[\w-]+)*", host):
                return
            if not explicit and not local and ("." not in host or host.split(".")[-1] not in SUFFIXES):
                return
    except ValueError:
        return
    return text if explicit else ("http://" if local else "https://") + text


def command_args(text):
    # Only execute a named program on PATH. No implicit shell expansion.
    try:
        args = shlex.split(text)
    except ValueError:
        return
    if not args or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._+@-]*", args[0]):
        return
    exe = shutil.which(args[0])
    if exe and os.path.isabs(exe):
        return [exe, *args[1:]]


def terminal_args(args):
    session = Path(os.getenv("XDG_STATE_HOME", Path.home() / ".local/state")) / "dms/session.json"
    try:
        terminal = json.loads(session.read_text()).get("terminalOverride")
    except (OSError, ValueError, AttributeError):
        terminal = None
    for name, options in [
        (terminal, None),
        ("kitty", None),
        ("ghostty", None),
        ("xdg-terminal-exec", []),
    ]:
        if name in ("kitty", "ghostty", "xdg-terminal-exec") and shutil.which(name):
            prefix = {"kitty": ["--hold"], "ghostty": ["--wait-after-command=true", "-e"]}
            return [name, *(options or prefix.get(name, [])), *args]
    raise ValueError(tr("No terminal available"))


def usage_key(row):
    return hashlib.sha256(row["id"].encode()).hexdigest()


def history():
    try:
        data = json.loads((docs.CACHE / "usage.json").read_text())
        return {k: v for k, v in data.items() if type(v) in (float, int) and 0 < v < 1e14}
    except (ValueError, OSError, AttributeError):
        return {}


def record(row):
    if row["kind"] not in ("app", "local"):
        return
    with docs.locked("usage.lock"):
        data = history()
        key = usage_key(row)
        now = time.time()
        # Exponentially decayed counts, represented as a single timestamp per item.
        data[key] = now + 604800 * math.log2(1 + weight(data, key))
        newest = dict(sorted(data.items(), key=lambda kv: -kv[1])[:500])
        with tempfile.NamedTemporaryFile(mode="w", dir=docs.CACHE, delete=False) as stream:
            json.dump(newest, stream)
        os.replace(stream.name, docs.CACHE / "usage.json")


def weight(data, key):
    if key not in data:
        return 0
    return 2 ** min(10, (data[key] - time.time()) / 604800)


def rank(rows, data):
    return sorted(
        rows,
        key=lambda row: -min(12, 4 * math.log2(1 + weight(data, usage_key(row)))) - row.get("score", 0),
    )


ENGINE_NAMES = {
    "gpt": "ChatGPT",
    "cl": "Claude",
    "yt": "YouTube",
    "gh": "GitHub",
    "web": tr("Default search"),
    "bd": tr("Baidu"),
    "g": "Google",
    "wiki": tr("Wikipedia"),
}


def clip_results(text):
    items = dms_bridge.clipboard(text)
    if items is None:
        return [search.item(tr("Open DMS clipboard"), tr("Clipboard service did not respond"), "content_paste", "clipboard", "")]
    return items


def settings_results(text):
    if text:
        rows = dms_bridge.settings(text)
        if rows is not None:
            return rows
    return [search.item(tr("Search DMS settings"), text or tr("Open settings search"), "settings", "settings_search", text)]


def results(text, index, scope="all"):
    text = text.strip()[:400]
    if scope == "clip":
        return clip_results(text)
    cfg = docs.config()
    if scope == "settings":
        return settings_results(text)
    if scope == "web":
        return [
            dict(
                search.item(
                    ENGINE_NAMES.get(alias, alias)
                    if template == docs.DEFAULT_ENGINES.get(alias)
                    else alias,
                    urlsplit(template).hostname + " · " + alias,
                    "public",
                    "url" if text else "prefix",
                    quick.url(template, text) if text else alias,
                ),
                engine=alias,
            )
            for alias, template in sorted(cfg["engines"].items(), key=lambda pair: pair[0] != "web")
        ]
    if scope != "all":
        if not text and scope != "w":
            return []
        return rank(search.scoped(text, scope, index, cfg), history())
    first, _, rest = text.partition(" ")
    if (
        first.lower() in ("cb", "clip", "剪贴板")
        and first.lower() not in cfg["engines"]
        and (rest or first == "剪贴板")
    ):
        return clip_results(rest.strip())
    if text.casefold() in ("emoji", "表情", "表情符号"):
        return [search.item(tr("Choose an emoji"), tr("Open emoji picker"), "mood", "emoji", "")]
    if first == "?":
        return settings_results(rest)
    return mixed(text, index, cfg)


def mixed(text, index, cfg):
    text = text.strip()[:400]
    if not text:
        return []
    prefs = cfg["launcher"]
    rows = search.query(text, index, standalone=True)
    usage = history()
    head, _, tail = text.partition(" ")
    if (tail and head.casefold() in search.MODES) or text.casefold() == "win" or text.startswith("="):
        return rank(rows, usage)
    if rows and rows[0]["kind"] in ("copy", "url", "notice", "settings"):
        return rows
    direct = address(text)
    output = []
    if direct:
        output.append(search.item(direct, tr("Open in browser"), "public", "url", direct))
    for kind, count in (("app", prefs["apps"]), ("window", 3)):
        output.extend(rank([r for r in rows if r["kind"] == kind], usage)[:count])
    tokens = text.casefold().split()
    for tab, keywords in TABS.items():
        label = tr(TAB_LABELS[tab])
        if all(t in (tab + " " + keywords + " " + TAB_LABELS[tab]).casefold() for t in tokens):
            output.append(search.item(label, tr("DMS system settings"), "settings", "tab", tab))
            break
    files = [r for r in rows if r["kind"] == "local"]
    output.extend(rank(files, usage)[: prefs["files"]])
    if prefs["commands"] and command_args(text):
        output.append(
            search.item(
                text, tr("Command · Enter to run in background · Ctrl+Enter for terminal"), "terminal", "command", text
            )
        )
    if (
        not direct
        and "web" in cfg["engines"]
        and "/" not in text
        and not text.startswith((".", "~"))
        and not any(r["kind"] == "command" for r in output)
    ):
        template = cfg["engines"]["web"]
        output.append(
            search.item(
                tr("Search for “{0}”").format(text),
                tr("Web · ") + urlsplit(template).hostname,
                "public",
                "url",
                quick.url(template, text),
            )
        )
    return output
