"""Keyboard and pointer emoji panel sharing the search launcher's Wayland layer."""
import subprocess
import time

from gi.repository import Gtk, Gdk, GLib, Pango

import emojis
from nf_language import tr

CATEGORIES = (tr("Smileys"), tr("People"), tr("Animals"), tr("Food"), tr("Travel"), tr("Activities"), tr("Objects"), tr("Symbols"), tr("Flags"))


def stylesheet(c):
    return """
#emoji-panel {background:linear-gradient(150deg,%(glow)s,%(tint)s 45%%,%(base)s);
  border:1px solid %(border)s;border-radius:24px;padding:14px 16px 12px;
  box-shadow:0 18px 48px rgba(0,0,0,.28);color:%(ink)s;}
#emoji-panel entry {background:transparent;box-shadow:none;border:none;font-size:17px;
  padding:0 6px;min-height:37px;color:%(ink)s;}
#emoji-panel entry:focus-within, #emoji-panel entry text, #emoji-panel entry text:focus {
  outline:none; background:none; border:none; box-shadow:none;}
#emoji-panel entry placeholder {color:%(muted)s;opacity:1;}
#emoji-panel entry:focus-within {outline:none;}
#emoji-panel entry selection {background:%(accent)s;color:%(base)s;}
#emoji-panel button {padding:6px 10px;border-radius:12px;color:%(muted)s;font-size:13px;}
#emoji-panel button:hover {background:%(hover)s;color:%(ink)s;}
#emoji-panel button.active {color:%(accent)s;background:%(chip)s;font-weight:600;}
#emoji-panel .emoji-cell {font-family:"Noto Color Emoji",emoji;font-size:25px;
  padding:0;border-radius:13px;color:%(ink)s;}
#emoji-panel .emoji-cell.current {background:%(selected)s;box-shadow:inset 0 0 0 1px %(accent)s;}
#emoji-panel .emoji-star {font-size:10px;color:%(accent)s;margin:0 3px 1px 0;}
#emoji-panel separator {background:%(line)s;min-height:1px;}
#emoji-panel .caption {font-size:12px;color:%(muted)s;}
#emoji-panel .preview {font-size:14px;font-weight:600;color:%(ink)s;}
#emoji-panel .insert {color:%(accent)s;background:%(chip)s;font-weight:600;}
#emoji-panel .arrow {font-size:17px;padding:2px 8px;}
#emoji-panel button:disabled {opacity:.42;}
""" % c


def button(text, callback, tip=None):
    btn = Gtk.Button(label=text, focusable=False, tooltip_text=tip)
    btn.connect("clicked", lambda *_: callback())
    return btn


