# Starlink Widget

A Starlink status widget for the Ubuntu desktop. It keeps live speeds and latency in your top bar, with a glass-style card for the details.

It talks directly to the dish over your local network. There is no account, login, or API key, and it doesn't send your data anywhere.

<!-- Add a screenshot at docs/screenshot.png, then uncomment the next line:
![Starlink Widget top bar readout and details card](docs/screenshot.png)
-->

## What it shows

**Top bar:** download, upload, and latency, refreshed every 5 seconds.

**Details card:**

- Online/offline status
- Download and upload speed (Mb/s)
- Latency (ms)
- Dish uptime (days)
- A graph of download throughput over the last 15 minutes, with the peak

The speeds are what your connection is carrying right now, not a speed test. Low numbers on an idle connection are normal.

## Requirements

- Ubuntu with the GNOME desktop. Other distributions should work if they support AppIndicators and have the same packages, but are untested.
- A Starlink dish reachable at `192.168.100.1`, its default address
- [`grpcurl`](https://github.com/fullstorydev/grpcurl), to talk to the dish
- `jq`, Python 3, GTK 3, and Ayatana AppIndicator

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
install -Dm644 starlink-widget.svg starlink-widget-top.svg -t ~/.local/share/icons/hicolor/scalable/apps/
install -Dm644 starlink-widget.desktop -t ~/.local/share/applications/
install -Dm644 starlink-widget.service -t ~/.config/systemd/user/
```

**5. Start it, now and at every login**

```bash
systemctl --user daemon-reload
systemctl --user enable --now starlink-widget
```

## Using it

Click the top bar item and choose **Show details** to open the card. Closing the card leaves the widget running.

**Quit** stops it until your next login. To start it again sooner, open **Starlink** from your app menu.

### From the terminal

The `starlink` command that feeds the widget also works by itself:

| Command | Output |
| --- | --- |
| `starlink` | Current stats as readable text |
| `starlink --json` | Current latency, download, upload, and uptime as JSON |
| `starlink --history` | Download throughput samples for the last 15 minutes, in Mb/s, oldest first |

```console
$ starlink
Download: 84.2 Mb/s
Upload:   11.9 Mb/s
Latency:  28 ms
Uptime:   12.3 days
```

If your shell can't find `starlink`, log out and back in. Ubuntu adds `~/.local/bin` to your `PATH` at login if the folder exists.

## How it works

| File | Job |
| --- | --- |
| `starlink` | Bash script that queries the dish with `grpcurl` and trims the reply with `jq` |
| `starlink-widget` | Python/GTK app that runs `starlink` every 5 seconds and draws the top bar item and card |
| `starlink-widget.service` | systemd user service that starts the widget at login and restarts it if it crashes |
| `starlink-widget.desktop` | App menu entry |
| `starlink-widget.svg`, `starlink-widget-top.svg` | App icon and top bar icon |

## Troubleshooting

**It says "Offline".** The widget couldn't get an answer from the dish. Run the command from step 3:

- `command not found`: `grpcurl` isn't installed.
- It times out: your computer can't reach `192.168.100.1`. Check that you're on your Starlink network and not routing through a VPN. If you use your own router, it may need a static route to that address.
- It works, but the widget still says "Offline": check that `jq` is installed, then restart the widget with `systemctl --user restart starlink-widget`.

**It says "Online" but the internet is down.** "Online" means the dish is answering on your local network. It doesn't confirm that the dish has a satellite connection.

**Nothing appears in the top bar.** Make sure the Ubuntu AppIndicators extension is enabled in the Extensions app, then check the log:

```bash
journalctl --user -u starlink-widget -n 50
```

**The icon is missing.** Log out and back in so the desktop picks up the new icons.

## Uninstall

```bash
systemctl --user disable --now starlink-widget
rm ~/.local/bin/starlink ~/.local/bin/starlink-widget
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
