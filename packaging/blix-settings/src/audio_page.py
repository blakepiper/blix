"""Audio settings page behavior."""
import array
import math
from pathlib import Path
import subprocess
import threading

from gi.repository import GLib, Gtk

import core
from widgets import box, button, combo, label, slider, update_combo


class AudioPage:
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
