from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import subprocess
import tempfile

import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, GdkPixbuf, Gio, GLib, Gtk

import core
import hyprland
import reference
from widgets import AnimatedSwitch, box, button, combo, label, update_combo
from demo import Demo, DemoPreferences, DemoRadio
from display_page import DisplayPage
from audio_page import AudioPage
from power_page import PowerPage
from input_page import InputPage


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


class Window(DisplayPage, AudioPage, PowerPage, InputPage, Gtk.ApplicationWindow):
    def __init__(self, application, demo=False):
        Gtk.ApplicationWindow.__init__(self, application=application, title="Blix Settings")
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
                function = lambda: reference.shortcut_reference(None if self.demo else self.defaults.get("shortcutsFile"))
            done = lambda value, _: self.build_shortcuts(value)
        elif page == "timezone" and self.timezone_card.get_sensitive():
            function = self.read_timezone
            done = lambda value, _: self.update_timezone(*value)
        elif page == "about":
            function = (lambda: self.demo.snapshot("about")) if self.demo else self.system_info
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

    def system_info(self):
        return reference.system_info("Hyprland" if self.hyprland_session else "i3")

    def build_about(self, values=None):
        values = values if values is not None else self.demo.snapshot("about") if self.demo else self.system_info()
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
