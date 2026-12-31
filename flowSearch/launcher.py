"""NiriFlow single-box search. One short-lived layer surface per Wayland session."""

from pathlib import Path
import os
import re
import subprocess
import sys
import threading
from urllib.parse import urlsplit

# GTK may load libwayland before PyGObject resolves the layer-shell namespace.
# Preload it only in this interpreter, never in programs started from search.
if __name__ == "__main__":
    lib = "libgtk4-layer-shell.so.0"
    if os.environ.get("LD_PRELOAD") != lib:
        os.execve(sys.executable, [sys.executable, "-IB", __file__], dict(os.environ, LD_PRELOAD=lib))
    del os.environ["LD_PRELOAD"]
    os.environ["GDK_BACKEND"] = "wayland"

sys.path.insert(0, str(Path(__file__).resolve().parent))
import documents as docs
import palette
import search
import gi

gi.require_version("Gtk4LayerShell", "1.0")
# Load layer shell before GTK/Wayland so its hooks apply to this process only.
from gi.repository import Gtk4LayerShell as Layer

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
from gi.repository import Gtk, Gdk, GLib, Gio, Pango

try:
    from gi.repository import GioUnix
except ImportError:
    GioUnix = Gio


CSS = """
window {background: transparent; color: #ebedf7;}
#panel {background: #20212b; border-radius: 22px; border: 1px solid #525463;
        box-shadow: 0 10px 36px alpha(black,0.42); padding: 8px;}
#query {background: none; color: #f5f5fc; border: none; box-shadow: none;
        font-size: 21px; padding: 8px 0; outline: none; min-height: 38px;}
#query text, #query text:focus {background: transparent; outline: none; box-shadow: none;}
#query placeholder {color: #a7a8b8;}
#header {padding: 0 12px;}
#header image {color: #c3c6e5;}
#header button {background: transparent; border: 0; box-shadow: none; padding: 6px;}
#header button:hover {background: #373948;}
list {background: transparent;}
row {padding: 8px 14px; border-radius: 13px; color: #eeeff8;}
row:hover {background: #343644;}
row:selected, row:selected:hover {background: @selected; color: @selected_fg;}
row .title {font-weight: 600; font-size: 15px;}
row .note {font-size: 12px; opacity: 0.80;}
#hint {color: #c0c2d2; font-size: 12px; padding: 9px 13px 4px 13px;}
separator {background: #3b3c49; margin: 2px 8px 6px;}
"""
ICONS = {
    "app": "application-x-executable",
    "window": "focus-windows-symbolic",
    "tab": "preferences-system-symbolic",
    "settings": "preferences-system-symbolic",
    "copy": "accessories-calculator",
    "command": "utilities-terminal",
    "url": "web-browser",
}


def spawn(args, **kw):
    return subprocess.Popen(args, cwd=Path.home(), start_new_session=True, **kw)


def desktop(row):
    return GioUnix.DesktopAppInfo.new(row["target"] + ".desktop")


def file_action(row, action):
    uri = row["target"]
    path = Path(row["path"])
    if not path.exists() or path.resolve() != path or path.as_uri() != uri:
        raise ValueError("文件已移动，请刷新索引")
    if action == "copy":
        subprocess.run(
            ["wl-copy", "--type", "text/uri-list"], input=(uri + "\r\n").encode(), check=True, timeout=3
        )
    elif action == "path":
        spawn(["wl-copy", "--", str(path)])
    elif action in ("parent", "properties"):
        method = "ShowItems" if action == "parent" else "ShowItemProperties"
        try:
            Gio.bus_get_sync(Gio.BusType.SESSION, None).call_sync(
                "org.freedesktop.FileManager1",
                "/org/freedesktop/FileManager1",
                "org.freedesktop.FileManager1",
                method,
                GLib.Variant("(ass)", ([uri], "")),
                None,
                Gio.DBusCallFlags.NONE,
                2000,
                None,
            )
        except GLib.Error:
            if action == "parent":
                spawn(["gio", "open", path.parent.as_uri()])
            else:
                raise ValueError("当前文件管理器不支持显示属性")
    else:
        spawn(["gio", "open", uri])


