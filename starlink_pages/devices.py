"""The panel on the management page that lists the devices on your network."""

import ipaddress
import threading
import time
from dataclasses import replace

from gi.repository import GLib, Gtk

from starlink_core.devices import (
    ScanError, find_services, load_devices, merge, save_devices, scan,
)
from starlink_pages.style import GRAY


class DevicesPanel(Gtk.Box):
    def __init__(self):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        self.get_style_context().add_class("panel")

        top = Gtk.Box(spacing=12)
        title = Gtk.Label(xalign=0)
        title.set_markup("<b>Devices on your network</b>")
        top.pack_start(title, True, True, 0)
        self.spinner = Gtk.Spinner()
        top.pack_start(self.spinner, False, False, 0)
        self.scan_button = soft_button("Scan", self.start_scan)
        top.pack_start(self.scan_button, False, False, 0)
        self.pack_start(top, False, False, 0)

        self.message = Gtk.Label(xalign=0, wrap=True)
        self.pack_start(self.message, False, False, 0)
        self.rows = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.pack_start(self.rows, False, False, 0)

        self.services = {}  # what we found when looking closer, by MAC address
        self.devices = []
        try:
            self.devices = load_devices()
            self.message.set_text("Find everything connected to your network, on any router.")
        except ScanError as error:
            # Scanning would save over the file, so leave it alone until it's fixed
            self.message.set_text(f"Your saved device names have a problem: {error}.")
            self.scan_button.set_sensitive(False)
        self.show_rows()

    def in_background(self, work, when_done):
        """Run `work` without freezing the window, then give its result to `when_done`."""
        def run():
            try:
                result, problem = work(), ""
            except ScanError as error:
                result, problem = None, str(error)
            GLib.idle_add(finish, result, problem)

        def finish(result, problem):
            self.spinner.stop()
            self.set_buttons(True)
            if problem:
                self.message.set_text(f"That didn't work: {problem}.")
            else:
                when_done(result)
            return False

        self.spinner.start()
        self.set_buttons(False)  # one job at a time
        threading.Thread(target=run, daemon=True).start()

    def set_buttons(self, on):
        self.scan_button.set_sensitive(on)
        self.rows.set_sensitive(on)

    def start_scan(self, button):
        self.message.set_text("Scanning. This can take a minute.")
        self.in_background(scan, self.scan_done)

    def scan_done(self, found):
        self.devices = merge(self.devices, found, time.time())
        new = sum(device.is_new for device in self.devices)
        text = f"{len(found)} devices on your network"
        self.message.set_text(text + (f", {new} of them new." if new else "."))
        self.save()
        self.show_rows()

    def look_closer(self, button, device):
        self.message.set_text(f"Checking what {device.name} offers. This can take a minute.")

        def done(services):
            self.services[device.mac] = ", ".join(services) or "no open services found"
            self.message.set_text(f"Checked {device.name}.")
            self.show_rows()

        self.in_background(lambda: find_services(device.ip), done)

    def rename(self, device, name):
        self.devices = [
            replace(other, given_name=name) if other.mac == device.mac else other
            for other in self.devices
        ]
        self.save()
        self.show_rows()

    def save(self):
        try:
            save_devices(self.devices)
        except OSError as error:
            self.message.set_text(f"Couldn't save your devices: {error.strerror}.")

    def show_rows(self):
        for old in self.rows.get_children():
            old.destroy()
        latest_scan = max((device.last_seen for device in self.devices), default=0)
        # New devices first, then those here now, each in order of address
        for device in sorted(self.devices, key=lambda d: (
            not d.is_new, d.last_seen != latest_scan, address_order(d.ip),
        )):
            self.rows.pack_start(self.make_row(device, latest_scan), False, False, 0)
        self.rows.show_all()

    def make_row(self, device, latest_scan):
        here = device.last_seen == latest_scan
        row = Gtk.Box(spacing=6)
        name = GLib.markup_escape_text(device.name)
        facts = [device.ip]
        if device.maker and device.maker != device.name:
            facts.append(device.maker)
        if not here:
            facts.append("not found in the last scan")
        if device.mac in self.services:
            facts.append(self.services[device.mac])
        badge = "  <span color='#fbbf24' size='small'>NEW</span>" if device.is_new else ""
        if device.is_paused and here:
            badge += "  <span color='#f87171' size='small'>PAUSED</span>"
        label = Gtk.Label(xalign=0, wrap=True)
        label.set_markup(
            f"{name}{badge}\n"
            f"<span color='{GRAY}' size='small'>{GLib.markup_escape_text(', '.join(facts))}</span>"
        )
        label.set_opacity(1 if here else 0.5)
        label.set_tooltip_text(f"MAC address {device.mac}")
        row.pack_start(label, True, True, 0)

        def edit(button):
            """Swap the label for a text box. Enter saves, Escape cancels."""
            entry = Gtk.Entry(text=device.given_name, placeholder_text=device.name)
            entry.connect("activate", lambda entry: self.rename(device, entry.get_text().strip()))
            entry.connect("key-press-event", cancel_on_escape, self.show_rows)
            for child in row.get_children():
                child.hide()
            row.pack_start(entry, True, True, 0)
            row.pack_start(soft_button("Save", lambda button: entry.activate()), False, False, 0)
            entry.show()
            row.get_children()[-1].show()
            entry.grab_focus()

        row.pack_start(soft_button("Rename", edit), False, False, 0)
        if here:
            row.pack_start(soft_button("Look closer", self.look_closer, device), False, False, 0)
        return row


def soft_button(text, when_clicked, *extra):
    button = Gtk.Button(label=text)
    button.get_style_context().add_class("soft")
    button.set_valign(Gtk.Align.CENTER)
    button.connect("clicked", when_clicked, *extra)
    return button


def cancel_on_escape(entry, event, cancel):
    if event.keyval == 0xFF1B:  # the Escape key
        GLib.idle_add(cancel)
        return True
    return False


def address_order(ip):
    """Sort 192.168.1.9 before 192.168.1.10, which plain text sorting gets wrong."""
    try:
        return int(ipaddress.ip_address(ip))
    except ValueError:
        return 0
