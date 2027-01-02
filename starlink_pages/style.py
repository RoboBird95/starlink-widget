"""Pieces that more than one page uses, so they all look alike."""

from gi.repository import GLib, Gtk

from starlink_core.dish import Connection

GRAY = "#9ca3af"
COLORS = {
    Connection.ONLINE: "#4ade80",  # green
    Connection.NO_INTERNET: "#fbbf24",  # amber
    Connection.UNREACHABLE: "#f87171",  # red
}


def big(name, value, unit):
    """A large number with a small title above it."""
    return (
        f"<span color='{GRAY}' size='small'>{name}</span>\n"
        f"<span size='xx-large' weight='bold'>{value}</span> "
        f"<span color='{GRAY}' size='small'>{unit}</span>"
    )


def connection_markup(status):
    """A coloured dot, the connection state, and the reason if there is one."""
    text = status.connection.value
    if status.reason:
        text += f" ({status.reason})"
    color = COLORS[status.connection]
    return f"<span color='{color}'>●</span> {GLib.markup_escape_text(text)}"


def number(value, digits=0):
    """A value ready to show, or a dash if we don't know it."""
    return "–" if value is None else f"{value:.{digits}f}"


class Graph(Gtk.Box):
    """A titled line graph. A None value leaves a gap in the line."""

    def __init__(self, title, unit):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.get_style_context().add_class("panel")
        self.title, self.unit, self.values = title, unit, []
        self.label = Gtk.Label(xalign=0)
        self.pack_start(self.label, False, False, 0)
        self.area = Gtk.DrawingArea(has_tooltip=True)
        self.area.set_size_request(-1, 60)
        self.area.connect("draw", self.draw)
        self.area.connect("query-tooltip", self.point_at)
        self.pack_start(self.area, True, True, 0)

    def set_values(self, values):
        self.values = values
        known = [value for value in values if value is not None]
        peak = f"Peak: {max(known):.1f} {self.unit}" if known else "No readings yet"
        self.label.set_markup(f"{self.title}  <span color='{GRAY}' size='small'>{peak}</span>")
        self.area.queue_draw()

    def draw(self, area, cr):
        known = [value for value in self.values if value is not None]
        if len(self.values) < 2 or not known:
            return
        width, height = area.get_allocated_width(), area.get_allocated_height()
        step = width / (len(self.values) - 1)
        peak = max(max(known), 1)

        cr.set_source_rgba(1, 1, 1, 0.15)  # a faint line at zero
        cr.set_line_width(1)
        cr.move_to(0, height - 1.5)
        cr.line_to(width, height - 1.5)
        cr.stroke()

        cr.set_source_rgb(0.77, 0.71, 0.99)
        cr.set_line_width(1.5)
        for place, value in enumerate(self.values):
            if value is None:
                cr.new_sub_path()  # lift the pen, so the next point starts a new line
            else:
                cr.line_to(place * step, height - 2 - (height - 4) * value / peak)
        cr.stroke()

    def point_at(self, area, x, y, keyboard, tooltip):
        """Show the value under the mouse."""
        if len(self.values) < 2:
            return False
        place = round(x / area.get_allocated_width() * (len(self.values) - 1))
        value = self.values[min(max(place, 0), len(self.values) - 1)]
        tooltip.set_text("No reading" if value is None else f"{value:.1f} {self.unit}")
        return True
