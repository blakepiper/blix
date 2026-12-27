"""Shared GTK controls for Blix Settings."""
import math

import gi
gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk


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