def activate(row, action):
    kind, target = row["kind"], row["target"]
    if kind == "local":
        file_action(row, action)
    elif kind == "app":
        info = desktop(row)
        if not info or not info.launch([], None):
            raise ValueError("应用启动失败")
    elif kind == "copy":
        spawn(["wl-copy", "--", target])
    elif kind == "window" and target.isdigit():
        spawn(["niri", "msg", "action", "focus-window", "--id", target])
    elif kind in ("settings", "tab"):
        spawn(["dms", "ipc", "call", "settings", "openWith", target or "plugin:flowSearch"])
    elif kind == "url" and urlsplit(target).scheme in ("http", "https"):
        spawn(["gio", "open", target])
    elif kind == "command":
        args = palette.command_args(target)
        if not args or not docs.config()["launcher"]["commands"]:
            raise ValueError("无法运行该命令")
        spawn(
            palette.terminal_args(args) if action == "terminal" else args,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    else:
        raise ValueError("无法执行该操作")
    try:
        palette.record(row)
    except OSError:
        pass


def label(text, style):
    view = Gtk.Label(label=text, xalign=0, ellipsize=Pango.EllipsizeMode.END, hexpand=True)
    view.add_css_class(style)
    view.set_max_width_chars(1)
    return view


class Launcher(Gtk.Application):
    def __init__(self):
        suffix = re.sub("[^A-Za-z0-9_]", "_", os.environ.get("WAYLAND_DISPLAY", "default"))
        super().__init__(application_id="io.github.niriflow.Search.s" + suffix)
        self.window = None
        self.generation = 0
        self.pending = threading.Event()
        self.current = ""
        self.rows = []
        self.ready = False

    def do_activate(self):
        if self.window:
            self.quit()
            return
        prefs = docs.config()["launcher"]
        display = Gdk.Display.get_default()
        os.environ.pop("GDK_BACKEND", None)
        if not Layer.is_supported():
            print("NiriFlow 搜索需要 Wayland 浮层支持", file=sys.stderr)
            self.quit()
            return
        provider = Gtk.CssProvider()
        css = CSS.replace("@selected_fg", prefs["foreground"]).replace("@selected", prefs["selection"])
        provider.load_from_data(css.encode())
        Gtk.StyleContext.add_provider_for_display(
            display, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
        )
        win = self.window = Gtk.ApplicationWindow(
            application=self, decorated=False, title="NiriFlow 搜索"
        )
        Layer.init_for_window(win)
        Layer.set_namespace(win, "niriflow-search")
        Layer.set_layer(win, Layer.Layer.OVERLAY)
        Layer.set_keyboard_mode(win, Layer.KeyboardMode.EXCLUSIVE)
        Layer.set_exclusive_zone(win, -1)
        for edge in (Layer.Edge.LEFT, Layer.Edge.TOP, Layer.Edge.RIGHT, Layer.Edge.BOTTOM):
            Layer.set_anchor(win, edge, True)
        surface = Gtk.Overlay()
        backdrop = Gtk.Box()
        click = Gtk.GestureClick()
        click.connect("pressed", lambda *_: self.quit())
        backdrop.add_controller(click)
        surface.set_child(backdrop)
        win.set_child(surface)
        panel = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL, halign=Gtk.Align.CENTER, valign=Gtk.Align.START
        )
        panel.set_name("panel")
        surface.add_overlay(panel)
        bar = Gtk.Box(spacing=12)
        bar.set_name("header")
        if prefs["iconSize"]:
            bar.append(Gtk.Image(icon_name="system-search-symbolic", pixel_size=prefs["iconSize"]))
        self.entry = Gtk.Entry(
            placeholder_text=prefs["placeholder"], hexpand=True, max_length=400, has_frame=False
        )
        self.entry.set_name("query")
        self.entry.connect("changed", self.changed)
        self.entry.connect("activate", lambda *_: self.choose())
        bar.append(self.entry)
        settings = Gtk.Button(
            icon_name="emblem-system-symbolic", tooltip_text="搜索设置与目录", valign=Gtk.Align.CENTER
        )
        settings.connect("clicked", lambda *_: self.settings())
        bar.append(settings)
        panel.append(bar)
        self.rule = Gtk.Separator()
        panel.append(self.rule)
        self.list = Gtk.ListBox(selection_mode=Gtk.SelectionMode.SINGLE, activate_on_single_click=True)
        self.list.connect("row-activated", lambda _, row: self.choose(index=row.get_index()))
        self.list.connect("row-selected", self.hint)
        self.scroll = Gtk.ScrolledWindow(
            propagate_natural_height=True, hscrollbar_policy=Gtk.PolicyType.NEVER
        )
        self.scroll.set_child(self.list)
        panel.append(self.scroll)
        self.status = label("", "note")
        self.status.set_name("hint")
        panel.append(self.status)
        self.render(0, [])

        def resize(*_):
            w, h = surface.get_width(), surface.get_height()
            if w and h:
                panel.set_size_request(min(704, max(200, w - 40)), -1)
                panel.set_margin_top(max(14, int(h * 0.17)))
                self.scroll.set_max_content_height(max(80, min(474, int(h * 0.8) - 125)))

        # A layer has its actual monitor size only once the compositor configures it.
        def mapped(*_):
            def adjust(widget, clock):
                if not widget.get_width():
                    return True
                resize()
                return False

            surface.add_tick_callback(adjust)

        surface.connect("map", mapped)
        keys = Gtk.EventControllerKey()
        keys.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
        keys.connect("key-pressed", self.key)
        win.add_controller(keys)
        win.present()
        self.entry.grab_focus()
        threading.Thread(target=self.worker, daemon=True).start()

    def settings(self):
        spawn(["dms", "ipc", "call", "settings", "openWith", "plugin:flowSearch"])
        self.quit()

    def changed(self, entry):
        self.generation += 1
        self.ready = False
        self.current = entry.get_text().strip()
        if not self.current:
            self.render(self.generation, [])
            return
        GLib.timeout_add(48, self.request, self.generation)

    def request(self, gen):
        if gen == self.generation:
            self.pending.set()
        return False

    def worker(self):
        index = search.app_index()
        try:
            docs.schedule()
        except OSError:
            pass
        while self.pending.wait():
            self.pending.clear()
            gen = self.generation
            try:
                result = palette.results(self.current, index)
                GLib.idle_add(self.render, gen, result)
            except (OSError, ValueError, docs.sqlite3.Error):
                GLib.idle_add(self.render, gen, [], "暂时无法搜索，请检查配置或更新索引")

    def render(self, gen, items, message=""):
        if gen != self.generation:
            return False
        while self.list.get_first_child():
            self.list.remove(self.list.get_first_child())
        self.rows = items
        self.scroll.set_visible(bool(items))
        self.rule.set_visible(bool(self.current))
        self.status.set_visible(bool(self.current))
        self.status.set_text(message or "未找到结果")
        for row in items:
            line = Gtk.Box(spacing=14)
            kind = row["kind"]
            icon = Gtk.Image(
                icon_name=ICONS.get(
                    kind, "folder" if row["icon"] == "material:folder" else "text-x-generic"
                ),
                pixel_size=31,
            )
            if kind == "app":
                app = desktop(row)
                if app and app.get_icon():
                    icon.set_from_gicon(app.get_icon())
            if kind == "local" and row["icon"] != "material:folder":
                mime, _ = Gio.content_type_guess(row["name"], None)
                icon.set_from_gicon(Gio.content_type_get_icon(mime))
            line.append(icon)
            info = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
            info.append(label(row["name"], "title"))
            comment = row["comment"]
            if kind == "local":
                comment = comment.replace(" · " + str(Path.home()) + "/", " · ~/")
            info.append(label(comment, "note"))
            line.append(info)
            self.list.append(line)
        self.ready = True
        if items:
            self.list.select_row(self.list.get_row_at_index(0))
            self.scroll.get_vadjustment().set_value(0)
        return False

    def hint(self, _, row):
        if not row or row.get_index() >= len(self.rows):
            return
        kind = self.rows[row.get_index()]["kind"]
        self.status.set_text(
            {
                "local": "↵ 打开     Ctrl+↵ 所在目录     Alt+↵ 属性     Ctrl+C 复制     Ctrl+Shift+C 复制路径",
                "command": "↵ 后台运行     Ctrl+↵ 在终端运行",
                "copy": "↵ 复制结果",
            }.get(kind, "↑ ↓ 选择     ↵ 打开     Esc 关闭")
        )

    def choose(self, action="open", index=None):
        selected = self.list.get_selected_row()
        if not self.ready or (index is None and not selected):
            return
        row = self.rows[index if index is not None else selected.get_index()]
        if row["kind"] == "command" and action == "open" and not self.confirmed():
            return
        try:
            activate(row, action)
        except (OSError, ValueError, GLib.Error, subprocess.SubprocessError) as error:
            self.status.set_text("操作失败 · " + str(error))
            return
        self.quit()

    def confirmed(self):
        if getattr(self, "confirmed_gen", None) == self.generation:
            return True
        self.confirmed_gen = self.generation
        self.status.set_text("再按一次 Enter 确认后台运行，或按 Esc 取消")
        return False

    def key(self, _, key, code, state):
        ctrl = bool(state & Gdk.ModifierType.CONTROL_MASK)
        shift = bool(state & Gdk.ModifierType.SHIFT_MASK)
        alt = bool(state & Gdk.ModifierType.ALT_MASK)
        if key == Gdk.KEY_Escape or (ctrl and key == Gdk.KEY_space):
            self.quit()
            return True
        if ctrl and key == Gdk.KEY_comma:
            self.settings()
            return True
        selected = self.list.get_selected_row()
        if not self.ready or not selected:
            return False
        i = selected.get_index()
        kind = self.rows[i]["kind"]
        if key in (Gdk.KEY_Down, Gdk.KEY_Up, Gdk.KEY_Tab, Gdk.KEY_ISO_Left_Tab):
            self.confirmed_gen = None
            delta = -1 if shift or key in (Gdk.KEY_Up, Gdk.KEY_ISO_Left_Tab) else 1
            row = self.list.get_row_at_index((i + delta) % len(self.rows))
            self.list.select_row(row)
            ok, bounds = row.compute_bounds(self.list)
            if ok:
                y = bounds.get_y()
                self.scroll.get_vadjustment().clamp_page(y, y + bounds.get_height())
            return True
        if key in (Gdk.KEY_Return, Gdk.KEY_KP_Enter) and (ctrl or alt):
            if kind == "local":
                self.choose("parent" if ctrl else "properties")
            elif kind == "command" and ctrl:
                self.choose("terminal")
            return True
        if (
            ctrl
            and key in (Gdk.KEY_c, Gdk.KEY_C)
            and kind == "local"
            and not self.entry.get_selection_bounds()
        ):
            self.choose("path" if shift else "copy")
            return True
        return False


if __name__ == "__main__":
    os.umask(0o077)
    sys.exit(Launcher().run(sys.argv))
