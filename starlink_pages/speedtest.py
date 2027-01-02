"""The speed test panel on the management page."""

import threading
import time

from gi.repository import GLib, Gtk

from starlink_core.speedtest import SpeedTestError, load_results, run_test, save_result
from starlink_pages.style import GRAY, big

SHOWN = 5  # how many past results to list


class SpeedTestPanel(Gtk.Box):
    def __init__(self):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        self.get_style_context().add_class("panel")

        top = Gtk.Box(spacing=12)
        title = Gtk.Label(xalign=0)
        title.set_markup("<b>Speed test</b>")
        top.pack_start(title, True, True, 0)
        self.spinner = Gtk.Spinner()
        top.pack_start(self.spinner, False, False, 0)
        self.button = Gtk.Button(label="Run test")
        self.button.get_style_context().add_class("soft")
        self.button.connect("clicked", self.start)
        top.pack_start(self.button, False, False, 0)
        self.pack_start(top, False, False, 0)

        self.message = Gtk.Label(xalign=0, wrap=True)
        self.pack_start(self.message, False, False, 0)

        self.numbers = Gtk.Box(spacing=24, homogeneous=True)
        self.download, self.upload, self.latency = (Gtk.Label(xalign=0) for _ in range(3))
        for label in (self.download, self.upload, self.latency):
            self.numbers.pack_start(label, True, True, 0)
        self.pack_start(self.numbers, False, False, 0)

        self.past = Gtk.Grid(column_spacing=24, row_spacing=4)
        self.pack_start(self.past, False, False, 0)

        self.results = load_results()
        self.show_results()

    def start(self, button):
        self.button.set_sensitive(False)  # one test at a time
        self.spinner.start()
        self.message.set_text("Testing. This takes about half a minute.")
        threading.Thread(target=self.run, daemon=True).start()

    def run(self):
        """Runs in the background, so the window keeps working during the test."""
        try:
            result, problem = run_test(), ""
        except SpeedTestError as error:
            result, problem = None, str(error)
        if result:
            try:
                save_result(result)
            except OSError:
                problem = "Couldn't save this result to the history."
        GLib.idle_add(self.finish, result, problem)

    def finish(self, result, problem):
        self.spinner.stop()
        self.button.set_sensitive(True)
        if result:
            self.results.append(result)
            self.show_results()
            if problem:
                self.message.set_text(problem)
        else:
            text = f"The test didn't finish: {problem}."
            if self.results:
                text += " This is your last result:"
            self.message.set_text(text)
        return False

    def show_results(self):
        if not self.results:
            self.message.set_text("Measure the fastest your connection can go right now.")
            return
        latest = self.results[-1]
        self.message.set_text(f"{when(latest)}, using {latest.server}")
        self.download.set_markup(big("Download", f"{latest.download_mbps:.1f}", "Mb/s"))
        self.upload.set_markup(big("Upload", f"{latest.upload_mbps:.1f}", "Mb/s"))
        self.latency.set_markup(big("Latency", f"{latest.latency_ms:.0f}", "ms"))

        for old in self.past.get_children():
            self.past.remove(old)
        earlier = self.results[-SHOWN - 1:-1][::-1]  # newest first, without the latest
        for row, result in enumerate(earlier):
            cells = (
                when(result),
                f"↓ {result.download_mbps:.1f}",
                f"↑ {result.upload_mbps:.1f}",
                f"{result.latency_ms:.0f} ms",
            )
            for column, text in enumerate(cells):
                label = Gtk.Label(xalign=0)
                label.set_markup(f"<span color='{GRAY}' size='small'>{text}</span>")
                self.past.attach(label, column, row, 1, 1)
        self.past.show_all()


def when(result):
    """A time people can read, like "Jan 2, 19:45"."""
    moment = time.localtime(result.time)
    return f"{time.strftime('%b', moment)} {moment.tm_mday}, {time.strftime('%H:%M', moment)}"
