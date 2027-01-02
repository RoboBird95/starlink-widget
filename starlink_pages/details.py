"""The larger dashboard: everything we know about one dish, with a picker for the rest."""

from gi.repository import GLib, Gtk

from starlink_core.dish import Connection
from starlink_pages.style import GRAY, Graph, big, connection_markup, number


class DetailsPage(Gtk.ScrolledWindow):
    def __init__(self, logs, sites_problem=""):
        super().__init__(hscrollbar_policy=Gtk.PolicyType.NEVER)
        self.get_style_context().add_class("page")
        self.chosen = logs[0]  # the dish on screen

        column = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=16, margin=16)
        self.add(column)

        if sites_problem:
            text = f"There's a mistake in your site list, so only the home dish is shown.\n{sites_problem}"
            column.pack_start(Gtk.Label(label=text, xalign=0, wrap=True), False, False, 0)

        self.picker_space = Gtk.Box()
        column.pack_start(self.picker_space, False, False, 0)

        self.status_label = Gtk.Label(xalign=0, wrap=True)
        column.pack_start(self.status_label, False, False, 0)

        # Eight numbers, in two rows of four
        self.grid = Gtk.Grid(row_spacing=16, column_spacing=24, column_homogeneous=True)
        self.stats = []
        for place in range(8):
            label = Gtk.Label(xalign=0)
            self.grid.attach(label, place % 4, place // 4, 1, 1)
            self.stats.append(label)
        column.pack_start(self.grid, False, False, 0)

        self.alerts_label = Gtk.Label(xalign=0, wrap=True)
        column.pack_start(self.alerts_label, False, False, 0)

        self.download = Graph("Download", "Mb/s")
        self.upload = Graph("Upload", "Mb/s")
        self.latency = Graph("Latency", "ms")
        for graph in (self.download, self.upload, self.latency):
            column.pack_start(graph, True, True, 0)

        note = "Graphs start when the app does and keep the last 15 minutes."
        small_note = Gtk.Label(xalign=0)
        small_note.set_markup(f"<span color='{GRAY}' size='small'>{note}</span>")
        column.pack_start(small_note, False, False, 0)

        self.show_dishes(logs)

    def show_dishes(self, logs):
        """Call this when the list of dishes changes."""
        if self.chosen not in logs:
            self.chosen = logs[0]
        for old_picker in self.picker_space.get_children():
            old_picker.destroy()
        if len(logs) > 1:  # with one dish there's nothing to pick
            self.picker_space.pack_start(self.make_picker(logs), False, False, 0)
        self.picker_space.show_all()
        self.refresh(self.chosen)

    def make_picker(self, logs):
        """A row of buttons, one for each dish. Only one can be pressed in at a time."""
        picker = Gtk.Box()
        picker.get_style_context().add_class("linked")
        first = None
        for log in logs:
            button = Gtk.RadioButton.new_with_label_from_widget(first, log.site.name)
            button.set_mode(False)  # look like a button, not a round dot
            button.get_style_context().add_class("soft")
            picker.pack_start(button, False, False, 0)
            first = first or button
            if log is self.chosen:
                button.set_active(True)
            button.connect("toggled", self.choose, log)
        return picker

    def choose(self, button, log):
        if button.get_active():
            self.chosen = log
            self.refresh(log)

    def refresh(self, log):
        """Call this when a dish has a new reading. Ignores dishes not on screen."""
        if log is not self.chosen:
            return
        status = log.latest
        name = GLib.markup_escape_text(log.site.name)
        if status is None:
            self.status_label.set_markup(f"<b>{name}</b>\nWaiting for the first reading")
        else:
            text = f"<b>{name}</b>\n{connection_markup(status)}"
            if log.wrong_dish:
                text += "\nThis isn't the dish you expected at this site."
            self.status_label.set_markup(text)
        self.show_numbers(status)

        statuses = [reading.status for reading in log.readings]
        self.download.set_values([s.download_mbps for s in statuses])
        self.upload.set_values([s.upload_mbps for s in statuses])
        self.latency.set_values([s.latency_ms for s in statuses])

    def show_numbers(self, status):
        answered = status is not None and status.connection is not Connection.UNREACHABLE
        self.grid.set_opacity(1 if answered else 0.3)
        if not answered:
            for label, name in zip(self.stats, (
                "Download", "Upload", "Latency", "Uptime",
                "Obstructed", "Dropped pings", "Cable speed", "Software update",
            )):
                label.set_markup(big(name, "–", ""))
            self.alerts_label.set_text("")
            return

        uptime_days = None if status.uptime_s is None else status.uptime_s / 86400
        numbers = [
            ("Download", number(status.download_mbps, 1), "Mb/s"),
            ("Upload", number(status.upload_mbps, 1), "Mb/s"),
            ("Latency", number(status.latency_ms), "ms"),
            ("Uptime", number(uptime_days, 1), "Days"),
            ("Obstructed", number(status.obstructed_percent, 1), "%"),
            ("Dropped pings", number(status.ping_drop_percent, 1), "%"),
            ("Cable speed", number(status.ethernet_mbps), "Mb/s"),
            ("Software update", GLib.markup_escape_text(status.update_state.capitalize() or "–"), ""),
        ]
        for label, (name, value, unit) in zip(self.stats, numbers):
            label.set_markup(big(name, value, unit))

        if status.alerts:
            self.alerts_label.set_text("⚠ Alerts: " + ", ".join(status.alerts))
        else:
            self.alerts_label.set_text("No active alerts")
