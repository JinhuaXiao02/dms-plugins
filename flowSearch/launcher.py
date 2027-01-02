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
        os.execve(
            sys.executable,
            [sys.executable, "-IB", __file__, *sys.argv[1:]],
            dict(os.environ, LD_PRELOAD=lib),
        )
    del os.environ["LD_PRELOAD"]
    os.environ["GDK_BACKEND"] = "wayland"

sys.path.insert(0, str(Path(__file__).resolve().parent))
from nf_language import tr
import appearance as look
import dms_bridge
import documents as docs
import emojis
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


def symbol(name, color, size=18):
    icon = Gio.BytesIcon.new(GLib.Bytes.new(look.svg(name, color, size)))
    return Gtk.Image(gicon=icon, pixel_size=size, valign=Gtk.Align.CENTER)


def empty(box):
    while box.get_first_child():
        box.remove(box.get_first_child())


def small(text, style):
    widget = Gtk.Label(label=text)
    widget.add_css_class(style)
    return widget


def spawn(args, **kw):
    return subprocess.Popen(args, cwd=Path.home(), start_new_session=True, **kw)


def desktop(row):
    return GioUnix.DesktopAppInfo.new(row["target"] + ".desktop")


def file_action(row, action):
    uri = row["target"]
    path = Path(row["path"])
    if not path.exists() or path.resolve() != path or path.as_uri() != uri:
        raise ValueError(tr("File moved. Refresh the index."))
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
                raise ValueError(tr("The current file manager cannot show properties"))
    else:
        spawn(["gio", "open", uri])


