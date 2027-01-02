"""The management page: one panel for each tool. Some aren't built yet."""

from gi.repository import Gtk

from starlink_pages.speedtest import SpeedTestPanel
from starlink_pages.style import GRAY

NOT_BUILT_YET = [
    ("Devices on your network", "Find and name everything connected, and spot new devices."),
    ("Pause internet access", "Pause a device by hand or on a schedule, like an Xbox after 8 PM."),
]


class ManagementPage(Gtk.Box):
    def __init__(self):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.get_style_context().add_class("page")
        column = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=16, margin=16)
        self.pack_start(column, True, True, 0)

        title = Gtk.Label(xalign=0)
        title.set_markup("<b>MANAGEMENT</b>")
        column.pack_start(title, False, False, 0)
        column.pack_start(SpeedTestPanel(), False, False, 0)
        for name, description in NOT_BUILT_YET:
            column.pack_start(self.make_panel(name, description), False, False, 0)

    def make_panel(self, name, description):
        panel = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        panel.get_style_context().add_class("panel")
        for markup in (
            f"<b>{name}</b>",
            description,
            f"<span color='{GRAY}' size='small'>Not built yet</span>",
        ):
            label = Gtk.Label(xalign=0, wrap=True)
            label.set_markup(markup)
            panel.pack_start(label, False, False, 0)
        return panel
