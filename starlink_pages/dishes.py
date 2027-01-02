"""The panel on the management page for adding and removing dishes."""

from gi.repository import GLib, Gtk

from starlink_core.monitor import SiteLog
from starlink_core.sites import new_site, save_sites
from starlink_pages.style import COLORS, GRAY


class DishesPanel(Gtk.Box):
    def __init__(self, logs, sites_problem, when_changed):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        self.get_style_context().add_class("panel")
        self.logs = logs  # the same list the rest of the app uses
        self.when_changed = when_changed
        self.states = {}  # the label showing each dish's state

        title = Gtk.Label(xalign=0)
        title.set_markup("<b>Dishes</b>")
        self.pack_start(title, False, False, 0)
        self.rows = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.pack_start(self.rows, False, False, 0)

        form = Gtk.Box(spacing=6)
        self.name = Gtk.Entry(placeholder_text="Name, like Cabin", width_chars=14)
        self.address = Gtk.Entry(placeholder_text="Address, like 10.0.0.5", width_chars=18)
        add = Gtk.Button(label="Add dish")
        add.get_style_context().add_class("soft")
        add.connect("clicked", self.add_dish)
        for entry in (self.name, self.address):
            entry.connect("activate", self.add_dish)  # pressing Enter adds it too
            form.pack_start(entry, True, True, 0)
        form.pack_start(add, False, False, 0)
        self.pack_start(form, False, False, 0)

        self.message = Gtk.Label(xalign=0, wrap=True)
        self.pack_start(self.message, False, False, 0)

        self.can_edit = not sites_problem
        if sites_problem:
            # Saving now would wipe out the list they were trying to write
            form.set_sensitive(False)
            self.message.set_text(f"Fix this first, then restart the widget:\n{sites_problem}")
        else:
            self.message.set_text("A dish at another site needs a VPN or similar to reach it.")
        self.show_rows()

    def add_dish(self, widget):
        try:
            site = new_site(
                self.name.get_text(), self.address.get_text(), [log.site for log in self.logs]
            )
        except ValueError as problem:
            self.message.set_text(str(problem))
            return
        if self.change(self.logs + [SiteLog(site)]):
            self.name.set_text("")
            self.address.set_text("")
            self.message.set_text(f"Added {site.name}.")

    def remove_dish(self, button, log):
        if self.change([other for other in self.logs if other is not log]):
            self.message.set_text(f"Removed {log.site.name}.")

    def change(self, new_logs):
        """Save the new list first, and only then use it. Returns whether it worked."""
        try:
            save_sites([log.site for log in new_logs])
        except OSError as error:
            self.message.set_text(f"Couldn't save the list: {error.strerror}.")
            return False
        self.logs[:] = new_logs  # [:] changes the shared list, so every page sees it
        self.show_rows()
        self.when_changed()
        return True

    def show_rows(self):
        for old in self.rows.get_children():
            old.destroy()
        self.states = {}
        for log in self.logs:
            row = Gtk.Box(spacing=12)
            self.states[log] = Gtk.Label(xalign=0)
            row.pack_start(self.states[log], True, True, 0)
            remove = Gtk.Button(label="Remove")
            remove.get_style_context().add_class("soft")
            remove.get_accessible().set_name(f"Remove {log.site.name}")
            remove.connect("clicked", self.remove_dish, log)
            # The app always needs at least one dish
            remove.set_sensitive(self.can_edit and len(self.logs) > 1)
            row.pack_start(remove, False, False, 0)
            self.rows.pack_start(row, False, False, 0)
            self.refresh(log)
        self.rows.show_all()

    def refresh(self, log):
        """Call this when a dish has a new reading."""
        color = COLORS[log.latest.connection] if log.latest else GRAY
        state = log.latest.connection.value if log.latest else "Checking"
        name = GLib.markup_escape_text(log.site.name)
        details = GLib.markup_escape_text(f"{log.site.address}, {state}")
        self.states[log].set_markup(
            f"<span color='{color}'>●</span> {name}  "
            f"<span color='{GRAY}' size='small'>{details}</span>"
        )