def activate(row, action):
    kind, target = row["kind"], row["target"]
    if kind == "local":
        file_action(row, action)
    elif kind == "app":
        info = desktop(row)
        if not info or not info.launch([], None):
            raise ValueError(tr("Could not launch app"))
    elif kind == "clip":
        dms_bridge.copy_clip(target)
    elif kind == "clipboard":
        spawn(["dms", "ipc", "call", "clipboard", "open"])
    elif kind == "setting":
        if dms_bridge.shell("navigate", target) != "OK":
            spawn(["dms", "ipc", "call", "settings", "open"])
    elif kind == "settings_search":
        spawn(["dms", "ipc", "call", "spotlight", "openQuery", "? " + target])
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
            raise ValueError(tr("Could not run command"))
        spawn(
            palette.terminal_args(args) if action == "terminal" else args,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    else:
        raise ValueError(tr("Action unavailable"))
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
        super().__init__(
            application_id="io.github.niriflow.Search.s" + suffix,
            flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE,
        )
        for name in ("open", "hide", "toggle", "search", "emoji"):
            action = Gio.SimpleAction.new(name, GLib.VariantType.new("s") if name == "search" else None)
            action.connect("activate", self.control)
            self.add_action(action)
        self.window = None
        self.picker = None
        self.emoji_first = False
        self.generation = 0
        self.pending = threading.Event()
        self.fx_lock = threading.Lock()
        self.current = ""
        self.rows = []
        self.ready = False
        self.scope = "all"
        self.compact = False
        self.available_height = 0
        self.filters = {}
        self.job = (0, "", "all")

    def do_command_line(self, line):
        args = line.get_arguments()[1:]
        action = args[0] if args else "toggle"
        if action not in ("open", "toggle", "hide", "emoji"):
            return 2
        text = " ".join(args[1:])[:400]
        self.activate_action("search" if text else action, GLib.Variant("s", text) if text else None)
        return 0

    def control(self, action, parameter):
        name = action.get_name()
        if name == "hide" or (name == "toggle" and self.window):
            self.quit()
            return
        if name == "emoji" and self.window:
            if self.picker:
                self.quit()
            else:
                self.emoji()
            return
        if not self.window:
            self.emoji_first = name == "emoji"
            self.activate()
        if self.window and parameter and not self.picker:
            self.scope = "all"
            self.update_filters()
            self.entry.set_text(parameter.unpack()[:400])
            self.entry.set_position(-1)
            self.changed(self.entry)

    def do_activate(self):
        if self.window:
            self.window.present()
            return
        self.original = emojis.focused()
        prefs = docs.config()["launcher"]
        display = Gdk.Display.get_default()
        os.environ.pop("GDK_BACKEND", None)
        if not Layer.is_supported():
            print(tr("NiriFlow Search requires Wayland layer shell support"), file=sys.stderr)
            self.quit()
            return
        provider = Gtk.CssProvider()
        self.prefs = prefs
        self.theme = look.colors(prefs)
        css = look.stylesheet(self.theme)
        self.tones = {}
        for name, dark, light in [
            ("ai", "#c3abff", "#6339bc"),
            ("play", "#ffa5b6", "#a1264c"),
            ("sheet", "#8bdfbf", "#106d4e"),
            ("pdf", "#f79d95", "#ab3528"),
            ("files", "#f5c87d", "#975600"),
            ("web", "#8ed7ff", "#006998"),
            ("doc", "#98b9ff", "#365aaa"),
            ("code", "#79dfc1", "#147360"),
            ("picture", "#f3a3d0", "#983b74"),
            ("w", "#b4a8ff", "#6552b6"),
            ("clip", "#ffc48a", "#984c14"),
            ("fx", "#89dfbe", "#156e55"),
        ]:
            tone = dark if self.theme["dark"] else light
            self.tones[name] = tone
            css += f".tile.{name} {{background: alpha({tone},.14);}}\n"
        css += ".tile.base {background: alpha(" + self.theme["accent"] + ",.14);}"

        provider.load_from_data(css.encode())
        Gtk.StyleContext.add_provider_for_display(
            display, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
        )
        win = self.window = Gtk.ApplicationWindow(
            application=self, decorated=False, title=tr("NiriFlow Search")
        )
        Layer.init_for_window(win)
        Layer.set_namespace(win, "niriflow-search")
        Layer.set_layer(win, Layer.Layer.OVERLAY)
        Layer.set_keyboard_mode(win, Layer.KeyboardMode.EXCLUSIVE)
        Layer.set_exclusive_zone(win, -1)
        for edge in (Layer.Edge.LEFT, Layer.Edge.TOP, Layer.Edge.RIGHT, Layer.Edge.BOTTOM):
            Layer.set_anchor(win, edge, True)
        surface = self.surface = Gtk.Overlay()
        backdrop = Gtk.Box()
        backdrop.set_name("veil")
        click = Gtk.GestureClick()
        click.connect("pressed", lambda *_: self.quit())
        backdrop.add_controller(click)
        surface.set_child(backdrop)
        win.set_child(surface)
        if self.emoji_first:
            self.emoji()
            self.present_on_pointer(display, win)
            return
        panel = self.search_panel = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL, halign=Gtk.Align.CENTER, valign=Gtk.Align.START
        )
        panel.set_name("panel")
        if prefs["width"] < 640:
            panel.add_css_class("dense")
        self.compact = prefs["width"] < 540
        panel.set_size_request(prefs["width"], -1)
        surface.add_overlay(panel)
        bar = Gtk.Box(spacing=10)
        bar.set_name("header")
        if prefs["iconSize"]:
            bar.append(symbol("search", self.theme["accent"], prefs["iconSize"]))
        self.entry = Gtk.Entry(
            placeholder_text=prefs["placeholder"],
            hexpand=True,
            max_length=400,
            has_frame=False,
            width_chars=4,
        )
        self.entry.set_name("query")
        self.entry.connect("changed", self.changed)
        self.entry.connect("activate", lambda *_: self.choose())
        bar.append(self.entry)
        controls = Gtk.Box(spacing=3, valign=Gtk.Align.CENTER)
        self.clear_button = self.tool(controls, "close", tr("Clear"), lambda: self.entry.set_text(""))
        self.clear_button.set_visible(False)
        self.clip_button = self.tool(
            controls, "clip", tr("Clipboard  Ctrl+Shift+V"), lambda: self.filter("clip")
        )
        self.emoji_button = self.tool(controls, "emoji", tr("Emoji  Ctrl+."), self.emoji)
        controls.append(Gtk.Separator(orientation=Gtk.Orientation.VERTICAL))
        self.tool(controls, "gear", tr("Search settings  Ctrl+,"), self.settings)
        bar.append(controls)
        panel.append(bar)
        self.scopes = Gtk.Box(spacing=3, homogeneous=True)
        self.scopes.set_name("scopes")
        for number, (key, title) in enumerate(look.SCOPE, 1):
            button = Gtk.Button(focusable=False, tooltip_text=f"{title}  Ctrl+{number}")
            button.connect("clicked", lambda _, k=key: self.filter(k))
            self.scopes.append(button)
            self.filters[key] = button
        panel.append(self.scopes)
        self.update_filters()
        self.rule = Gtk.Separator()
        panel.append(self.rule)
        self.list = Gtk.ListBox(selection_mode=Gtk.SelectionMode.SINGLE, activate_on_single_click=True)
        self.list.connect("row-activated", lambda _, row: self.choose(index=row.get_index()))
        self.list.connect("row-selected", self.hint)
        self.scroll = Gtk.ScrolledWindow(
            propagate_natural_height=True, hscrollbar_policy=Gtk.PolicyType.NEVER
        )
        self.scroll.set_name("results")
        self.scroll.set_child(self.list)
        panel.append(self.scroll)
        self.message = label("", "sub")
        self.message.set_name("message")
        self.message.set_xalign(0.5)
        panel.append(self.message)
        self.bottom_rule = Gtk.Separator()
        panel.append(self.bottom_rule)
        self.footer = Gtk.Box(spacing=16)
        self.footer.set_name("footer")
        self.status = label("", "count")
        self.footer.append(self.status)
        self.hints = Gtk.Box(spacing=12)
        self.footer.append(self.hints)
        panel.append(self.footer)
        self.render(0, [])

        def resize(_, w, h):
            if w and h:
                width, top, self.available_height = look.panel_size(prefs, w, h)
                if width < 640:
                    panel.add_css_class("dense")
                else:
                    panel.remove_css_class("dense")
                compact = width < 540
                if self.compact != compact:
                    self.compact = compact
                    self.update_filters()
                    self.hint(self.list, self.list.get_selected_row())
                panel.set_size_request(width, -1)
                panel.set_margin_top(top)
                self.fit_results()

        # A layer has its actual monitor size only once the compositor configures it.
        def mapped(*_):
            win.get_surface().connect("layout", resize)
            animated = Gtk.Settings.get_default().get_property("gtk-enable-animations")
            panel.set_opacity(0 if animated else 1)
            start = GLib.get_monotonic_time()

            def adjust(widget, clock):
                if not widget.get_width():
                    return True
                if not self.available_height:
                    resize(None, widget.get_width(), widget.get_height())
                if animated:
                    t = min(1, (GLib.get_monotonic_time() - start) / 145000)
                    panel.set_opacity(1 - (1 - t) ** 3)
                    return t < 1
                return False

            surface.add_tick_callback(adjust)

        surface.connect("map", mapped)
        keys = Gtk.EventControllerKey()
        keys.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
        keys.connect("key-pressed", self.key)
        win.add_controller(keys)
        self.present_on_pointer(display, win)
        threading.Thread(target=self.worker, daemon=True).start()

    def present_on_pointer(self, display, win):
        # Wayland has no global pointer query. Use a short, transparent, keyboard-
        # inactive layer on each output for the initial pointer enter event.
        probes = []

        def show(monitor=None):
            if win.get_visible():
                return False
            if monitor:
                Layer.set_monitor(win, monitor)
            win.present()
            (self.picker.entry if self.picker else self.entry).grab_focus()
            for probe in probes:
                probe.destroy()
            probes.clear()
            return False

        monitors = display.get_monitors()
        if monitors.get_n_items() < 2:
            show()
            return
        for i in range(monitors.get_n_items()):
            monitor = monitors.get_item(i)
            probe = Gtk.Window(decorated=False)
            Layer.init_for_window(probe)
            Layer.set_namespace(probe, "niriflow-search-output")
            Layer.set_monitor(probe, monitor)
            Layer.set_layer(probe, Layer.Layer.OVERLAY)
            Layer.set_keyboard_mode(probe, Layer.KeyboardMode.NONE)
            for edge in (Layer.Edge.LEFT, Layer.Edge.RIGHT, Layer.Edge.TOP, Layer.Edge.BOTTOM):
                Layer.set_anchor(probe, edge, True)
            motion = Gtk.EventControllerMotion()
            motion.connect("enter", lambda *args, m=monitor: GLib.idle_add(show, m))
            probe.add_controller(motion)
            probes.append(probe)
            probe.present()
        # If the compositor doesn't send enter, let it choose its active output.
        GLib.timeout_add(100, show)

    def tool(self, box, icon, title, callback):
        btn = Gtk.Button(
            child=symbol(icon, self.theme["muted"], 19), tooltip_text=title, focusable=False
        )
        btn.connect("clicked", lambda *_: callback())
        box.append(btn)
        return btn

    def update_filters(self):
        for key, title in look.SCOPE:
            btn = self.filters[key]
            active = key == self.scope
            if active:
                btn.add_css_class("active")
            else:
                btn.remove_css_class("active")
            body = Gtk.Box(spacing=5, halign=Gtk.Align.CENTER)
            if not self.compact:
                body.append(symbol(key, self.theme["accent" if active else "muted"], 16))
            body.append(Gtk.Label(label=title))
            btn.set_child(body)
        self.scopes.set_visible(self.scope != "clip")
        if self.scope == "clip":
            self.clip_button.add_css_class("active")
        else:
            self.clip_button.remove_css_class("active")
        self.entry.set_placeholder_text(
            {
                "settings": tr("Search DMS settings"),
                "clip": tr("Search clipboard history"),
                "app": tr("Search apps by name or pinyin"),
                "files": tr("Search files and folders"),
                "w": tr("Search open windows"),
                "web": tr("Enter a web search"),
                "doc": tr("Search document contents"),
            }.get(self.scope, self.prefs["placeholder"])
        )

    def filter(self, scope):
        before = self.scope
        self.scope = "all" if scope == before else scope
        self.update_filters()
        if "clip" in (before, self.scope) or any(r["kind"] == "clip" for r in self.rows):
            self.entry.set_text("")
        self.entry.grab_focus()
        self.entry.set_position(-1)
        self.entry.select_region(-1, -1)
        self.changed(self.entry)

    def emoji(self):
        from emoji_picker import Picker, stylesheet

        if self.picker:
            return
        css = Gtk.CssProvider()
        css.load_from_data(stylesheet(self.theme).encode())
        Gtk.StyleContext.add_provider_for_display(
            self.window.get_display(), css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
        )
        if not self.emoji_first:
            self.search_panel.hide()
        self.picker = Picker(self, symbol)
        self.surface.add_overlay(self.picker.panel)
        if self.window.get_visible():
            self.picker.entry.grab_focus()

    def settings(self):
        spawn(["dms", "ipc", "call", "settings", "openWith", "plugin:flowSearch"])
        self.quit()

    def changed(self, entry):
        self.generation += 1
        self.ready = False
        self.confirmed_gen = None
        raw = entry.get_text()
        self.current = raw.strip()
        self.clear_button.set_visible(bool(raw))
        if not self.current and self.scope not in ("w", "clip", "web", "settings"):
            self.render(self.generation, [])
            return
        GLib.timeout_add(48, self.request, self.generation)

    def request(self, gen):
        if gen == self.generation:
            self.job = (gen, self.current, self.scope)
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
            gen, text, scope = self.job
            if gen != self.generation:
                continue
            if scope == "all" and search.rates.parse(text):
                GLib.idle_add(self.render, gen, [], tr("Fetching ECB reference rates…"))

                def convert(seq, query):
                    with self.fx_lock:
                        if seq != self.generation:
                            return
                        try:
                            result = palette.results(query, index)
                            GLib.idle_add(self.render, seq, result)
                        except (OSError, ValueError):
                            GLib.idle_add(self.render, seq, [], tr("Could not fetch exchange rates"))

                threading.Thread(target=convert, args=(gen, text), daemon=True).start()
                continue
            try:
                result = palette.results(text, index, scope)
                GLib.idle_add(self.render, gen, result)
            except (OSError, ValueError, docs.sqlite3.Error):
                GLib.idle_add(self.render, gen, [], tr("Search unavailable. Check settings or refresh the index."))

    def fit_results(self):
        if not self.rows or not self.available_height:
            return
        # Measure real rows so font settings and scaling do not cut the last line.
        vertical = Gtk.Orientation.VERTICAL
        fixed = sum(
            widget.measure(vertical, -1).natural
            for widget in (self.entry.get_parent(), self.scopes, self.rule, self.bottom_rule, self.footer)
        )
        available = self.available_height - fixed - 20  # panel border and list margins
        height = 0
        for i in range(min(self.prefs["rows"], len(self.rows))):
            row = self.list.get_row_at_index(i)
            row_height = row.measure(vertical, -1).natural
            if height and height + row_height > available:
                break
            height += row_height
        self.scroll.set_max_content_height(height)

    def render(self, gen, items, message=""):
        if gen != self.generation:
            return False
        empty(self.list)
        self.rows = items
        filled = bool(items)
        active = filled or bool(self.current) or self.scope in ("w", "clip", "web", "settings")
        self.scroll.set_visible(filled)
        self.rule.set_visible(active)
        self.bottom_rule.set_visible(filled)
        self.footer.set_visible(filled)
        self.message.set_visible(active and not filled)
        self.message.set_text(
            message or (tr("No matching clipboard entries") if self.scope == "clip" else tr("No results"))
        )
        for row in items:
            self.list.append(self.result_row(row))
        self.ready = True
        if items:
            self.list.select_row(self.list.get_row_at_index(0))
            self.fit_results()
            self.scroll.get_vadjustment().set_value(0)
        return False

    def result_row(self, row):
        line = Gtk.Box(spacing=11)
        kind = row["kind"]
        glyph, title = look.describe(row)
        tile = Gtk.Box(hexpand=False, halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER)
        tile.add_css_class("tile")
        logo = None
        if kind == "app":
            app = desktop(row)
            logo = app.get_icon() if app else None
        elif kind == "url" and not row.get("engine"):
            browser = Gio.AppInfo.get_default_for_uri_scheme(urlsplit(row["target"]).scheme)
            logo = browser.get_icon() if browser else None
        if logo:
            image = Gtk.Image(gicon=logo, pixel_size=30)
        else:
            tile.add_css_class(glyph if glyph in self.tones else "base")
            image = symbol(glyph, self.tones.get(glyph, self.theme["accent"]), 21)
        image.set_hexpand(True)
        image.set_halign(Gtk.Align.CENTER)
        tile.append(image)
        line.append(tile)
        info = Gtk.Box(
            orientation=Gtk.Orientation.VERTICAL, spacing=3, valign=Gtk.Align.CENTER, hexpand=True
        )
        info.append(label(row["name"], "value" if kind == "copy" else "name"))
        comment = row["comment"]
        if kind in ("local", "app", "window"):
            comment = comment.partition(" · ")[2] or comment
        if kind == "local":
            comment = comment.replace(str(Path.home()) + "/", "~/", 1)
        if kind == "copy" and glyph != "fx":
            comment = self.current.removeprefix("=").strip()
        sub = label(comment, "sub")
        if kind == "local" and not row.get("snippet"):
            sub.set_ellipsize(Pango.EllipsizeMode.MIDDLE)
        info.append(sub)
        line.append(info)
        line.append(small(title, "kind"))
        return line

    def hint(self, _, row):
        if not row or row.get_index() >= len(self.rows):
            return
        item = self.rows[row.get_index()]
        kind = item["kind"]
        self.status.set_text(f"{row.get_index() + 1} / {len(self.rows)}")
        empty(self.hints)
        actions = {
            "copy": [("↵", tr("Copy result"))],
            "clip": [("↵", tr("Copy"))],
            "command": [("Ctrl ↵", tr("Run in terminal")), ("↵", tr("Run in background"))],
            "local": [("Ctrl C", tr("Copy")), ("Alt ↵", tr("Properties")), ("Ctrl ↵", tr("Show folder")), ("↵", tr("Open"))],
            "window": [("↵", tr("Switch window"))],
            "prefix": [("↵", tr("Select"))],
            "notice": [],
            "emoji": [("↵", tr("Choose emoji"))],
        }.get(kind, [("↵", tr("Open"))])
        if item.get("icon") == "material:folder":
            actions = [("Tab", tr("Complete")), *actions[1:]]
        if len(actions) < 3:
            actions = [("↑ ↓", tr("Select")), *actions]
        for key, title in actions[-2:] if self.compact else actions:
            group = Gtk.Box(spacing=6)
            group.append(small(key, "keycap"))
            group.append(small(title, "action"))
            self.hints.append(group)

    def choose(self, action="open", index=None):
        selected = self.list.get_selected_row()
        if not self.ready or (index is None and not selected):
            return
        row = self.rows[index if index is not None else selected.get_index()]
        if row["kind"] == "emoji":
            self.emoji()
            return
        if row["kind"] == "prefix":
            self.scope = "all"
            self.update_filters()
            self.entry.set_text(row["target"] + " ")
            self.entry.grab_focus()
            self.entry.set_position(-1)
            return
        if row["kind"] == "notice":
            return
        if row["kind"] == "command" and action == "open" and not self.confirmed():
            return
        try:
            activate(row, action)
        except (OSError, ValueError, GLib.Error, subprocess.SubprocessError) as error:
            empty(self.hints)
            self.status.set_text(tr("Action failed · ") + str(error))
            return
        self.quit()

    def confirmed(self):
        if getattr(self, "confirmed_gen", None) == self.generation:
            return True
        self.confirmed_gen = self.generation
        empty(self.hints)
        self.status.set_text(tr("Press Enter again to run in the background, or Esc to cancel"))
        return False

    def key(self, _, key, code, state):
        ctrl = bool(state & Gdk.ModifierType.CONTROL_MASK)
        shift = bool(state & Gdk.ModifierType.SHIFT_MASK)
        alt = bool(state & Gdk.ModifierType.ALT_MASK)
        if self.picker:
            return False
        if ctrl and Gdk.KEY_1 <= key <= Gdk.KEY_7:
            self.filter(look.SCOPE[key - Gdk.KEY_1][0])
            return True
        if ctrl and shift and key in (Gdk.KEY_v, Gdk.KEY_V):
            self.filter("clip")
            return True
        if ctrl and key == Gdk.KEY_period:
            self.emoji()
            return True
        if key == Gdk.KEY_Escape:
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
        if (
            key == Gdk.KEY_Tab
            and not shift
            and kind == "local"
            and self.rows[i]["icon"] == "material:folder"
        ):
            directory = Path(self.rows[i]["path"])
            path = (
                "~/" + str(directory.relative_to(Path.home()))
                if directory.is_relative_to(Path.home())
                else str(directory)
            ).rstrip("/") + "/"
            if self.current != path:
                self.entry.set_text(path)
                self.entry.set_position(-1)
                return True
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
