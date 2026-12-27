"""Input settings page behavior."""
import core
import hyprland
from core import SettingsError
from widgets import box, button, label, slider, spin


class InputPage:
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
