"""Find the devices on your network, and remember the names you give them.

Try it from the repo folder:  python3 -m starlink_core.devices

It works with any router. Three sources are combined, matched by MAC address
(the ID built into every network card):
  1. nmap knocks on every address, so that each device has to respond
  2. the computer's neighbour table then lists who did, with their MAC address
  3. a Starlink router, if there is one, adds the names it knows
     and says which devices are paused
"""

import ipaddress
import json
import os
import subprocess
import sys
import time
import xml.etree.ElementTree as ElementTree
from dataclasses import asdict, dataclass, replace
from functools import lru_cache
from pathlib import Path

DEVICES_FILE = Path.home() / ".local" / "share" / "starlink-widget" / "devices.json"
MAKERS_FILE = Path("/usr/share/nmap/nmap-mac-prefixes")  # comes with nmap


class ScanError(Exception):
    """The scan couldn't run. The message says why, in plain words."""


@dataclass(frozen=True)
class Device:
    mac: str
    ip: str = ""
    given_name: str = ""  # the name you chose
    found_name: str = ""  # the name the router or the device itself reports
    maker: str = ""
    first_seen: float = 0
    last_seen: float = 0
    is_new: bool = False  # turned up for the first time in the latest scan
    is_paused: bool = False  # the router was blocking it during the latest scan

    @property
    def name(self) -> str:
        return self.given_name or self.found_name or self.maker or "Unknown device"


@dataclass(frozen=True)
class Network:
    """The network this computer is on."""

    interface: str
    own_ip: str
    own_mac: str
    router_ip: str
    addresses: str  # the range to scan, like 192.168.1.0/24


def run(command: list[str], timeout: int) -> str:
    """Run a command and return what it printed."""
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=timeout)
    except FileNotFoundError:
        raise ScanError(f"{command[0]} isn't installed") from None
    except (OSError, ValueError):
        raise ScanError(f"couldn't run {command[0]}") from None
    except subprocess.TimeoutExpired:
        raise ScanError(f"{command[0]} took too long") from None
    if result.returncode != 0:
        raise ScanError(f"{command[0]} reported a problem")
    return result.stdout


def find_network() -> Network:
    """Work out which network to scan, from the route to the internet."""
    try:
        route = json.loads(run(["ip", "-json", "-4", "route", "show", "default"], 5))[0]
        link = json.loads(run(["ip", "-json", "addr", "show", "dev", route["dev"]], 5))[0]
        address = next(a for a in link["addr_info"] if a["family"] == "inet")
        own = ipaddress.ip_interface(f"{address['local']}/{address['prefixlen']}")
        router_ip = route["gateway"]
    except (ValueError, KeyError, IndexError, StopIteration):
        raise ScanError("couldn't find your home network; a VPN can cause this") from None
    if not own.ip.is_private:
        raise ScanError("this isn't a private home network, so it wasn't scanned")
    network = own.network
    if network.num_addresses > 512:  # too many to check, so stay near our own address
        network = ipaddress.ip_network(f"{own.ip}/24", strict=False)
    return Network(route["dev"], str(own.ip), link["address"].lower(), router_ip, str(network))


def scan() -> list[Device]:
    """Find every device that's on the network right now. Takes up to a minute or so."""
    network = find_network()
    host_names = parse_host_names(run(["nmap", "-sn", "-T4", "-oX", "-", network.addresses], 180))
    neighbours = run(["ip", "-json", "-4", "neigh", "show", "dev", network.interface], 5)

    addresses = parse_neighbours(neighbours)  # {mac: ip}
    addresses[network.own_mac] = network.own_ip  # we aren't our own neighbour
    clients = ask_router(network.router_ip)

    devices = []
    for mac, ip in addresses.items():
        client = clients.get(mac, {})
        found_name = client.get("name") or host_names.get(ip, "")
        if ip == network.router_ip:
            found_name = found_name or "Router"
        if mac == network.own_mac:
            found_name = found_name or "This computer"
        devices.append(Device(
            mac, ip, found_name=found_name, maker=find_maker(mac),
            is_paused=client.get("blocked") is True,
        ))
    return devices


def parse_host_names(xml: str) -> dict[str, str]:
    """{ip: name} for the devices nmap found a name for."""
    names = {}
    try:
        for host in ElementTree.fromstring(xml).iter("host"):
            address = host.find("address[@addrtype='ipv4']")
            name = host.find("hostnames/hostname")
            if address is not None and name is not None:
                names[address.get("addr")] = name.get("name", "")
    except ElementTree.ParseError:
        raise ScanError("nmap gave an unexpected result") from None
    return names


