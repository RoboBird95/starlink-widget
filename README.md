# Starlink Widget

A Starlink status widget for the Ubuntu desktop. It keeps live speeds and latency in your top bar, with a glass-style card for the details.

It talks directly to the dish over your local network. There is no account, login, or API key, and it doesn't send your data anywhere. The one thing that uses the internet is the speed test, and only when you click it.

![Starlink Widget top bar readout and details card](docs/screenshot.png)

## What it shows

**Top bar:** download, upload, and latency, refreshed every 5 seconds.

**Details card:**

- Connection status: online, no internet, or can't reach the dish, with the reason when something is wrong
- Download and upload speed (Mb/s)
- Latency (ms)
- Dish uptime (days)
- A graph of download throughput over the last 15 minutes, with the peak

The speeds are what your connection is carrying right now, not a speed test. Low numbers on an idle connection are normal.

## Requirements

- Ubuntu with the GNOME desktop. Other distributions should work if they support AppIndicators and have the same packages, but are untested.
- A Starlink dish reachable at `192.168.100.1`, its default address
- [`grpcurl`](https://github.com/fullstorydev/grpcurl), to talk to the dish
- `jq`, Python 3.10 or newer, GTK 3, and Ayatana AppIndicator

## Install

**1. Install the packages**

```bash
sudo apt install git jq python3-gi python3-gi-cairo gir1.2-gtk-3.0 gir1.2-ayatanaappindicator3-0.1
```

**2. Install grpcurl**

Download the `.deb` for your machine from the [grpcurl releases page](https://github.com/fullstorydev/grpcurl/releases) (`linux_amd64` for most PCs), then run this from the folder you saved it in:

```bash
sudo apt install ./grpcurl_*_linux_amd64.deb
```

The snap version (`sudo snap install grpcurl`) should work too.

The speed test and the device list each need one more tool. Everything else works without them. `librespeed-cli` is in Ubuntu 25.04 and newer:

```bash
sudo apt install librespeed-cli nmap
```

**3. Check that your computer can reach the dish**

```bash
grpcurl -plaintext -max-time 5 -d '{"get_status":{}}' 192.168.100.1:9200 SpaceX.API.Device.Device/Handle
```

You should get a block of JSON back. If not, see [Troubleshooting](#troubleshooting).

**4. Install the widget**

```bash
git clone https://github.com/RoboBird95/starlink-widget.git
cd starlink-widget

install -Dm755 starlink starlink-widget -t ~/.local/bin/
install -Dm644 starlink_core/*.py -t ~/.local/bin/starlink_core/
install -Dm644 starlink_pages/*.py -t ~/.local/bin/starlink_pages/
install -Dm644 starlink-widget.svg starlink-widget-top.svg -t ~/.local/share/icons/hicolor/scalable/apps/
install -Dm644 starlink-widget.desktop -t ~/.local/share/applications/
install -Dm644 starlink-widget.service -t ~/.config/systemd/user/
```

**5. Start it, now and at every login**

```bash
systemctl --user daemon-reload
systemctl --user enable --now starlink-widget
```

## Updating

Pulling new code doesn't change the installed widget, so copy the files again. From your `starlink-widget` folder:

```bash
git switch main
git pull
```

Then repeat the `install` lines from step 4, and restart the widget:

```bash
systemctl --user daemon-reload
systemctl --user restart starlink-widget
```

## Using it

Click the top bar item and choose **Show details** to open the card. Closing the card leaves the widget running.

The buttons at the top left of the card open two more pages, and the back arrow returns to the card:

- **More details** (+) shows everything about a dish: obstructions, dropped pings, cable speed, software update, alerts, and graphs of download, upload and latency. The graphs start when the widget does.
- **Management** is where you add and remove dishes, run a speed test, and see the devices on your network. Pausing devices will go here too, but isn't built yet.

**Speed test:** it runs at full speed for 10 seconds each way, so it can use several hundred megabytes on a fast connection. It uses public [LibreSpeed](https://librespeed.org) servers, which see your IP address like any website does. The widget keeps the results, without your IP address, in `~/.local/share/starlink-widget/speedtests.jsonl`.

**Devices on your network:** **Scan** finds everything connected, including devices that ignore pings, and works with any router. A Starlink router also supplies the names it knows, and shows which devices were paused when you scanned. You can rename devices, and ones that weren't there before are marked as new. **Look closer** lists the services a device offers, like a web page or file sharing. Only scan networks you own or look after. The list stays on your computer, in `~/.local/share/starlink-widget/devices.json`.

### Watching more than one dish

Open **Management** and add a dish under **Dishes** with a name and its address. The details page then gets a button for each dish. The first dish in the list is the one in the top bar and on the card.

Your computer has to be able to reach the address. A dish at another site needs something like a VPN to that network.

The list is kept in `~/.config/starlink-widget/sites.json`. To try things out with one real dish, add another with the address `simulated`, and remove it when you're done.

### From the terminal

The `starlink` command, which the widget uses for its graph, also works by itself:

| Command | Output |
| --- | --- |
| `starlink` | Connection status and current stats as readable text |
| `starlink --json` | The same as JSON: connection, reason, latency, download, upload, and uptime. Unknown values are `null` |
| `starlink --history` | Download throughput samples for the last 15 minutes, in Mb/s, oldest first |

```console
$ starlink
Online
Download: 84.2 Mb/s
Upload:   11.9 Mb/s
Latency:  28 ms
Uptime:   12.3 days
```

If your shell can't find `starlink`, log out and back in. Ubuntu adds `~/.local/bin` to your `PATH` at login if the folder exists.

## How it works

| File | Job |
| --- | --- |
| `starlink` | Command for the terminal. It gets the status from `starlink_core`, and the graph history with `grpcurl` and `jq` |
| `starlink-widget` | Python/GTK app that refreshes every 5 seconds and draws the top bar item and card. It gets the status from `starlink_core` and the card's graph from `starlink --history` |
| `starlink_pages/` | The details and management pages, and the graph and styles they share |
| `starlink_core/` | Python module that reads the dish's status with `grpcurl` and works out which connection state it's in |
| `starlink_core/sites.py`, `starlink_core/monitor.py` | The list of dishes to watch, and a log of recent readings for each |
| `tests/` | Tests for `starlink_core`. Run them with `python3 -m unittest`; no dish needed |
| `starlink-widget.service` | systemd user service that starts the widget at login and restarts it if it crashes |
| `starlink-widget.desktop` | App menu entry |
| `starlink-widget.svg`, `starlink-widget-top.svg` | App icon and top bar icon |

## Troubleshooting

**It says "Can't reach dish".** The widget couldn't get a usable answer from the dish. Open the card to see the reason:

- `grpcurl isn't installed`: install it with step 2. If you already have, make sure it's in one of the folders on the `PATH` line of `starlink-widget.service`.
- `couldn't run grpcurl`: it's installed but won't start. Check that the file is executable, or reinstall it with step 2.
- `no answer from the dish` or `the dish took too long to answer`: run the command from step 3. If that fails too, your computer can't reach `192.168.100.1`. Check that you're on your Starlink network and not routing through a VPN. If you use your own router, it may need a static route to that address.
- `the dish sent an unexpected reply`: a firmware update may have changed the dish's local interface. Please open an issue.

**It says "No internet".** Your computer can reach the dish, but the dish reports an outage or a disabled service. The card shows the cause the dish gave, such as `no sats`.

**It says "Online" but the internet is down.** "Online" means the dish answered and didn't report a problem. The widget doesn't test the internet itself, so the fault may be elsewhere, such as your router or DNS.

**The speed test doesn't finish.** If it says `librespeed-cli isn't installed`, see step 2. If no test server answers, check that the internet works and try again in a minute.

**The device scan doesn't work.** If it says `nmap isn't installed`, see step 2. If it can't find your home network, turn off your VPN and try again. Devices that are asleep may not show up until they wake.

**The graph is empty.** Check that `jq` is installed, then run `starlink --history`. It should print a list of numbers.

**Nothing appears in the top bar.** Make sure the Ubuntu AppIndicators extension is enabled in the Extensions app, then check the log:

```bash
journalctl --user -u starlink-widget -n 50
```

**The icon is missing.** Log out and back in so the desktop picks up the new icons.

## Uninstall

```bash
systemctl --user disable --now starlink-widget
rm ~/.local/bin/starlink ~/.local/bin/starlink-widget
rm -r ~/.local/bin/starlink_core ~/.local/bin/starlink_pages
rm ~/.local/share/icons/hicolor/scalable/apps/starlink-widget.svg
rm ~/.local/share/icons/hicolor/scalable/apps/starlink-widget-top.svg
rm ~/.local/share/applications/starlink-widget.desktop
rm ~/.config/systemd/user/starlink-widget.service
systemctl --user daemon-reload
```

## License

[MIT](LICENSE)

## Disclaimer

This is an unofficial project. It is not affiliated with or endorsed by SpaceX or Starlink. It uses the dish's local interface, which a firmware update could change at any time.
