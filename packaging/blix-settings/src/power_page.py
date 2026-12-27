"""Power settings page behavior."""
import subprocess

from gi.repository import Gtk

import core
from core import SettingsError
from widgets import box, button, combo, label, spin


class PowerPage:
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
