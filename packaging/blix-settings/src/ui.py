import array
from concurrent.futures import ThreadPoolExecutor
import json
import math
from pathlib import Path
import re
import subprocess
import tempfile
import threading
import time

import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, GdkPixbuf, Gio, GLib, Gtk

import core
import hyprland
from core import SettingsError
from demo import Demo, DemoPreferences, DemoRadio


PAGES = [
    ("display", "Display", "video-display-symbolic", "Brightness, night light, appearance and monitor arrangement", "screen monitor resolution refresh rotation scale brightness transparency opacity appearance night light nightlight warmth temperature gammastep"),
    ("wallpaper", "Wallpaper", "preferences-desktop-wallpaper-symbolic", "Choose a background for all displays", "image photo background appearance"),
    ("audio", "Audio", "audio-volume-high-symbolic", "Speakers, headphones and microphones", "sound volume microphone mic input output mute"),
    ("bluetooth", "Bluetooth", "bluetooth-symbolic", "Pair and manage nearby devices", "wireless pair headset headphones keyboard device"),
    ("network", "Networking", "network-wireless-symbolic", "Wi-Fi, Ethernet and saved connections", "wifi wi-fi internet ethernet connection password vpn"),
    ("power", "Power", "battery-symbolic", "Power mode, battery status, display timeout and session controls", "battery charging sleep suspend lock screen off idle performance balanced saver longevity"),
    ("input", "Input", "input-touchpad-symbolic", "Pointing devices and keyboard repeat", "mouse touchpad keyboard tapping scrolling speed repeat"),
    ("timezone", "Time Zone", "preferences-system-time-symbolic", "Set the local time zone for everyone on this computer", "timezone clock date city region utc"),
    ("shortcuts", "Shortcuts", "preferences-desktop-keyboard-shortcuts-symbolic", "A quick reference for your i3 keyboard shortcuts", "key binding super shortcut"),
    ("about", "About", "computer-symbolic", "Your device and the Blix desktop", "system version cpu processor memory storage kernel"),
]


def label(text, style=None, wrap=False):
    widget = Gtk.Label(label=text, xalign=0)
    widget.set_line_wrap(wrap)
    if style:
        widget.get_style_context().add_class(style)
    return widget


def box(vertical=True, spacing=12):
    return Gtk.Box(orientation=Gtk.Orientation.VERTICAL if vertical else Gtk.Orientation.HORIZONTAL, spacing=spacing)


def button(text, callback, suggested=False):
    widget = Gtk.Button(label=text)
    widget.connect("clicked", lambda *_: callback())
    if suggested:
        widget.get_style_context().add_class("suggested-action")
    return widget


def combo(entries, current=None):
    widget = Gtk.ComboBoxText()
    widget.entries = []
    update_combo(widget, entries, current)
    return widget


def update_combo(widget, entries, current=None):
    entries = [(str(key), str(value)) for key, value in entries]
    if widget.entries != entries:
        widget.remove_all()
        for key, value in entries:
            widget.append(key, value)
        widget.entries = entries
    if current is not None:
        widget.set_active_id(str(current))
    elif widget.get_active() < 0 and entries:
        widget.set_active(0)


class AnimatedSwitch(Gtk.ToggleButton):
    """A glass-session switch with an adjustable thumb animation."""

    animation_duration_ms = 220

    def __init__(self, active=False):
        super().__init__(active=active)
        self.set_relief(Gtk.ReliefStyle.NONE)
        self.set_size_request(48, 24)
        self.get_style_context().add_class("blix-switch")
        self._position = 1.0 if self.get_active() else 0.0
        self._animation_start = self._position
        self._animation_target = self._position
        self._animation_started = 0
        self._tick_id = 0
        self.connect("notify::active", self._active_changed)
        self.connect("state-flags-changed", lambda *_: self.queue_draw())

    def _active_changed(self, *_):
        if self._tick_id:
            self.remove_tick_callback(self._tick_id)
            self._tick_id = 0
        self._animation_start = self._position
        self._animation_target = 1.0 if self.get_active() else 0.0
        if not self.get_mapped() or not Gtk.Settings.get_default().get_property("gtk-enable-animations"):
            self._position = self._animation_target
        else:
            self._animation_started = GLib.get_monotonic_time()
            self._tick_id = self.add_tick_callback(self._animate)
        self.queue_draw()

    def _animate(self, _widget, frame_clock, _data=None):
        elapsed = max(0, frame_clock.get_frame_time() - self._animation_started)
        progress = min(1.0, elapsed / (self.animation_duration_ms * 1000))
        eased = 1.0 - (1.0 - progress) ** 3
        self._position = self._animation_start + (self._animation_target - self._animation_start) * eased
        self.queue_draw()
        if progress >= 1.0:
            self._position = self._animation_target
            self._tick_id = 0
            return False
        return True

    @staticmethod
    def _rounded_rectangle(cr, x, y, width, height, radius):
        cr.new_sub_path()
        cr.arc(x + width - radius, y + radius, radius, -math.pi / 2, 0)
        cr.arc(x + width - radius, y + height - radius, radius, 0, math.pi / 2)
        cr.arc(x + radius, y + height - radius, radius, math.pi / 2, math.pi)
        cr.arc(x + radius, y + radius, radius, math.pi, 3 * math.pi / 2)
        cr.close_path()

    @staticmethod
    def _mix(start, end, amount):
        return tuple(left + (right - left) * amount for left, right in zip(start, end))

    def do_draw(self, cr):
        allocation = self.get_allocation()
        track_width, track_height = min(48, allocation.width), min(24, allocation.height)
        x = (allocation.width - track_width) / 2
        y = (allocation.height - track_height) / 2
        position = self._position
        if self.get_sensitive():
            track_fill = self._mix((0.75, 0.79, 0.96, 0.14), (0.54, 0.68, 0.96, 0.50), position)
            track_edge = self._mix((0.75, 0.79, 0.96, 0.20), (0.54, 0.68, 0.96, 0.75), position)
            knob_color = (0.89, 0.91, 0.97, 1.0)
            if self.get_state_flags() & Gtk.StateFlags.PRELIGHT:
                track_fill = (track_fill[0], track_fill[1], track_fill[2], min(0.8, track_fill[3] + 0.08))
                knob_color = (0.95, 0.96, 1.0, 1.0)
        else:
            track_fill = (0.45, 0.48, 0.59, 0.20 + 0.12 * position)
            track_edge = (0.45, 0.48, 0.59, 0.35)
            knob_color = (0.45, 0.48, 0.59, 1.0)

        self._rounded_rectangle(cr, x, y, track_width, track_height, track_height / 2)
        cr.set_source_rgba(*track_fill)
        cr.fill_preserve()
        cr.set_line_width(1)
        cr.set_source_rgba(*track_edge)
        cr.stroke()

        knob_size = min(18, track_height - 6)
        knob_radius = knob_size / 2
        left = x + 3 + knob_radius
        right = x + track_width - 3 - knob_radius
        center_x = left + (right - left) * position
        center_y = y + track_height / 2
        cr.arc(center_x, center_y + 1, knob_radius, 0, 2 * math.pi)
        cr.set_source_rgba(0.06, 0.08, 0.13, 0.22)
        cr.fill()
        cr.arc(center_x, center_y, knob_radius, 0, 2 * math.pi)
        cr.set_source_rgba(*knob_color)
        cr.fill()

        if self.has_focus():
            self._rounded_rectangle(cr, x - 2, y - 2, track_width + 4, track_height + 4, track_height / 2 + 2)
            cr.set_line_width(1)
            cr.set_source_rgba(0.48, 0.64, 0.97, 0.8)
            cr.stroke()
        return True


def spin(value, minimum, maximum, step=1):
    widget = Gtk.SpinButton.new_with_range(minimum, maximum, step)
    widget.set_value(value)
    return widget


def slider(minimum, maximum, step=1, percent=False):
    widget = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, minimum, maximum, step)
    widget.set_size_request(180, -1)
    widget.set_hexpand(True)
    widget.set_value_pos(Gtk.PositionType.RIGHT)
    if percent:
        widget.set_digits(0)
        widget.connect("format-value", lambda _, value: f"{value:.0f}%")
    return widget