class Picker:
    def __init__(self, app, icon):
        self.app = app
        self.items = emojis.catalogue()
        self.state = emojis.History(self.items)
        self.active = tr("Suggested")
        self.index = 0
        self.busy = self.composing = False
        self.results = []
        self.panel = box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8,
                                   halign=Gtk.Align.CENTER, valign=Gtk.Align.START)
        box.set_name("emoji-panel")
        header = Gtk.Box(spacing=6)
        header.append(icon("search", app.theme["accent"], 20))
        self.entry = Gtk.Entry(placeholder_text=tr("Search emoji, e.g. laugh or thumbs up"),
                               hexpand=True, width_chars=5, max_length=60, has_frame=False)
        self.entry.connect("changed", lambda *_: self.refresh())
        self.entry.connect("activate", lambda *_: self.choose())
        self.entry.get_delegate().connect("preedit-changed", self.preedit)
        header.append(self.entry)
        header.append(button("Esc", app.quit, tr("Close")))
        box.append(header)
        box.append(Gtk.Separator())
        bar = Gtk.Box(spacing=3)
        self.tabs = {}
        for name in (tr("Suggested"), tr("Recent"), tr("Favorites")):
            self.tabs[name] = button(name, lambda k=name: self.switch(k))
            bar.append(self.tabs[name])
        self.categories = Gtk.MenuButton(label=tr("Category"), focusable=False)
        popup = Gtk.Popover()
        choices = Gtk.Grid(column_spacing=3, row_spacing=3)
        for i, name in enumerate(CATEGORIES):
            choices.attach(button(name, lambda k=name: self.switch(k)), i % 3, i // 3, 1, 1)
        popup.set_child(choices)
        self.categories.set_popover(popup)
        bar.append(self.categories)
        bar.append(Gtk.Box(hexpand=True))
        self.prev = button("‹", lambda: self.page(-1), tr("Previous page  Page Up"))
        self.next = button("›", lambda: self.page(1), tr("Next page  Page Down"))
        self.count = Gtk.Label()
        self.count.add_css_class("caption")
        for child in (self.prev, self.count, self.next):
            bar.append(child)
        self.prev.add_css_class("arrow")
        self.next.add_css_class("arrow")
        box.append(bar)
        self.grid = Gtk.Grid(column_homogeneous=True, valign=Gtk.Align.START)
        self.blank = Gtk.Label(wrap=True, justify=Gtk.Justification.CENTER)
        self.blank.add_css_class("caption")
        container = Gtk.Overlay()
        container.set_child(self.grid)
        container.add_overlay(self.blank)
        box.append(container)
        self.last_scroll = 0
        scroll = Gtk.EventControllerScroll.new(Gtk.EventControllerScrollFlags.VERTICAL |
                                               Gtk.EventControllerScrollFlags.DISCRETE)
        scroll.connect("scroll", self.scroll)
        container.add_controller(scroll)
        box.append(Gtk.Separator())
        footer = Gtk.Box(spacing=4)
        self.name = Gtk.Label(xalign=0, hexpand=True, ellipsize=Pango.EllipsizeMode.END,
                              max_width_chars=1)
        self.name.add_css_class("preview")
        footer.append(self.name)
        self.clear = button(tr("Clear recent"), self.clear_recent)
        self.star = button(tr("☆ Favorite"), self.star_current, tr("Toggle favorite  Ctrl+D / Right-click"))
        self.copy = button(tr("Copy"), lambda: self.choose(copy=True), tr("Copy only  Ctrl+C"))
        self.insert = button(tr("Insert ↵"), self.choose, tr("Insert into the original window"))
        self.insert.add_css_class("insert")
        for child in (self.clear, self.star, self.copy, self.insert):
            footer.append(child)
        box.append(footer)
        self.notice = Gtk.Label(wrap=True, max_width_chars=30, visible=False)
        self.notice.add_css_class("caption")
        box.append(self.notice)
        self.cells = []
        self.size = self.surface = None
        self.resize(800, 600)
        self.panel.connect("map", self.mapped)
        keys = Gtk.EventControllerKey()
        keys.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
        keys.connect("key-pressed", self.key)
        self.panel.add_controller(keys)

    def mapped(self, *_):
        self.panel.add_tick_callback(self.initial_size)
        surface = self.app.window.get_surface()
        if surface != self.surface:
            self.surface = surface
            surface.connect("layout", lambda _, w, h: self.resize(w, h))

    def initial_size(self, widget, clock):
        self.resize(self.app.window.get_width(), self.app.window.get_height())
        return False

    def resize(self, width, height):
        if not width or not height:
            return
        cols = min(9, max(6, (width - 60) // 50))
        rows = min(5, max(2, (height - 225) // 48))
        self.panel.set_margin_top(max(10, (height - rows * 48 - 168) // 2))
        if self.size == (cols, rows):
            return
        self.size = cols, rows
        self.capacity = rows * cols
        for cell, *_ in self.cells:
            self.grid.remove(cell)
        self.cells.clear()
        for i in range(self.capacity):
            cell = button("", lambda j=i: self.choose(j))
            cell.set_size_request(50, 48)
            cell.add_css_class("emoji-cell")
            face = Gtk.Label()
            star = Gtk.Label(label="★", halign=Gtk.Align.END, valign=Gtk.Align.END, can_target=False)
            star.add_css_class("emoji-star")
            overlay = Gtk.Overlay()
            overlay.set_child(face)
            overlay.add_overlay(star)
            cell.set_child(overlay)
            right = Gtk.GestureClick(button=3)
            right.connect("pressed", lambda *_, j=i: self.star_current(j))
            cell.add_controller(right)
            motion = Gtk.EventControllerMotion()
            motion.connect("motion", lambda *_, j=i: self.hover(j))
            cell.add_controller(motion)
            self.grid.attach(cell, i % cols, i // cols, 1, 1)
            self.cells.append((cell, face, star))
        self.refresh()

    def preedit(self, _, text):
        self.composing = bool(text)

    def switch(self, key):
        self.active = key
        self.categories.popdown()
        self.entry.set_text("")
        self.entry.grab_focus()
        self.refresh()

    def refresh(self):
        query = self.entry.get_text().strip()
        self.notice.set_visible(False)
        self.index = 0
        if query:
            self.results = emojis.matches(self.items, query)
            hint = tr("No matches. Try another keyword.")
        elif self.active == tr("Recent"):
            self.results = list(self.state.recent)
            hint = tr("Emoji you use will appear here")
        elif self.active == tr("Favorites"):
            self.results = list(self.state.favorites)
            hint = tr("Right-click or press Ctrl+D to add a favorite")
        elif self.active == tr("Suggested"):
            self.results = [c for c in emojis.ALIASES if c in self.items]
            hint = tr("No suggestions yet")
        else:
            group = CATEGORIES.index(self.active)
            self.results = [c for c, it in self.items.items() if it.group - (it.group >= 2) == group]
            hint = tr("No emoji in this category")
        for key, btn in self.tabs.items():
            (btn.add_css_class if not query and key == self.active else btn.remove_css_class)("active")
        self.categories.set_label(self.active if not query and self.active in CATEGORIES else tr("Category"))
        self.clear.set_visible(bool(self.results) and self.active == tr("Recent") and not query)
        self.blank.set_label(hint)
        self.blank.set_visible(not self.results)
        self.paint()

    def paint(self):
        self.offset = self.index // self.capacity * self.capacity
        pages = max(1, (len(self.results) + self.capacity - 1) // self.capacity)
        self.count.set_label(f"{self.index // self.capacity + 1} / {pages}")
        self.prev.set_sensitive(self.offset > 0)
        self.next.set_sensitive(self.offset + self.capacity < len(self.results))
        for i, (btn, face, star) in enumerate(self.cells):
            k = self.offset + i
            char = self.results[k] if k < len(self.results) else ""
            btn.set_sensitive(bool(char))
            face.set_label(char)
            star.set_visible(char in self.state.favorites)
            row_start = i - i % self.size[0]
            btn.set_visible(row_start < max(2 * self.size[0], len(self.results) - self.offset))
            if char:
                btn.update_property([Gtk.AccessibleProperty.LABEL], [self.items[char].name])
        self.select(self.index)

    def select(self, index):
        self.index = index
        for i, (btn, *_rest) in enumerate(self.cells):
            (btn.add_css_class if self.results and i + self.offset == index else btn.remove_css_class)("current")
        for btn in (self.star, self.copy, self.insert):
            btn.set_sensitive(bool(self.results))
        if self.results:
            char = self.results[index]
            self.name.set_label(self.items[char].name)
            self.star.set_label(tr("★ Favorite") if char in self.state.favorites else tr("☆ Favorite"))
        else:
            self.name.set_label("")

    def hover(self, i):
        if i + self.offset < len(self.results) and self.index != i + self.offset:
            self.select(i + self.offset)

    def page(self, delta):
        start = self.offset + delta * self.capacity
        if 0 <= start < len(self.results):
            self.index = start
            self.paint()

    def scroll(self, _, dx, dy):
        now = time.monotonic()
        if dy and now - self.last_scroll > .16:
            self.page(1 if dy > 0 else -1)
            self.last_scroll = now
        return True

    def warn(self, message):
        self.notice.set_label(message)
        self.notice.set_visible(True)

    def save(self, action, char=None):
        try:
            self.state.update(action, char)
        except OSError:
            self.warn(tr("Cannot save emoji history. Check home folder permissions."))

    def clear_recent(self):
        self.save("clear")
        self.refresh()

    def star_current(self, i=None):
        if not self.results:
            return
        if i is not None:
            self.hover(i)
        char = self.results[self.index]
        self.save("star", char)
        if self.active == tr("Favorites") and not self.entry.get_text().strip():
            self.refresh()
        else:
            self.paint()
        self.entry.grab_focus()

    def choose(self, i=None, copy=False):
        if self.busy or self.composing or not self.results:
            return
        index = self.index if i is None else self.offset + i
        if index >= len(self.results):
            return
        char = self.results[index]
        if copy:
            try:
                subprocess.run(["wl-copy", "--", char], timeout=2, check=True)
            except (OSError, subprocess.SubprocessError):
                self.warn(tr("Copy failed. Check wl-clipboard."))
                return
            self.save("use", char)
            self.app.quit()
            return
        if not self.app.original:
            self.warn(tr("Original input window not found. Use Copy."))
            return
        self.busy = True
        # Unmap the exclusive Wayland layer before checking restored focus.
        self.app.window.hide()
        self.app.window.get_display().sync()
        GLib.timeout_add(65, self.deliver, char)

    def deliver(self, char):
        if emojis.type_into(self.app.original, char):
            self.save("use", char)
            self.app.quit()
        else:
            self.busy = False
            self.warn(tr("Focus changed or insertion failed. Use Copy."))
            self.app.window.present()
            self.entry.grab_focus()
        return False

    def key(self, _, key, code, state):
        if self.composing or self.categories.get_popover().get_visible() or self.busy:
            return False
        ctrl = bool(state & Gdk.ModifierType.CONTROL_MASK)
        if key == Gdk.KEY_Escape or (ctrl and key == Gdk.KEY_period):
            self.app.quit()
        elif ctrl and key in (Gdk.KEY_d, Gdk.KEY_D):
            self.star_current()
        elif ctrl and key in (Gdk.KEY_c, Gdk.KEY_C) and not self.entry.get_selection_bounds():
            self.choose(copy=True)
        elif key in (Gdk.KEY_Page_Up, Gdk.KEY_Page_Down):
            self.page(-1 if key == Gdk.KEY_Page_Up else 1)
        elif key in (Gdk.KEY_Tab, Gdk.KEY_ISO_Left_Tab):
            names = list(self.tabs)
            pos = names.index(self.active) if self.active in names else -1
            self.switch(names[(pos + (-1 if state & Gdk.ModifierType.SHIFT_MASK else 1)) % len(names)])
        elif self.results and key in (Gdk.KEY_Left, Gdk.KEY_Right, Gdk.KEY_Up, Gdk.KEY_Down):
            step = {Gdk.KEY_Left: -1, Gdk.KEY_Right: 1,
                    Gdk.KEY_Up: -self.size[0], Gdk.KEY_Down: self.size[0]}[key]
            index = max(0, min(len(self.results) - 1, self.index + step))
            if self.offset <= index < self.offset + self.capacity:
                self.select(index)
            else:
                self.index = index
                self.paint()
        else:
            return False
        return True