def parse_neighbours(text: str) -> dict[str, str]:
    """{mac: ip} for everything that answered. Those that didn't have no MAC address."""
    try:
        return {
            entry["lladdr"].lower(): entry["dst"]
            for entry in json.loads(text or "[]")
            if "lladdr" in entry and "FAILED" not in entry.get("state", [])
        }
    except (ValueError, KeyError, TypeError, AttributeError):
        raise ScanError("couldn't read the list of neighbours") from None


def ask_router(router_ip: str) -> dict[str, dict]:
    """{mac: what the router says about it} from a Starlink router, or {} from any other kind."""
    command = [
        "grpcurl", "-plaintext", "-max-time", "5", "-d", '{"wifi_get_clients":{}}',
        f"{router_ip}:9000", "SpaceX.API.Device.Device/Handle",
    ]
    try:
        clients = json.loads(run(command, 10))["wifiGetClients"]["clients"]
        return {client["macAddress"].lower(): client for client in clients if client.get("macAddress")}
    except (ScanError, ValueError, KeyError, TypeError, AttributeError):
        return {}


def find_maker(mac: str) -> str:
    """Who made this device, going by the first part of its MAC address."""
    digits = mac.replace(":", "").upper()
    # Phones and laptops often invent a MAC address for privacy, and mark it as
    # invented by making the second digit one of these
    if digits[1:2] in ("2", "6", "A", "E"):
        return "Private address"
    makers = load_makers()
    for length in (9, 7, 6):  # the most exact match first
        if digits[:length] in makers:
            return makers[digits[:length]]
    return ""


@lru_cache(maxsize=1)  # the file is big, so read it only once
def load_makers() -> dict[str, str]:
    try:
        lines = MAKERS_FILE.read_text(errors="replace").splitlines()
    except OSError:
        return {}
    pairs = (line.split(maxsplit=1) for line in lines if not line.startswith("#"))
    return {pair[0]: pair[1] for pair in pairs if len(pair) == 2}


def find_services(ip: str) -> list[str]:
    """What one device offers to the network, like "80 http"."""
    xml = run(["nmap", "-sT", "-F", "-Pn", "-T4", "--open", "-oX", "-", str(ipaddress.ip_address(ip))], 120)
    try:
        ports = ElementTree.fromstring(xml).iter("port")
        services = []
        for port in ports:
            service = port.find("service")
            name = "" if service is None else service.get("name", "")
            services.append(f"{port.get('portid')} {name}".strip())
        return services
    except ElementTree.ParseError:
        raise ScanError("nmap gave an unexpected result") from None


def merge(known: list[Device], found: list[Device], now: float) -> list[Device]:
    """Add a scan to what we already know, keeping your names and the first-seen times."""
    devices = {device.mac: replace(device, is_new=False) for device in known}
    for device in found:
        old = devices.get(device.mac)
        devices[device.mac] = replace(
            device,
            given_name=old.given_name if old else "",
            found_name=device.found_name or (old.found_name if old else ""),
            first_seen=old.first_seen if old else now,
            last_seen=now,
            is_new=old is None and bool(known),  # on the first scan, everything is new
        )
    return list(devices.values())


def load_devices(path: Path = DEVICES_FILE) -> list[Device]:
    """Every device seen so far. Without a file, there are none yet."""
    if not path.exists():
        return []
    try:
        return [Device(**entry) for entry in json.loads(path.read_text())]
    except (OSError, ValueError, TypeError):
        raise ScanError(f"couldn't read {path}") from None


def save_devices(devices: list[Device], path: Path = DEVICES_FILE) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    new_file = path.with_name(path.name + ".new")
    new_file.write_text(json.dumps([asdict(device) for device in devices], indent=2) + "\n")
    os.replace(new_file, path)  # swap it in, so a crash can't leave half a file


def main() -> None:
    print("Scanning your network...")
    try:
        devices = scan()
    except ScanError as error:
        sys.exit(f"Scan failed: {error}")
    for device in merge([], devices, time.time()):
        print(f"{device.ip:<16}{device.name}  ({device.maker or 'unknown maker'})")


if __name__ == "__main__":
    main()
