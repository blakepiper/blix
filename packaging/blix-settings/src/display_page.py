"""Display settings page behavior."""
import json
import math
from pathlib import Path
import subprocess
import time

from gi.repository import GLib, Gtk

import core
import hyprland
from core import SettingsError
from widgets import box, button, combo, label, slider, spin, update_combo


class DisplayPage:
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