class Window(Gtk.ApplicationWindow):
    def __init__(self, application, demo=False):
        super().__init__(application=application, title="Blix Settings")
        self.set_default_size(1060, 760)
        self.set_position(Gtk.WindowPosition.CENTER)
        self.set_icon_name("preferences-system")
        self.hyprland_session = core.hyprland_session()
        self.backend = hyprland if self.hyprland_session else core
        self.demo = Demo() if demo else None
        subtitles = {
            "display": "Brightness, night light and monitor arrangement",
            "shortcuts": "Active Hyprland keyboard shortcuts",
            "power": "Power mode, battery status, automatic lock and session controls",
        } if self.hyprland_session else {}
        self.page_definitions = [
            (name, title, icon,
             subtitles.get(name, subtitle),
             " ".join(word for word in keywords.split() if word not in ("transparency", "opacity"))
             if self.hyprland_session else keywords)
            for name, title, icon, subtitle, keywords in PAGES
        ]
        self.preferences = DemoPreferences() if demo else core.Preferences()
        self.defaults = self.demo.defaults if demo else core.defaults()
        self.executor = ThreadPoolExecutor(max_workers=3, thread_name_prefix="blix-settings")
        self.closed = False
        self.poll = None
        self.connect("notify::is-active", self.update_polling)
        self.connect("map-event", self.update_polling)
        self.connect("unmap-event", self.update_polling)
        self.syncing = False
        self.refreshing = set()
        self.revisions = {}
        self.page = None
        self.saving_nightlight = False
        self.nightlight_timer = None
        self.nightlight_pending = None
        self.dirty_display = False
        self.preview = None
        self.applying_display = False
        self.meter = None
        self.radio_errors = {}
        self.last_models = {}
        self.pages = {}
        self.controls = {}
        self.pending_sliders = {}
        self.slider_commands = {}
        self.applying_sliders = set()
        self.dragging_sliders = set()
        self.slider_versions = {}
        self.pending_radios = {}
        self.pending_audio_devices = set()
        self.dirty_inputs = set()
        self.dirty_keyboard = False
        self.dirty_blank = False
        self.saving_keyboard = False
        self.saving_blank = False
        self.saving_power_mode = False
        self.saving_transparency = False
        self.pending_inputs = set()
        self.demo_meter = False
        self.dialogs = []
        self.connect("delete-event", self.close_window)
        self.connect("key-press-event", self.key_pressed)
        provider = Gtk.CssProvider()
        provider.load_from_path(str(Path(__file__).with_name("style.css")))
        Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        if self.hyprland_session:
            # Client background alpha exposes HyprGlass without fading text.
            visual = self.get_screen().get_rgba_visual()
            if visual is not None:
                self.set_visual(visual)
            self.get_style_context().add_class("blix-glass")
            glass = Gtk.CssProvider()
            glass.load_from_path(str(Path(__file__).with_name("hyprland.css")))
            Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), glass, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 1)
        Gtk.Settings.get_default().set_property("gtk-application-prefer-dark-theme", True)
        self.build_shell()
        self.initialize_radios()
        for name, title, icon, subtitle, _ in self.page_definitions:
            content = box(spacing=18)
            for method in (content.set_margin_top, content.set_margin_bottom, content.set_margin_start, content.set_margin_end):
                method(24)
            content.get_style_context().add_class("settings-page")
            content.get_style_context().add_class("page-" + name)
            if self.hyprland_session:
                header = box(False, 16)
                header.get_style_context().add_class("page-header")
                image = Gtk.Image.new_from_icon_name(icon, Gtk.IconSize.DIALOG)
                image.set_pixel_size(28)
                image.get_style_context().add_class("page-icon")
                header.pack_start(image, False, False, 0)
                headings = box(spacing=6)
                headings.pack_start(label(title, "page-title"), False, False, 0)
                headings.pack_start(label(subtitle, "subtitle", True), False, False, 0)
                header.pack_start(headings, True, True, 0)
                content.pack_start(header, False, False, 0)
            else:
                content.pack_start(label(title, "page-title"), False, False, 0)
                content.pack_start(label(subtitle, "subtitle", True), False, False, 0)
            body = box(spacing=16)
            content.pack_start(body, False, False, 0)
            scroll = Gtk.ScrolledWindow()
            scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
            scroll.add(content)
            if name == "display":
                display_page = box(spacing=0)
                display_page.pack_start(scroll, True, True, 0)
                self.display_footer = box(spacing=8)
                self.display_footer.set_border_width(16)
                self.display_footer.get_style_context().add_class("display-footer")
                display_page.pack_end(self.display_footer, False, False, 0)
                self.stack.add_named(display_page, name)
            else:
                self.stack.add_named(scroll, name)
            self.pages[name] = body
        self.build_audio()
        self.build_power()
        self.build_timezone()
        self.build_about()
        self.show_all()
        self.sidebar.select_row(self.sidebar.get_row_at_index(0))
        self.update_polling()

    def update_polling(self, *_):
        # A Settings window behind a game should not keep spawning pactl,
        # Device queries pause while hidden. Explicit edits/events still refresh.
        active = not self.closed and self.get_mapped() and self.is_active()
        if active and self.poll is None:
            self.refresh()
            self.poll = GLib.timeout_add_seconds(3, self.refresh)
        elif not active and self.poll is not None:
            GLib.source_remove(self.poll)
            self.poll = None

    def build_shell(self):
        root = box(spacing=0)
        # Tiling compositors can allocate less than the shell's minimum size.
        # Keep GTK's surface within that allocation and scroll the overflow,
        # including the sidebar and Display footer, so input stays aligned.
        shell_scroll = Gtk.ScrolledWindow()
        shell_scroll.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
        shell_scroll.add(root)
        self.add(shell_scroll)
        main = box(False, 0)
        root.pack_start(main, True, True, 0)
        sidebar = box(spacing=10)
        sidebar.set_size_request(220, -1)
        sidebar.get_style_context().add_class("sidebar")
        if self.hyprland_session:
            brand = box(False, 10)
            brand.get_style_context().add_class("brand")
            mark = Gtk.Image.new_from_icon_name("preferences-system-symbolic", Gtk.IconSize.LARGE_TOOLBAR)
            mark.get_style_context().add_class("brand-mark")
            brand.pack_start(mark, False, False, 0)
            titles = box(spacing=2)
            titles.pack_start(label("BLIX", "brand-title"), False, False, 0)
            titles.pack_start(label("Settings", "dim"), False, False, 0)
            brand.pack_start(titles, False, False, 0)
            sidebar.pack_start(brand, False, False, 0)
        self.search = Gtk.SearchEntry(placeholder_text="Find a setting…")
        self.search.set_margin_top(4)
        self.search.set_margin_start(12)
        self.search.set_margin_end(12)
        self.search.connect("search-changed", self.search_changed)
        sidebar.pack_start(self.search, False, False, 0)
        self.sidebar = Gtk.ListBox()
        self.sidebar.set_selection_mode(Gtk.SelectionMode.SINGLE)
        for name, title, icon, _, keywords in self.page_definitions:
            row = Gtk.ListBoxRow()
            row.get_style_context().add_class("nav-" + name)
            row.page_name, row.keywords = name, (title + " " + keywords).lower()
            content = box(False, 12)
            content.pack_start(Gtk.Image.new_from_icon_name(icon, Gtk.IconSize.LARGE_TOOLBAR), False, False, 0)
            content.pack_start(label(title), True, True, 0)
            row.add(content)
            self.sidebar.add(row)
        def section(row, previous):
            if previous is None or self.search.get_text().strip():
                row.set_header(None)
            elif row.page_name in ("bluetooth", "power"):
                row.set_header(Gtk.Separator())
            else:
                row.set_header(None)
        self.sidebar.set_header_func(section)
        self.sidebar.connect("row-selected", self.page_selected)
        sidebar.pack_start(self.sidebar, False, False, 0)
        self.search_empty = label("No matching settings.\nTry display, sound or Wi-Fi.", "dim", True)
        self.search_empty.set_no_show_all(True)
        self.search_empty.set_margin_start(12)
        self.search_empty.set_margin_end(12)
        sidebar.pack_start(self.search_empty, False, False, 0)
        footer = label("Ctrl + F  ·  Search\nEsc  ·  Clear / close", "dim", True)
        footer.set_margin_start(18)
        footer.set_margin_bottom(18)
        sidebar.pack_end(footer, False, False, 0)
        main.pack_start(sidebar, False, False, 0)
        self.stack = Gtk.Stack()
        self.stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE if self.hyprland_session else Gtk.StackTransitionType.NONE)
        self.stack.set_transition_duration(160)
        main.pack_start(self.stack, True, True, 0)
        self.status = Gtk.Revealer()
        status_box = box(False, 12)
        status_box.get_style_context().add_class("status")
        self.status_box = status_box
        self.status_label = label("", wrap=True)
        status_box.pack_start(self.status_label, True, True, 0)
        status_box.pack_end(button("Dismiss", lambda: self.status.set_reveal_child(False)), False, False, 0)
        self.status.add(status_box)
        root.pack_end(self.status, False, False, 0)

    def initialize_radios(self):
        if self.demo:
            self.network = DemoRadio(self.demo, "network")
            self.bluetooth = DemoRadio(self.demo, "bluetooth")
            return
        from radios import Network, Bluetooth
        try:
            self.network = Network(self.radio_changed)
        except Exception as error:
            self.network = None
            self.radio_errors["network"] = str(error)
        if self.defaults.get("capabilities", {}).get("hasBluetooth", True):
            try:
                self.bluetooth = Bluetooth(self.radio_changed, self.prompt, self.notify)
            except Exception as error:
                self.bluetooth = None
                self.radio_errors["bluetooth"] = str(error)
        else:
            self.bluetooth = None
            self.radio_errors["bluetooth"] = "Bluetooth is not enabled on this device."

    def command(self, name, *args):
        return self.demo.command(name, *args) if self.demo else core.command(name, *args)

    def advanced_connections(self):
        if self.demo:
            self.demo.command("connectionEditor")
        else:
            self.attempt(lambda: subprocess.Popen([core.TOOLS["connectionEditor"]]))

    def run(self, function, done=None, failed=None):
        future = self.executor.submit(function)
        def complete(_):
            def update():
                if self.closed:
                    if not future.cancelled() and future.exception() is None:
                        result = future.result()
                        if isinstance(result, subprocess.Popen) and result.stdin:
                            result.stdin.close()
                    return False
                try:
                    result = future.result()
                    if done:
                        done(result)
                except Exception as error:
                    failed(error) if failed else self.notify(str(error), True)
                return False
            GLib.idle_add(update)
        future.add_done_callback(complete)

    def notify(self, text, error=False):
        if self.closed:
            return
        context = self.status_box.get_style_context()
        context.add_class("error") if error else context.remove_class("error")
        self.status_label.set_text(text)
        self.status.set_reveal_child(True)

    def prompt(self, title, message, text_entry, callback, secret=False):
        dialog = Gtk.Dialog(title=title, transient_for=self, modal=True)
        dialog.set_default_size(420, -1)
        dialog.add_button("Cancel", Gtk.ResponseType.CANCEL)
        dialog.add_button("Connect" if secret else "Confirm", Gtk.ResponseType.OK)
        dialog.set_default_response(Gtk.ResponseType.OK)
        content = dialog.get_content_area()
        content.set_spacing(14)
        content.set_border_width(20)
        content.pack_start(label(message, wrap=True), False, False, 0)
        entry = None
        if text_entry:
            entry = Gtk.Entry()
            entry.set_visibility(not secret)
            entry.set_input_purpose(Gtk.InputPurpose.PASSWORD if secret else Gtk.InputPurpose.FREE_FORM)
            entry.set_activates_default(True)
            content.pack_start(entry, False, False, 0)
        answered = False
        def response(_, response_id):
            nonlocal answered
            if answered:
                return
            answered = True
            value = (entry.get_text() if entry else True) if response_id == Gtk.ResponseType.OK else None
            if entry:
                entry.set_text("")
            dialog.destroy()
            self.dialogs.remove(dialog)
            callback(value)
        dialog.connect("response", response)
        self.dialogs.append(dialog)
        dialog.show_all()
        if entry:
            entry.grab_focus()
        return lambda: dialog.response(Gtk.ResponseType.CANCEL)

    def attempt(self, function):
        try:
            function()
        except Exception as error:
            self.notify(str(error), True)

    def radio_done(self, error):
        if error:
            self.notify(error, True)
        self.invalidate(self.page)
        self.refresh()

    def invalidate(self, page, rebuild=True):
        self.revisions[page] = self.revisions.get(page, 0) + 1
        if rebuild:
            self.last_models.pop(page, None)

    def radio_request(self, page, key, progress, request):
        identity = (page, key)
        if identity in self.pending_radios:
            return
        self.pending_radios[identity] = progress
        self.invalidate(page)
        self.refresh()
        def finished(error=None):
            self.pending_radios.pop(identity, None)
            self.invalidate(page)
            if error:
                self.notify(str(error), True)
            self.refresh()
        try:
            request(finished)
        except Exception as error:
            finished(error)

    def radio_changed(self):
        if not self.closed and self.page in ("network", "bluetooth") and not self.dialogs:
            def once():
                self.invalidate(self.page)
                self.refresh()
                return False
            GLib.idle_add(once)

    def search_changed(self, *_):
        query = self.search.get_text().strip().lower()
        matches = []
        for row in self.sidebar.get_children():
            visible = not query or all(word in row.keywords for word in query.split())
            row.set_visible(visible)
            if visible:
                matches.append(row)
        self.search_empty.set_visible(bool(query) and not matches)
        if matches and self.sidebar.get_selected_row() not in matches:
            preferred = next((row for row in matches if row.page_name == self.page), matches[0])
            self.sidebar.select_row(preferred)

    def page_selected(self, _, row):
        if not row:
            return
        if self.page == "bluetooth" and self.bluetooth:
            self.bluetooth.stop_scan()
        if self.page == "audio":
            self.stop_meter()
        self.page = row.page_name
        if self.page == "wallpaper" and not self.pages["wallpaper"].get_children():
            self.build_wallpaper()
            self.pages["wallpaper"].show_all()
        self.stack.set_visible_child_name(self.page)
        self.refresh()

    def select_page(self, name):
        for row in self.sidebar.get_children():
            if row.page_name == name:
                self.sidebar.select_row(row)
                break

    def key_pressed(self, _, event):
        control = event.state & Gdk.ModifierType.CONTROL_MASK
        if control and event.keyval == Gdk.KEY_f:
            self.search.grab_focus()
            return True
        if event.keyval == Gdk.KEY_Escape and not self.dialogs:
            if self.search.get_text():
                self.search.set_text("")
            else:
                self.close()
            return True
        if event.keyval == Gdk.KEY_F5:
            self.invalidate(self.page)
            self.refresh()
            return True
        return False

    def clear(self, page):
        body = self.pages[page]
        for child in body.get_children():
            body.remove(child)
        return body

    def card(self, body, title=None):
        content = box(spacing=14)
        content.get_style_context().add_class("card")
        if title:
            content.pack_start(label(title, "section-title"), False, False, 0)
        body.pack_start(content, False, False, 0)
        return content

    def row(self, parent, title, widget, description=None):
        content = box(False, 16)
        text = box(spacing=4)
        title_label = label(title, "setting-label")
        title_label.set_mnemonic_widget(widget)
        text.pack_start(title_label, False, False, 0)
        if description:
            detail = label(description, "dim", True)
            detail.set_max_width_chars(52)
            text.pack_start(detail, False, False, 0)
        content.pack_start(text, True, True, 0)
        content.pack_end(widget, widget.get_hexpand(), widget.get_hexpand(), 0)
        widget.set_valign(Gtk.Align.CENTER)
        # Stack wide fields beneath their labels on narrow tiles. Small toggles
        # stay alongside their labels and do not stretch to description height.
        def reflow(*_):
            narrow = self.get_allocated_width() < 1000
            stacked = narrow and (widget.get_hexpand() or isinstance(widget, (Gtk.ComboBox, Gtk.Box)))
            orientation = Gtk.Orientation.VERTICAL if stacked else Gtk.Orientation.HORIZONTAL
            if content.get_orientation() != orientation:
                content.set_orientation(orientation)
            widget.set_halign(Gtk.Align.FILL if widget.get_hexpand() or stacked else Gtk.Align.END)
        content.connect("size-allocate", reflow)
        parent.pack_start(content, False, False, 0)

    def make_switch(self, active=False):
        if self.hyprland_session:
            return AnimatedSwitch(active=active)
        return Gtk.Switch(active=active)

    def connect_control(self, widget, signal, callback):
        # Disposing old GTK controls can emit value/selection notifications.
        # Only edits to a mounted control may change settings or mark a draft.
        def changed(*args):
            if not self.closed and not self.syncing and not widget.in_destruction() and widget.get_toplevel() == self:
                return callback(*args)
        widget.connect(signal, changed)

    def refresh(self):
        if self.closed:
            return False
        if not self.page or self.page in self.refreshing or self.dialogs or self.preview:
            return True
        page = self.page
        function = done = None
        if page in ("display", "input"):
            if self.demo:
                function = lambda: self.demo.snapshot(page)
            elif page == "display":
                function = lambda: self.backend.display_state(self.defaults.get("capabilities", {}).get("hasBacklight", False))
            else:
                function = self.backend.input_state
            done = self.update_display if page == "display" else lambda value, _: self.build_devices(page, value)
        elif page == "audio":
            function = lambda: self.demo.snapshot("audio") if self.demo else core.audio_state()
            done = self.update_audio
        elif page in ("network", "bluetooth"):
            radio = self.network if page == "network" else self.bluetooth
            if not radio:
                body = self.clear(page)
                body.pack_start(label(self.radio_errors.get(page, "This service is unavailable."), wrap=True), False, False, 0)
                body.show_all()
            else:
                self.attempt(lambda: self.build_radio(page, radio.snapshot()))
        elif page == "power":
            function = (lambda: self.demo.snapshot("power")) if self.demo else core.power_state
            done = lambda value, _: self.update_power(value)
        elif page == "shortcuts":
            if self.hyprland_session:
                function = (lambda: [("Super + S", "Blix Settings"), ("Super + Return", "Open Ghostty")]) if self.demo else hyprland.shortcut_reference
            else:
                function = lambda: core.shortcut_reference(None if self.demo else self.defaults.get("shortcutsFile"))
            done = lambda value, _: self.build_shortcuts(value)
        elif page == "timezone" and self.timezone_card.get_sensitive():
            function = self.read_timezone
            done = lambda value, _: self.update_timezone(*value)
        elif page == "about":
            function = (lambda: self.demo.snapshot("about")) if self.demo else core.system_info
            done = lambda value, _: self.build_about(value)
        if function:
            self.refreshing.add(page)
            revision = self.revisions.get(page, 0)
            versions = self.slider_versions.copy()
            def finish(value=None, error=None):
                self.refreshing.discard(page)
                if self.page != page:
                    return
                if self.revisions.get(page, 0) != revision:
                    self.refresh()
                elif error:
                    self.notify(str(error), True)
                else:
                    done(value, versions)
            self.run(function, finish, lambda error: finish(error=error))
        return True

    def update_display(self, state, versions=None):
        if not self.dirty_display and not self.applying_display and not self.saving_nightlight and self.nightlight_pending is None and self.nightlight_timer is None and not self.slider_busy("brightness", versions):
            self.build_devices("display", state["outputs"])
        if hasattr(self, "brightness_slider") and not self.slider_busy("brightness", versions):
            self.syncing = True
            try:
                value = state["brightness"]
                self.brightness_slider.set_sensitive(value is not None)
                self.brightness_slider.set_draw_value(value is not None)
                self.brightness_slider.set_tooltip_text(state.get("brightness_error"))
                if value is not None:
                    self.brightness_slider.set_value(value)
            finally:
                self.syncing = False
        if hasattr(self, "text_size"):
            dpi = state.get("dpi")
            self.text_size.set_text(f"{dpi / 96 * 100:g}% ({dpi:g} DPI)" if dpi else "Default")
        if hasattr(self, "transparency_switch") and not self.saving_transparency:
            self.syncing = True
            try:
                self.transparency_switch.set_active(state["transparency"])
            finally:
                self.syncing = False

    def build_devices(self, page, value):
        model = json.dumps(value, sort_keys=True)
        if self.last_models.get(page) == model:
            return
        self.last_models[page] = model
        if page == "display":
            self.build_display(value)
        else:
            self.build_input(value["devices"], value["keyboard"])

    def build_wallpaper(self):
        body = self.clear("wallpaper")
        card = self.card(body, "Desktop background")
        path = core.config_root() / "wallpaper.png"
        preview = Gtk.Image()
        preview.set_size_request(-1, 220)
        preview.get_style_context().add_class("wall-preview")
        card.pack_start(preview, False, False, 0)

        def show_image(source):
            if source:
                def load():
                    return GdkPixbuf.Pixbuf.new_from_file_at_scale(str(source), 440, 240, True)
                self.run(load, preview.set_from_pixbuf)
            else:
                preview.clear()

        def save(source):
            image = GdkPixbuf.Pixbuf.new_from_file(source).apply_embedded_orientation()
            path.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryDirectory(dir=path.parent) as folder:
                temporary = Path(folder) / "image.png"
                image.savev(str(temporary), "png", ["compression"], ["2"])
                temporary.replace(path)
            if self.hyprland_session:
                self.command("systemctl", "--user", "restart", "blix-hyprland-wallpaper.service")
            else:
                self.command("feh", "--no-fehbg", "--bg-fill", path)

        def apply(source):
            if self.demo:
                show_image(source)
                return
            card.set_sensitive(False)
            def finished(_):
                card.set_sensitive(True)
                show_image(path)
            def failed(error):
                card.set_sensitive(True)
                self.notify(str(error), True)
            self.run(lambda: save(source), finished, failed)

        def choose():
            dialog = Gtk.Dialog(title="Choose wallpaper", transient_for=self, modal=True)
            dialog.add_button("Cancel", Gtk.ResponseType.CANCEL)
            dialog.add_button("Apply", Gtk.ResponseType.ACCEPT)
            dialog.set_default_response(Gtk.ResponseType.ACCEPT)
            monitor = self.get_display().get_monitor_at_window(self.get_window())
            area = monitor.get_workarea()
            dialog.set_default_size(min(760, int(area.width * .85)), min(480, int(area.height * .75)))
            # Contain the chooser's large minimum size on scaled laptop panels.
            scroll = Gtk.ScrolledWindow()
            chooser = Gtk.FileChooserWidget(action=Gtk.FileChooserAction.OPEN)
            images = Gtk.FileFilter()
            images.set_name("Images")
            images.add_pixbuf_formats()
            chooser.add_filter(images)
            chooser.set_current_folder(str(Path.home() / "Pictures"))
            chooser.connect("file-activated", lambda *_: dialog.response(Gtk.ResponseType.ACCEPT))
            scroll.add(chooser)
            dialog.get_content_area().pack_start(scroll, True, True, 0)
            dialog.show_all()
            try:
                if dialog.run() == Gtk.ResponseType.ACCEPT:
                    filename = chooser.get_filename()
                    if filename and Path(filename).is_file():
                        self.attempt(lambda: apply(filename))
            finally:
                dialog.destroy()

        if not self.demo:
            current = path if path.is_file() else self.defaults.get("display", {}).get("wallpaper")
            if current and Path(current).is_file():
                show_image(current)
        self.row(card, "Fill all displays", button("Choose image…", choose, True),
                 "The image is copied and cropped to fill each screen.")

    def build_display(self, available):
        body = self.clear("display")
        for child in self.display_footer.get_children():
            self.display_footer.remove(child)
        self.available_outputs = available
        if self.defaults.get("capabilities", {}).get("hasBacklight"):
            card = self.card(body, "Panel brightness")
            scale = self.brightness_slider = slider(1, 100, percent=True)
            scale.set_sensitive(False)
            scale.set_draw_value(False)
            self.track_slider(scale, "brightness")
            self.row(card, "Brightness", scale)
            self.connect_control(scale, "value-changed", lambda widget: self.defer_slider("brightness", lambda value=round(widget.get_value()): self.command(
                "brightnessctl", "--class=backlight", "--min-value=1", "set", f"{value}%")))
        self.build_nightlight(body)
        if not self.hyprland_session:
            appearance = self.card(body, "Appearance")
            self.transparency_switch = self.make_switch(active=core.transparency_enabled(self.preferences))
            self.transparency_switch.set_sensitive(not self.saving_transparency)
            self.row(appearance, "Window transparency", self.transparency_switch,
                     "Make supported windows translucent. Changes take effect immediately.")
            self.connect_control(self.transparency_switch, "notify::active", lambda *_: self.save_transparency())
        connected = [item for item in available if item["connected"] and item["modes"]]
        if not connected:
            body.pack_start(label("No connected displays were found."), False, False, 0)
            body.show_all()
            return
        overview = box(False, 12)
        for item in connected:
            monitor = label(item["name"] + (" · Primary" if item["primary"] else "") + "\n" + (item["mode"] or "Disabled"), "monitor")
            overview.pack_start(monitor, True, True, 0)
        body.pack_start(overview, False, False, 0)
        settings = self.card(body, "Display arrangement")
        enabled = [item for item in connected if item["enabled"]]
        current_layout = "mirror" if len(enabled) > 1 and all(
            (item["x"], item["y"]) == (enabled[0]["x"], enabled[0]["y"]) for item in enabled) else "extend"
        if self.hyprland_session and not self.demo:
            current_layout = "mirror" if any(item.get("mirror") for item in enabled) else "extend"
        self.display_layout = combo([("extend", "Extend"), ("mirror", "Mirror")], current_layout)
        self.connect_control(self.display_layout, "changed", lambda *_: self.display_changed())
        self.row(settings, "Layout", self.display_layout, "Mirror the primary display on other enabled outputs." if self.hyprland_session else "Mirroring shares a resolution; each display keeps its own refresh rate.")
        primary = next((item["name"] for item in connected if item["primary"]), connected[0]["name"])
        self.display_primary = combo([(item["name"], item["name"]) for item in connected], primary)
        self.connect_control(self.display_primary, "changed", lambda *_: self.display_changed())
        self.row(settings, "Primary display", self.display_primary)
        if not self.hyprland_session:
            self.text_size = label("Reading…", "dim")
            self.row(settings, "Text size", self.text_size)
        self.display_controls = {}
        for item in connected:
            card = self.card(body, item["name"])
            enabled = self.make_switch(active=item["enabled"])
            self.row(card, "Enabled", enabled)
            mode = item["mode"] or self.backend.preferred_mode(item)
            resolution = combo([(value, value.replace("x", " × ")) for value in item["modes"]], mode)
            rates = item["modes"][mode]
            rate = combo([(value, f"{value} Hz") for value in rates], item["rate"] or max(rates, key=float))
            rotation = combo([(value, title) for value, title in (("normal", "Normal"), ("left", "Left"), ("right", "Right"), ("inverted", "Upside down"))], item["rotation"])
            if self.hyprland_session:
                rotation = combo([(value, value.replace("-", " ").capitalize()) for value in hyprland.ROTATIONS], item["rotation"])
            scales = sorted(set([1.0, 1.25, 1.5, 1.75, 2.0, round(item["scale"], 3)]))
            scale = combo([(str(value), f"{value * 100:g}%") for value in scales], str(round(item["scale"], 3)))
            grid = Gtk.Grid(column_spacing=16, row_spacing=10)
            for index, (title, widget) in enumerate((("Resolution", resolution), ("Refresh rate", rate), ("Rotation", rotation), ("Output scale", scale))):
                column, row = (index % 2) * 2, index // 2
                grid.attach(label(title, "dim"), column, row, 1, 1)
                grid.attach(widget, column + 1, row, 1, 1)
            card.pack_start(grid, False, False, 0)
            positions = box(False, 10)
            minimum = -16384 if self.hyprland_session else 0
            x, y = spin(item["x"], minimum, 16384), spin(item["y"], minimum, 16384)
            positions.pack_start(label("Position", "dim"), True, True, 0)
            axes = box(False, 6)
            for axis, widget in (("X", x), ("Y", y)):
                axes.pack_start(label(axis, "dim"), False, False, 0)
                axes.pack_start(widget, False, False, 0)
                widget.set_tooltip_text(("Horizontal" if axis == "X" else "Vertical") + " offset in pixels")
            positions.pack_end(axes, False, False, 0)
            card.pack_start(positions, False, False, 0)
            controls = {"enabled": enabled, "mode": resolution, "rate": rate, "rotation": rotation, "scale": scale, "x": x, "y": y}
            self.display_controls[item["name"]] = controls
            def mode_changed(_, item=item, rate=rate, resolution=resolution):
                selected = resolution.get_active_id()
                values = item["modes"][selected]
                update_combo(rate, [(value, f"{value} Hz") for value in values], max(values, key=float))
                self.display_changed()
            self.connect_control(resolution, "changed", mode_changed)
            for key, widget in controls.items():
                if key == "mode":
                    continue
                self.connect_control(widget, "notify::active" if key == "enabled" else "value-changed" if key in ("x", "y") else "changed",
                                     lambda *_: self.display_changed())
        actions = box(False, 10)
        actions.pack_start(button("Arrange left to right", self.arrange_displays), False, False, 0)
        self.display_apply = button("Apply display changes…", lambda: self.apply_display(False), True)
        self.display_apply.set_sensitive(False)
        self.display_restore = button("Restore defaults…", lambda: self.apply_display(True))
        actions.pack_end(self.display_apply, False, False, 0)
        actions.pack_end(self.display_restore, False, False, 0)
        self.display_footer.pack_start(actions, False, False, 0)
        footer_note = "Monitor changes revert after 15 seconds unless kept."
        footer_note += " Brightness applies immediately." if self.hyprland_session else " Brightness and transparency apply immediately."
        self.display_footer.pack_start(label(footer_note, "dim", True), False, False, 0)
        self.dirty_display = False
        body.show_all()
        self.display_footer.show_all()

    def build_nightlight(self, body):
        nightlight = core.nightlight_settings(self.preferences)
        card = self.card(body, "Night light")
        self.nightlight_switch = self.make_switch(active=nightlight["enabled"])
        self.nightlight_intensity = slider(0, 100, percent=True)
        self.nightlight_intensity.set_value(nightlight["intensity"])
        self.nightlight_intensity.set_digits(0)
        self.row(card, "Warm display colors", self.nightlight_switch, "Warm display colors at any time. Off restores normal colors.")
        self.row(card, "Warmth", self.nightlight_intensity, "Applies automatically. Zero turns night light off; 100 is warmest.")
        self.connect_control(self.nightlight_switch, "notify::active", lambda *_: self.queue_nightlight(toggle=True))
        self.connect_control(self.nightlight_intensity, "value-changed", lambda *_: self.queue_nightlight())

    def queue_nightlight(self, toggle=False):
        intensity = round(self.nightlight_intensity.get_value())
        enabled = self.nightlight_switch.get_active() if toggle else intensity > 0
        if enabled and intensity == 0:
            intensity = 50
        self.syncing = True
        try:
            self.nightlight_switch.set_active(enabled)
            self.nightlight_intensity.set_value(intensity)
        finally:
            self.syncing = False
        self.nightlight_pending = (enabled, intensity)
        if self.nightlight_timer is not None:
            GLib.source_remove(self.nightlight_timer)
        self.nightlight_timer = GLib.timeout_add(1 if toggle else 300, self.flush_nightlight)

    def flush_nightlight(self):
        self.nightlight_timer = None
        if self.saving_nightlight or self.nightlight_pending is None or self.closed:
            return False
        enabled, intensity = self.nightlight_pending
        self.nightlight_pending = None
        self.saving_nightlight = True
        def apply():
            if self.demo:
                self.preferences.update("nightlight", {"enabled": enabled, "intensity": intensity})
            else:
                core.set_nightlight(enabled, intensity, self.preferences)
        def finished(result, error=False):
            self.saving_nightlight = False
            if error:
                self.notify(str(result), True)
            if self.nightlight_pending is not None:
                if self.nightlight_timer is None:
                    self.flush_nightlight()
                return
            value = core.nightlight_settings(self.preferences)
            self.syncing = True
            try:
                self.nightlight_switch.set_active(value["enabled"])
                self.nightlight_intensity.set_value(value["intensity"])
            finally:
                self.syncing = False
            self.invalidate("display", rebuild=False)
            self.refresh()
        self.run(apply, finished, lambda error: finished(error, True))
        return False

    def save_transparency(self):
        if self.saving_transparency:
            return
        enabled = self.transparency_switch.get_active()
        self.saving_transparency = True
        self.transparency_switch.set_sensitive(False)
        self.invalidate("display", rebuild=False)
        def apply():
            if self.demo:
                self.demo.transparency = enabled
                self.preferences.update("transparency", True if enabled else None)
            else:
                core.set_transparency(enabled, self.preferences)
        def finished(_, error=False):
            self.saving_transparency = False
            self.syncing = True
            try:
                self.transparency_switch.set_active(core.transparency_enabled(self.preferences))
                self.transparency_switch.set_sensitive(True)
            finally:
                self.syncing = False
            self.notify(str(_) if error else f"Window transparency {'on' if enabled else 'off'}.", error)
            self.invalidate("display", rebuild=False)
            self.refresh()
        self.run(apply, finished, lambda error: finished(error, True))

    def display_changed(self):
        self.dirty_display = True
        self.display_apply.set_sensitive(not self.applying_display)

    def display_plan(self):
        plan = {"layout": self.display_layout.get_active_id(), "outputs": []}
        for name, controls in self.display_controls.items():
            plan["outputs"].append({"name": name, "enabled": controls["enabled"].get_active(),
                "primary": name == self.display_primary.get_active_id(), "mode": controls["mode"].get_active_id(),
                "rate": controls["rate"].get_active_id(), "rotation": controls["rotation"].get_active_id(),
                "scale": float(controls["scale"].get_active_id()), "x": controls["x"].get_value_as_int(), "y": controls["y"].get_value_as_int()})
        return self.backend.validate_display(plan, self.available_outputs)

    def arrange_displays(self):
        x = 0
        for controls in self.display_controls.values():
            controls["x"].set_value(x)
            controls["y"].set_value(0)
            if controls["enabled"].get_active():
                x += self.backend.mode_size(controls["mode"].get_active_id(), controls["rotation"].get_active_id(), float(controls["scale"].get_active_id()))[0]
        self.display_changed()

    def apply_display(self, restore):
        if self.applying_display:
            return
        def start():
            if restore:
                plan = None if self.hyprland_session and not self.demo else core.default_display(
                    self.available_outputs, self.defaults.get("display"))
            else:
                plan = self.display_plan()
            self.applying_display = True
            self.display_apply.set_sensitive(False)
            self.display_restore.set_sensitive(False)
            if self.demo:
                self.demo.calls.append(("display", "preview"))
                def confirmed(value):
                    if value:
                        self.demo.apply_display(plan)
                        self.preferences.update("display", None if restore else plan)
                    self.applying_display = self.dirty_display = False
                    self.invalidate("display")
                    self.refresh()
                self.prompt("Keep display changes?", "In the live app, this layout reverts automatically after 15 seconds.", False,
                            confirmed)
                return
            self.notify("Applying display changes…")
            def begin():
                executable = Path(__file__).parent.parent.parent / "bin/blix-settings-apply"
                process = subprocess.Popen([str(executable), "display-preview"], stdin=subprocess.PIPE,
                                           stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, start_new_session=True)
                process.stdin.write(json.dumps({"plan": plan, "restore": restore}) + "\n")
                process.stdin.flush()
                line = process.stdout.readline()
                if not line:
                    raise SettingsError(process.stderr.read().strip() or "The display preview could not start.")
                response = json.loads(line)
                if not response.get("ready"):
                    raise SettingsError("The display preview could not start.")
                return process
            def failed(error):
                self.applying_display = False
                self.display_apply.set_sensitive(self.dirty_display)
                self.display_restore.set_sensitive(True)
                self.notify(str(error), True)
            self.run(begin, self.confirm_display, failed)
        self.attempt(start)

    def confirm_display(self, process):
        self.preview = process
        dialog = Gtk.Dialog(title="Keep display changes?", transient_for=self, modal=True)
        dialog.add_button("Revert", Gtk.ResponseType.CANCEL)
        dialog.add_button("Keep changes", Gtk.ResponseType.OK)
        text = label("Reverting in 15 seconds…", wrap=True)
        content = dialog.get_content_area()
        content.set_border_width(24)
        content.pack_start(text, False, False, 0)
        self.dialogs.append(dialog)
        finished = False
        deadline = time.monotonic() + 15
        def response(_, value):
            nonlocal finished
            if finished:
                return
            finished = True
            dialog.destroy()
            self.dialogs.remove(dialog)
            try:
                process.stdin.write("keep\n" if value == Gtk.ResponseType.OK else "revert\n")
                process.stdin.flush()
            except (BrokenPipeError, ValueError):
                pass
            def wait():
                line = process.stdout.readline()
                process.wait(timeout=30)
                process.stdin.close()
                if not line:
                    raise SettingsError(process.stderr.read().strip() or "Could not finish the display change.")
                return json.loads(line)
            def done(result):
                self.preview = None
                self.applying_display = False
                self.dirty_display = False
                self.last_models.pop("display", None)
                if result.get("error"):
                    self.notify(result["error"], True)
                else:
                    self.notify("Display layout saved." if result.get("kept") else "Previous display layout restored.")
                self.refresh()
            self.run(wait, done, lambda error: done({"error": str(error)}))
        dialog.connect("response", response)
        def tick():
            if finished or self.closed:
                return False
            remaining = math.ceil(deadline - time.monotonic())
            if remaining <= 0:
                dialog.response(Gtk.ResponseType.CANCEL)
                return False
            text.set_text(f"Reverting in {remaining} seconds…")
            return True
        GLib.timeout_add_seconds(1, tick)
        dialog.show_all()

    def defer_slider(self, key, function):
        if self.syncing:
            return
        self.slider_versions[key] = self.slider_versions.get(key, 0) + 1
        self.slider_commands[key] = function
        if key in self.pending_sliders:
            GLib.source_remove(self.pending_sliders.pop(key))
        def apply():
            self.pending_sliders.pop(key, None)
            if self.closed or key in self.applying_sliders:
                return False
            latest = self.slider_commands.pop(key)
            self.applying_sliders.add(key)
            def finished(_, error=False):
                self.applying_sliders.discard(key)
                if error:
                    self.notify(str(_), True)
                if key in self.slider_commands:
                    if key in self.pending_sliders:
                        GLib.source_remove(self.pending_sliders.pop(key))
                    self.pending_sliders[key] = GLib.timeout_add(1, apply)
                else:
                    self.invalidate("display" if key == "brightness" else "audio", False)
                    self.refresh()
            self.run(latest, finished, lambda error: finished(error, True))
            return False
        self.pending_sliders[key] = GLib.timeout_add(180, apply)

    def slider_busy(self, key, versions=None):
        return (key in self.pending_sliders or key in self.slider_commands or key in self.applying_sliders
                or key in self.dragging_sliders or versions is not None
                and versions.get(key, 0) != self.slider_versions.get(key, 0))

    def track_slider(self, widget, key):
        def pressed(*_):
            self.dragging_sliders.add(key)
            return False
        def released(*_):
            self.dragging_sliders.discard(key)
            self.refresh()
            return False
        widget.connect("button-press-event", pressed)
        widget.connect("button-release-event", released)

    def build_audio(self):
        body = self.pages["audio"]
        self.audio_cards = {}
        for kind, title in (("sink", "Output"), ("source", "Microphone")):
            card = self.card(body, title)
            self.audio_cards[kind] = card
            devices = combo([])
            volume = slider(0, 100, percent=True)
            self.track_slider(volume, kind)
            mute = self.make_switch()
            self.row(card, "Device", devices)
            self.row(card, "Volume" if kind == "sink" else "Input level", volume)
            self.row(card, "Mute output" if kind == "sink" else "Mute microphone", mute)
            self.controls[kind] = {"device": devices, "volume": volume, "mute": mute}
            for widget in self.controls[kind].values():
                widget.set_sensitive(False)
            self.connect_control(devices, "changed", lambda widget, kind=kind: None if not widget.get_active_id() else
                            self.set_audio_device(kind, widget.get_active_id()))
            self.connect_control(volume, "value-changed", lambda widget, kind=kind, devices=devices: self.defer_slider(kind,
                           lambda name=devices.get_active_id(), value=round(widget.get_value()): self.command("pactl", f"set-{kind}-volume", name, f"{value}%")))
            self.connect_control(mute, "notify::active", lambda widget, _, kind=kind, devices=devices: None if not devices.get_active_id() else
                         self.defer_slider(kind + "-mute", lambda name=devices.get_active_id(), value=int(widget.get_active()):
                                           self.command("pactl", f"set-{kind}-mute", name, value)))
        self.sound_button = button("Test output sound", self.test_sound)
        self.sound_button.set_sensitive(False)
        output_actions = box(False, 10)
        output_actions.pack_end(self.sound_button, False, False, 0)
        self.audio_cards["sink"].pack_start(output_actions, False, False, 0)
        test = box(False, 12)
        self.meter_button = button("Test microphone", self.toggle_meter)
        self.meter_button.set_sensitive(False)
        self.meter_level = Gtk.LevelBar()
        self.meter_level.set_hexpand(True)
        test.pack_start(self.meter_button, False, False, 0)
        test.pack_start(self.meter_level, True, True, 0)
        self.meter_level.set_valign(Gtk.Align.CENTER)
        self.meter_level.set_size_request(100, 8)
        self.audio_cards["source"].pack_start(test, False, False, 0)
        self.audio_cards["source"].pack_start(label("Microphone testing listens only while this page is open. No recording is saved.", "dim", True), False, False, 0)

    def set_audio_device(self, kind, name):
        if kind == "source":
            self.stop_meter()
        self.pending_audio_devices.add(kind)
        self.invalidate("audio")
        for widget in self.controls[kind].values():
            widget.set_sensitive(False)
        def finished(_, error=False):
            self.pending_audio_devices.discard(kind)
            if error:
                self.notify(str(_), True)
            self.invalidate("audio")
            self.refresh()
        self.run(lambda: self.command("pactl", f"set-default-{kind}", name), finished,
                 lambda error: finished(error, True))

    def update_audio(self, state, versions=None):
        self.syncing = True
        try:
            for kind, plural in (("sink", "sinks"), ("source", "sources")):
                widgets = self.controls[kind]
                if kind in self.pending_audio_devices:
                    continue
                busy = self.slider_busy(kind, versions) or self.slider_busy(kind + "-mute", versions)
                selected = widgets["device"].get_active_id() if busy else state[kind]
                update_combo(widgets["device"], [(item["name"], item["description"]) for item in state[plural]], selected)
                device = next((item for item in state[plural] if item["name"] == selected), None)
                widgets["device"].set_sensitive(bool(state[plural]))
                widgets["volume"].set_sensitive(bool(device))
                widgets["volume"].set_draw_value(bool(device))
                widgets["mute"].set_sensitive(bool(device))
                if device:
                    if not self.slider_busy(kind, versions):
                        widgets["volume"].set_range(0, max(100, device["volume"]))
                        widgets["volume"].set_value(device["volume"])
                    if not self.slider_busy(kind + "-mute", versions):
                        widgets["mute"].set_active(device["mute"])
            self.sound_button.set_sensitive(bool(self.controls["sink"]["device"].get_active_id())
                                            and "sink" not in self.pending_audio_devices)
            self.meter_button.set_sensitive(bool(self.controls["source"]["device"].get_active_id())
                                            and "source" not in self.pending_audio_devices)
        finally:
            self.syncing = False

    def test_sound(self):
        device = self.controls["sink"]["device"].get_active_id()
        if not device:
            self.notify("Select an output device first.", True)
            return
        self.run(lambda: self.command("paplay", "--device", device, str(Path(__file__).with_name("test.wav"))))

    def toggle_meter(self):
        if self.meter or self.demo_meter:
            self.stop_meter()
            return
        if self.demo:
            self.demo.calls.append(("microphone", "test"))
            self.demo_meter = True
            self.meter_button.set_label("Stop microphone test")
            self.meter_level.set_value(0.55)
            return
        source = self.controls["source"]["device"].get_active_id()
        if not source:
            self.notify("Select a microphone first.", True)
            return
        try:
            process = subprocess.Popen([core.TOOLS["parec"], "--device", source, "--raw", "--format=s16le",
                                        "--rate=16000", "--channels=1"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        except OSError as error:
            self.notify(str(error), True)
            return
        self.meter = process
        self.meter_button.set_label("Stop microphone test")
        def read():
            while self.meter is process and not self.closed:
                data = process.stdout.read(1600)
                if not data:
                    break
                samples = array.array("h", data[:len(data) // 2 * 2])
                level = min(1, math.sqrt(sum(value * value for value in samples) / max(1, len(samples))) / 8192)
                GLib.idle_add(lambda level=level: self.meter_level.set_value(level) if self.meter is process else None)
            GLib.idle_add(lambda: self.stop_meter() if self.meter is process else None)
        threading.Thread(target=read, daemon=True).start()

    def stop_meter(self):
        self.demo_meter = False
        if self.meter:
            process, self.meter = self.meter, None
            process.terminate()
            try:
                process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
        if hasattr(self, "meter_button"):
            self.meter_button.set_label("Test microphone")
            self.meter_level.set_value(0)

    def build_radio(self, page, state):
        model = repr(state)
        if self.last_models.get(page) == model:
            return
        self.last_models[page] = model
        body = self.clear(page)
        if page == "network":
            self.build_network(body, state)
        else:
            self.build_bluetooth(body, state)
        body.show_all()

    def build_network(self, body, state):
        card = self.card(body)
        enabled = self.make_switch(active=state["enabled"])
        enabled.set_sensitive(state["available"] and ("network", "toggle") not in self.pending_radios)
        self.connect_control(enabled, "notify::active", lambda widget, _: self.radio_request("network", "toggle", "Updating…",
            lambda done, value=widget.get_active(): (self.network.toggle(value), done(None))))
        self.row(card, "Wi-Fi", enabled, "No Wi-Fi adapter found" if not state.get("has_adapter", True) else
                 "Disabled by hardware" if not state["available"] else None)
        scan = button(self.pending_radios.get(("network", "scan"), "Scan for networks"), lambda:
            self.radio_request("network", "scan", "Scanning…", self.network.scan))
        scan.set_sensitive(state["enabled"] and state["available"] and ("network", "scan") not in self.pending_radios)
        card.pack_start(scan, False, False, 0)
        networks = self.card(body, "Nearby networks")
        if not state["networks"]:
            networks.pack_start(label("No networks found. Enable Wi-Fi and scan.", "dim"), False, False, 0)
        for item in state["networks"]:
            pending = self.pending_radios.get(("network", self.network_key(item)))
            transient = pending or ("Connecting…" if item.get("connecting") else "Disconnecting…" if item.get("disconnecting") else None)
            status = (transient or ("Connected" if item["active"] else "Open" if item["security"] == "open" else "Secured")) + f" · {item['strength']}% signal"
            action = button(transient or ("Disconnect" if item["active"] else "Connect"), lambda item=item: self.connect_wifi(item))
            action.set_sensitive(state["enabled"] and state["available"] and not transient)
            self.row(networks, item["name"], action, status)
        if state["wired"]:
            wired = self.card(body, "Ethernet")
            for item in state["wired"]:
                self.row(wired, item["name"], label(item["status"]), item["address"] or None)
        if state["profiles"]:
            saved = self.card(body, "Saved connections")
            for item in state["profiles"]:
                actions = box(False, 8)
                pending = self.pending_radios.get(("network", item["uuid"]))
                transient = pending or ("Connecting…" if item.get("connecting") else "Disconnecting…" if item.get("disconnecting") else None)
                connect = button(transient or ("Disconnect" if item["active"] else "Connect"), lambda item=item:
                    self.radio_request("network", item["uuid"], "Disconnecting…" if item["active"] else "Connecting…",
                        lambda done: (self.network.disconnect if item["active"] else self.network.activate)(item["uuid"], done)))
                available = item["active"] or item.get("available", True) and (item["type"] != "802-11-wireless" or state["enabled"] and state["available"])
                connect.set_sensitive(bool(available and not transient))
                actions.pack_start(connect, False, False, 0)
                forget = button("Forget…", lambda item=item: self.prompt("Forget connection?", f"Remove {item['name']} and its saved credentials?", False,
                    lambda answer: self.radio_request("network", item["uuid"], "Removing…",
                        lambda done: self.network.forget(item["uuid"], done)) if answer else None))
                forget.set_sensitive(not transient)
                actions.pack_start(forget, False, False, 0)
                self.row(saved, item["name"], actions, transient or ("Connected" if item["active"] else None))
        advanced = button("Advanced connections…", self.advanced_connections)
        advanced.set_halign(Gtk.Align.END)
        body.pack_start(advanced, False, False, 0)

    @staticmethod
    def network_key(item):
        return item.get("active_uuid") or item.get("saved") or item["path"]

    def connect_wifi(self, item):
        if item["active"]:
            identity = item.get("active_uuid") or item["saved"]
            if identity:
                self.radio_request("network", identity, "Disconnecting…", lambda done: self.network.disconnect(identity, done))
            return
        if item["security"] in ("enterprise", "wep") and not item["saved"]:
            self.notify("Use Advanced Connections for this network's authentication.")
            self.advanced_connections()
            return
        def connect(password=None):
            self.notify(f"Connecting to {item['name']}…")
            self.radio_request("network", self.network_key(item), "Connecting…", lambda done: self.network.connect_network(item, password, done))
        if item["security"] in ("wpa", "sae") and not item["saved"]:
            self.prompt("Wi-Fi password", f"Password for {item['name']}", True,
                        lambda password: connect(password) if password is not None else None, secret=True)
        else:
            connect()

    def build_bluetooth(self, body, state):
        if not state["adapters"]:
            body.pack_start(label("No Bluetooth adapter was found."), False, False, 0)
            return
        for adapter in state["adapters"]:
            card = self.card(body, adapter["name"])
            powered = self.make_switch(active=adapter["powered"])
            powered.set_sensitive(("bluetooth", adapter["path"]) not in self.pending_radios)
            self.connect_control(powered, "notify::active", lambda widget, _, adapter=adapter:
                self.radio_request("bluetooth", adapter["path"], "Updating…",
                    lambda done, value=widget.get_active(): (self.bluetooth.toggle(adapter["path"], value), done(None))))
            self.row(card, "Bluetooth", powered)
            scanning = adapter.get("scanning", False)
            scan = button("Stop discovery" if scanning else "Join discovery" if adapter.get("discovering") else "Find devices",
                lambda adapter=adapter, scanning=scanning: self.scan_bluetooth(adapter, scanning))
            scan.set_sensitive(adapter["powered"])
            card.pack_start(scan, False, False, 0)
            for item in state["devices"]:
                if item["adapter"] != adapter["path"]:
                    continue
                actions = box(False, 8)
                action = "Disconnect" if item["connected"] else "Connect" if item["paired"] else "Pair"
                pending = self.pending_radios.get(("bluetooth", item["path"]))
                connect = button(pending or action, lambda item=item, action=action:
                    self.radio_request("bluetooth", item["path"], {"Pair": "Pairing…", "Connect": "Connecting…", "Disconnect": "Disconnecting…"}[action],
                        lambda done: self.bluetooth.action(item, action, done)))
                connect.set_sensitive(adapter["powered"] and not pending)
                actions.pack_start(connect, False, False, 0)
                if item["paired"]:
                    forget = button("Forget…", lambda item=item: self.prompt("Forget Bluetooth device?", f"Remove pairing with {item['name']}?", False,
                        lambda answer: self.radio_request("bluetooth", item["path"], "Removing…",
                            lambda done: self.bluetooth.action(item, "RemoveDevice", done)) if answer else None))
                    forget.set_sensitive(not pending)
                    actions.pack_start(forget, False, False, 0)
                self.row(card, item["name"], actions, pending or ("Connected" if item["connected"] else "Paired" if item["paired"] else "Not paired"))

    def scan_bluetooth(self, adapter, stopping):
        self.attempt(lambda: self.bluetooth.stop_scan() if stopping else self.bluetooth.scan(adapter["path"]))
        self.invalidate("bluetooth")
        self.refresh()

    def build_power(self):
        body = self.pages["power"]
        self.power_mode_card = self.card(body, "Power mode")
        self.power_mode_card.set_no_show_all(True)
        self.power_mode_controls = {}
        group = None
        for profile, (title, description) in core.POWER_PROFILES.items():
            control = Gtk.RadioButton.new_from_widget(group)
            group = control
            control.set_sensitive(False)
            self.row(self.power_mode_card, title, control, description)
            self.connect_control(control, "toggled", lambda widget, profile=profile:
                                 self.save_power_mode(profile) if widget.get_active() else None)
            self.power_mode_controls[profile] = control
        self.power_mode_status = label("", "dim", True)
        self.power_mode_card.pack_start(self.power_mode_status, False, False, 0)
        self.battery_card = self.card(body, "Battery")
        card = self.card(body, "Automatic lock")
        self.lock_delay = combo(core.LOCK_DELAYS.items())
        self.lock_delay.set_sensitive(False)
        self.row(card, "Lock after", self.lock_delay, "Never disables idle locking. Suspend still locks the session.")
        self.saving_lock = False
        self.connect_control(self.lock_delay, "changed", self.save_lock)
        if not self.hyprland_session:
            self.build_screen_timeout(body)
        session = self.card(body, "Session")
        controls = box(False, 10)
        controls.pack_start(button("Lock screen", lambda: self.session_action(False)), False, False, 0)
        controls.pack_start(button("Suspend…", lambda: self.prompt("Suspend device?", "The screen will lock before suspending.", False,
                            lambda answer: self.session_action(True) if answer else None)), False, False, 0)
        session.pack_start(controls, False, False, 0)

    def save_lock(self, widget):
        seconds = int(widget.get_active_id())
        self.saving_lock = True
        self.lock_delay.set_sensitive(False)
        self.invalidate("power")

        def apply():
            if self.demo:
                self.demo.lock_seconds = seconds
            else:
                core.save_lock_delay(self.hyprland_session, seconds, self.preferences)

        def finished(error=None):
            self.saving_lock = False
            self.notify(str(error) if error else "Automatic lock timer saved.", bool(error))
            self.refresh()

        self.run(apply, lambda _: finished(), finished)

    def build_screen_timeout(self, body):
        card = self.card(body, "Screen")
        self.blank_minutes = spin(0, 0, 1440)
        self.blank_minutes.set_digits(2)
        self.blank_minutes.set_sensitive(False)
        self.row(card, "Screen-off delay (minutes)", self.blank_minutes, "Minutes of inactivity. Zero keeps the display on.")
        actions = box(False, 10)
        self.blank_apply = button("Apply", self.save_blank, True)
        self.blank_apply.set_sensitive(False)
        actions.pack_end(self.blank_apply, False, False, 0)
        self.blank_restore = button("Restore defaults", lambda: self.save_blank(True))
        self.blank_restore.set_sensitive(False)
        actions.pack_start(self.blank_restore, False, False, 0)
        card.pack_start(actions, False, False, 0)
        def changed(*_):
            if not self.syncing:
                self.dirty_blank = True
                self.blank_apply.set_sensitive(True)
        self.connect_control(self.blank_minutes, "value-changed", changed)

    def update_power(self, state):
        self.update_power_profiles(state.get("power_profiles", {"available": False}))
        self.update_batteries(state["batteries"])
        if not self.saving_lock:
            self.syncing = True
            try:
                self.lock_delay.set_active_id(str(state["lock_seconds"]))
                self.lock_delay.set_sensitive(True)
            finally:
                self.syncing = False
        if not self.hyprland_session and not self.saving_blank:
            self.blank_minutes.set_sensitive(True)
            self.blank_restore.set_sensitive(True)
            if not self.dirty_blank:
                self.syncing = True
                try:
                    self.blank_minutes.set_value(state["blank_seconds"] / 60)
                finally:
                    self.syncing = False

    def update_power_profiles(self, state):
        supported = self.defaults.get("capabilities", {}).get("hasPowerProfiles", False)
        if not supported:
            self.power_mode_card.hide()
            return
        self.power_mode_card.show()
        for child in self.power_mode_card.get_children():
            child.show_all()
        if self.saving_power_mode:
            return
        self.syncing = True
        try:
            for profile, control in self.power_mode_controls.items():
                control.set_sensitive(state["available"] and profile in state.get("profiles", []))
                control.set_active(profile == state.get("active"))
            self.power_mode_status.set_text(state.get("error", "Your choice is saved and stays selected when the charger changes."))
        finally:
            self.syncing = False

    def save_power_mode(self, profile):
        if self.saving_power_mode:
            return
        self.saving_power_mode = True
        self.invalidate("power")
        for control in self.power_mode_controls.values():
            control.set_sensitive(False)
        def apply():
            if self.demo:
                self.demo.calls.append(("power-mode", profile))
                self.demo.power_profile = profile
                self.preferences.update("power_mode", profile)
            else:
                core.set_power_profile(profile, self.preferences)
        def finished(error=None):
            self.saving_power_mode = False
            if error:
                self.notify(str(error), True)
            else:
                self.notify(f"{core.POWER_PROFILES[profile][0]} mode selected.")
            self.invalidate("power")
            self.refresh()
        self.run(apply, lambda _: finished(), finished)

    def update_batteries(self, items):
        for child in self.battery_card.get_children()[1:]:
            self.battery_card.remove(child)
        if not items:
            self.battery_card.pack_start(label("No battery was detected.", "dim"), False, False, 0)
        for item in items:
            suffix = f"Charge limit: {item['charge_limit']}%" if item["charge_limit"] else None
            self.row(self.battery_card, item["name"], label(f"{item['capacity']}% · {item['status']}"), suffix)
        self.battery_card.show_all()

    def save_blank(self, restore=False):
        if self.saving_blank:
            return
        seconds = self.defaults.get("display", {}).get("blankAfterSeconds", 0) if restore else round(self.blank_minutes.get_value() * 60)
        self.saving_blank = True
        self.invalidate("power")
        self.blank_minutes.set_sensitive(False)
        self.blank_apply.set_sensitive(False)
        self.blank_restore.set_sensitive(False)
        def apply():
            self.command("xset", "+dpms")
            self.command("xset", "dpms", 0, 0, seconds)
            self.preferences.update("blank_seconds", None if restore else seconds)
        def finished(_, error=False):
            self.saving_blank = False
            self.blank_minutes.set_sensitive(True)
            self.blank_restore.set_sensitive(True)
            if error:
                self.notify(str(_), True)
                self.blank_apply.set_sensitive(self.dirty_blank)
            else:
                self.dirty_blank = False
                self.syncing = True
                try:
                    self.blank_minutes.set_value(seconds / 60)
                finally:
                    self.syncing = False
                self.notify("Screen-off timer saved.")
            self.invalidate("power")
            self.refresh()
        self.run(apply, finished, lambda error: finished(error, True))

    def session_action(self, suspend):
        if self.demo:
            self.demo.calls.append(("session", "suspend" if suspend else "lock"))
            return
        def apply():
            if suspend and self.defaults.get("suspendCommand"):
                result = subprocess.run([self.defaults["suspendCommand"]], capture_output=True, text=True, timeout=15)
                if result.returncode:
                    raise SettingsError(result.stderr.strip() or "Suspend could not be started.")
                return
            lock = self.defaults.get("lockCommand")
            if not lock:
                raise SettingsError("Activate the Blix configuration before using session controls.")
            result = subprocess.run([lock], capture_output=True, text=True, timeout=15)
            if result.returncode:
                raise SettingsError(result.stderr.strip() or "Could not lock the screen; suspend was canceled.")
            if suspend:
                self.command("systemctl", "suspend")
        self.run(apply)

    def build_input(self, devices, keyboard_state):
        drafts = {key: {name: widget.get_value() if name == "speed" else widget.get_active()
                       for name, widget in controls.items()}
                  for key, (_, controls) in getattr(self, "input_controls", {}).items() if key in self.dirty_inputs}
        keyboard_draft = {"delay": self.repeat_delay.get_value_as_int(), "rate": self.repeat_rate.get_value_as_int()} if (
            self.dirty_keyboard and hasattr(self, "repeat_delay")) else keyboard_state
        body = self.clear("input")
        self.input_controls = {}
        self.dirty_inputs.intersection_update(device["key"] for device in devices)
        if not devices:
            body.pack_start(label("No configurable libinput pointing devices were found.", "dim", True), False, False, 0)
        for device in devices:
            card = self.card(body, device["name"])
            values = {**device, **drafts.get(device["key"], {})}
            speed = slider(-1, 1, 0.05)
            speed.set_digits(2)
            speed.set_value(values["speed"])
            self.row(card, "Pointer speed", speed)
            controls = {"speed": speed}
            for key, title in (("natural", "Natural scrolling"), ("tapping", "Tap to click")):
                if device[key] is not None:
                    widget = self.make_switch(active=values[key])
                    controls[key] = widget
                    self.row(card, title, widget)
            self.input_controls[device["key"]] = (device, controls)
            actions = box(False, 10)
            apply = button("Apply", lambda device=device: self.save_input(device, False), True)
            apply.set_sensitive(device["key"] in self.dirty_inputs and device["key"] not in self.pending_inputs)
            actions.pack_end(apply, False, False, 0)
            restore = button("Restore defaults", lambda device=device: self.save_input(device, True))
            restore.set_sensitive(device["key"] not in self.pending_inputs)
            actions.pack_start(restore, False, False, 0)
            card.pack_start(actions, False, False, 0)
            def changed(*_, key=device["key"], apply=apply):
                self.dirty_inputs.add(key)
                apply.set_sensitive(key not in self.pending_inputs)
            for name, widget in controls.items():
                widget.set_sensitive(device["key"] not in self.pending_inputs)
                self.connect_control(widget, "value-changed" if name == "speed" else "notify::active", changed)
        keyboard = self.card(body, "Keyboard repeat")
        self.repeat_delay = spin(keyboard_draft["delay"], 0, max(2000, keyboard_draft["delay"]), 25)
        self.repeat_rate = spin(keyboard_draft["rate"], 1, max(100, keyboard_draft["rate"]))
        self.row(keyboard, "Initial delay (ms)", self.repeat_delay, "Milliseconds before a held key starts repeating.")
        self.row(keyboard, "Repeat rate (keys/s)", self.repeat_rate, "Characters per second.")
        actions = box(False, 10)
        self.keyboard_apply = button("Apply", self.save_keyboard, True)
        self.keyboard_apply.set_sensitive(self.dirty_keyboard and not self.saving_keyboard)
        actions.pack_end(self.keyboard_apply, False, False, 0)
        self.keyboard_restore = button("Restore defaults", lambda: self.save_keyboard(True))
        self.keyboard_restore.set_sensitive(not self.saving_keyboard)
        actions.pack_start(self.keyboard_restore, False, False, 0)
        keyboard.pack_start(actions, False, False, 0)
        def keyboard_changed(*_):
            if not self.syncing:
                self.dirty_keyboard = True
                self.keyboard_apply.set_sensitive(not self.saving_keyboard)
        for widget in (self.repeat_delay, self.repeat_rate):
            widget.set_sensitive(not self.saving_keyboard)
            self.connect_control(widget, "value-changed", keyboard_changed)
        body.show_all()

    def save_input(self, device, restore):
        if device["key"] in self.pending_inputs:
            return
        controls = self.input_controls[device["key"]][1]
        values = self.defaults.get("input", {}).get("touchpad" if device["touchpad"] else "mouse", {"speed": 0, "natural": True}) if restore else {
            key: widget.get_value() if key == "speed" else widget.get_active() for key, widget in controls.items()}
        values = {key: value for key, value in values.items() if key in controls}
        self.pending_inputs.add(device["key"])
        self.invalidate("input")
        self.refresh()
        def apply():
            if self.demo:
                self.demo.calls.append(("input", device["key"], values))
                next(item for item in self.demo.devices if item["key"] == device["key"]).update(values)
            else:
                if self.hyprland_session:
                    return hyprland.save_input(device, values, restore, self.preferences)
                live = next((item for item in core.input_devices() if item["key"] == device["key"]), None)
                if not live:
                    raise SettingsError("This pointing device was disconnected.")
                core.set_input(live, values)
            saved = self.preferences.read().get("input_devices", {})
            saved.pop(device["key"], None) if restore else saved.update({device["key"]: values})
            self.preferences.update("input_devices", saved or None)
        def finished(_, error=False):
            self.pending_inputs.discard(device["key"])
            if error:
                self.notify(str(_), True)
            else:
                self.dirty_inputs.discard(device["key"])
                self.notify("Pointing-device settings saved.")
            self.invalidate("input")
            self.refresh()
        self.run(apply, finished, lambda error: finished(error, True))

    def save_keyboard(self, restore=False):
        if self.saving_keyboard:
            return
        value = self.defaults.get("keyboard", {"delay": 200, "rate": 50}) if restore else {
            "delay": self.repeat_delay.get_value_as_int(), "rate": self.repeat_rate.get_value_as_int()}
        self.saving_keyboard = True
        self.invalidate("input")
        for widget in (self.repeat_delay, self.repeat_rate, self.keyboard_apply, self.keyboard_restore):
            widget.set_sensitive(False)
        def apply():
            if self.hyprland_session and not self.demo:
                return hyprland.save_keyboard(value, restore, self.preferences)
            self.command("xset", "r", "rate", value["delay"], value["rate"])
            self.preferences.update("keyboard", None if restore else value)
        def finished(_, error=False):
            self.saving_keyboard = False
            if error:
                self.notify(str(_), True)
            else:
                self.dirty_keyboard = False
                self.notify("Keyboard repeat saved.")
            self.invalidate("input")
            self.refresh()
        self.run(apply, finished, lambda error: finished(error, True))

    def build_shortcuts(self, values):
        if self.last_models.get("shortcuts") == values:
            return
        self.last_models["shortcuts"] = values
        query = self.shortcut_search.get_text() if hasattr(self, "shortcut_search") else ""
        body = self.clear("shortcuts")
        card = self.card(body)
        search = self.shortcut_search = Gtk.SearchEntry(placeholder_text="Filter shortcuts…")
        card.pack_start(search, False, False, 0)
        shortcuts = values + [("Ctrl + F", "Search settings (in this app)"), ("F5", "Refresh devices (in this app)"),
                              ("Escape", "Clear search / close settings")]
        rows = []
        for key, title in shortcuts:
            content = box(False, 20)
            content.pack_start(label(title, wrap=True), True, True, 0)
            content.pack_end(label(key, "dim"), False, False, 0)
            card.pack_start(content, False, False, 0)
            rows.append((content, (key + " " + title).lower()))
        search.connect("search-changed", lambda widget: [row.set_visible(widget.get_text().lower() in text) for row, text in rows])
        body.show_all()
        search.set_text(query)

    def build_timezone(self):
        self.zones = []
        self.timezone_card = self.card(self.pages["timezone"])
        self.current_zone = label("Loading…")
        self.row(self.timezone_card, "Current time zone", self.current_zone)
        self.zone_search = Gtk.SearchEntry(placeholder_text="Search by city or region…")
        self.zone_search.connect("search-changed", self.filter_zones)
        self.timezone_card.pack_start(self.zone_search, False, False, 0)
        self.zone_choice = combo([])
        self.zone_apply = button("Apply", self.apply_timezone, suggested=True)
        self.zone_apply.set_sensitive(False)
        self.zone_choice.connect("changed", self.zone_changed)
        self.row(self.timezone_card, "New time zone", self.zone_choice)
        self.zone_apply.set_halign(Gtk.Align.END)
        self.timezone_card.pack_start(self.zone_apply, False, False, 0)

    def read_timezone(self):
        if self.demo:
            return self.demo.timezone, ["America/New_York", "Asia/Tokyo", "Europe/London", "UTC"]
        current = core.command("timedatectl", "show", "--property=Timezone", "--value").strip()
        return current, self.zones or core.command("timedatectl", "list-timezones").splitlines()

    def update_timezone(self, current, zones):
        previous = self.current_zone.get_text()
        self.current_zone.set_text(current)
        if not self.zones:
            self.zones = zones
            self.filter_zones()
        elif self.zone_choice.get_active_id() == previous and not self.zone_search.get_text():
            self.zone_choice.set_active_id(current)
        self.zone_changed()

    def filter_zones(self, *_):
        query = self.zone_search.get_text().strip().casefold().replace(" ", "_")
        matches = [(zone, zone.replace("_", " ")) for zone in self.zones if query in zone.casefold()]
        update_combo(self.zone_choice, matches, None if query else self.current_zone.get_text())
        self.zone_choice.set_sensitive(bool(matches))
        self.zone_changed()

    def zone_changed(self, *_):
        zone = self.zone_choice.get_active_id()
        self.zone_apply.set_sensitive(bool(zone and zone != self.current_zone.get_text()))

    def apply_timezone(self):
        zone = self.zone_choice.get_active_id()
        if zone not in self.zones:
            return
        self.timezone_card.set_sensitive(False)
        self.invalidate("timezone")

        def apply():
            if self.demo:
                self.demo.timezone = zone
            else:
                core.command("timedatectl", "set-timezone", zone, timeout=120)

        def finished(error=None):
            self.timezone_card.set_sensitive(True)
            if error:
                self.notify(str(error), True)
            else:
                self.update_timezone(zone, self.zones)
                self.notify(f"Time zone set to {zone}.")
            self.refresh()

        self.run(apply, lambda _: finished(), finished)

    def build_about(self, values=None):
        values = values if values is not None else self.demo.snapshot("about") if self.demo else core.system_info()
        model = repr(values)
        if self.last_models.get("about") == model:
            return
        self.last_models["about"] = model
        body = self.clear("about")
        card = self.card(body)
        for key, value in values:
            text = label(value, "dim", True)
            text.set_selectable(True)
            self.row(card, key, text)
        body.pack_start(label("Nix provides the defaults. Display and input choices are saved for your user; audio, connections and pairing are remembered by their services.", "dim", True), False, False, 0)
        body.show_all()

    def close_window(self, *_):
        if self.closed:
            return False
        if self.nightlight_timer is not None:
            GLib.source_remove(self.nightlight_timer)
            self.nightlight_timer = None
        self.nightlight_pending = None
        self.closed = True
        if self.poll is not None:
            GLib.source_remove(self.poll)
            self.poll = None
        for source in self.pending_sliders.values():
            GLib.source_remove(source)
        self.pending_sliders.clear()
        self.stop_meter()
        if self.preview and self.preview.stdin:
            self.preview.stdin.close()
        if self.bluetooth:
            self.bluetooth.close()
        for dialog in self.dialogs[:]:
            dialog.response(Gtk.ResponseType.CANCEL)
        self.executor.shutdown(wait=False, cancel_futures=True)
        return False


class Application(Gtk.Application):
    def __init__(self, demo=False):
        app_id = "org.blix.Settings" + (".Hyprland" if core.hyprland_session() else ".I3")
        super().__init__(application_id=app_id + (".Preview" if demo else ""),
                         flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE)
        self.demo = demo
        self.window = None

    def do_activate(self):
        if self.window is None or self.window.closed:
            self.window = Window(self, self.demo)
        self.window.present()

    def do_command_line(self, command_line):
        self.activate()
        arguments = command_line.get_arguments()
        if len(arguments) > 1:
            self.window.select_page(arguments[1])
        return 0

    def do_shutdown(self):
        if self.window:
            self.window.close_window()
        Gtk.Application.do_shutdown(self)
