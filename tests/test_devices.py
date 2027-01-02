import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from starlink_core import devices
from starlink_core.devices import Device, ScanError, load_devices, merge, save_devices

XML = """<nmaprun><host><status state="up"/><address addr="192.168.1.9" addrtype="ipv4"/>
<hostnames><hostname name="printer.lan" type="PTR"/></hostnames></host></nmaprun>"""
PORTS = """<nmaprun><host><ports><port protocol="tcp" portid="80"><state state="open"/>
<service name="http"/></port></ports></host></nmaprun>"""
ROUTE = [{"dst": "default", "gateway": "192.168.1.1", "dev": "wifi0"}]
NEIGHBOURS = [
    {"dst": "192.168.1.1", "lladdr": "00:00:5E:00:53:01", "state": ["REACHABLE"]},
    {"dst": "192.168.1.9", "lladdr": "00:00:5e:00:53:09", "state": ["STALE"]},
    {"dst": "192.168.1.20", "lladdr": "02:00:00:00:00:20", "state": ["REACHABLE"]},
    {"dst": "192.168.1.50", "state": ["FAILED"]},
]
CLIENTS = {"wifiGetClients": {"clients": [
    {"macAddress": "02:00:00:00:00:20", "name": "Made-up phone", "blocked": True}, {"name": "no address"},
]}}


def fake_run(command, timeout, prefix=24, own="192.168.1.5"):
    """Stands in for nmap, ip and grpcurl."""
    if command[0] == "nmap":
        return PORTS if "-F" in command else XML
    if command[0] == "grpcurl":
        return json.dumps(CLIENTS)
    if "route" in command:
        return json.dumps(ROUTE)
    if "neigh" in command:
        return json.dumps(NEIGHBOURS)
    return json.dumps([{"address": "00:00:5e:00:53:05", "addr_info": [
        {"family": "inet", "local": own, "prefixlen": prefix}]}])


class Scan(unittest.TestCase):
    @patch("starlink_core.devices.run", fake_run)
    def test_combines_every_source(self):
        found = {device.ip: device.found_name for device in devices.scan()}
        self.assertEqual(found, {
            "192.168.1.1": "Router",
            "192.168.1.9": "printer.lan",
            "192.168.1.20": "Made-up phone",
            "192.168.1.5": "This computer",
        })

    @patch("starlink_core.devices.run", fake_run)
    def test_shows_what_the_router_has_paused(self):
        paused = [device.ip for device in devices.scan() if device.is_paused]
        self.assertEqual(paused, ["192.168.1.20"])

    def test_still_works_without_a_starlink_router(self):
        def other_router(command, timeout):
            if command[0] == "grpcurl":
                raise ScanError("grpcurl reported a problem")
            return fake_run(command, timeout)

        with patch("starlink_core.devices.run", other_router):
            self.assertEqual(len(devices.scan()), 4)

    def test_never_scans_a_huge_or_public_network(self):
        with patch("starlink_core.devices.run", lambda c, t: fake_run(c, t, 16, "10.1.2.3")):
            self.assertEqual(devices.find_network().addresses, "10.1.2.0/24")
        with patch("starlink_core.devices.run", lambda c, t: fake_run(c, t, 24, "8.8.8.8")):
            with self.assertRaisesRegex(ScanError, "private"):
                devices.find_network()

    @patch("starlink_core.devices.run", fake_run)
    def test_services(self):
        self.assertEqual(devices.find_services("192.168.1.9"), ["80 http"])

    def test_maker(self):
        with patch("starlink_core.devices.load_makers", lambda: {"00005E": "Short", "00005E0": "Exact"}):
            self.assertEqual(devices.find_maker("00:00:5e:00:53:01"), "Exact")
            self.assertEqual(devices.find_maker("00:00:5e:f0:53:01"), "Short")
            self.assertEqual(devices.find_maker("da:00:00:00:00:01"), "Private address")
            self.assertEqual(devices.find_maker("10:00:00:00:00:01"), "")


class Remembering(unittest.TestCase):
    def test_first_scan_marks_nothing_as_new(self):
        self.assertFalse(merge([], [Device("a")], 1)[0].is_new)

    def test_keeps_your_name_and_spots_new_devices(self):
        known = [Device("a", "1", given_name="Xbox", first_seen=1, last_seen=1), Device("gone", last_seen=1)]
        result = {d.mac: d for d in merge(known, [Device("a", "2"), Device("b", "3")], 9)}
        self.assertEqual(result["a"].name, "Xbox")
        self.assertEqual((result["a"].ip, result["a"].first_seen, result["a"].last_seen), ("2", 1, 9))
        self.assertFalse(result["a"].is_new)
        self.assertTrue(result["b"].is_new)
        self.assertEqual(result["gone"].last_seen, 1)

    def test_saving(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "new-folder" / "devices.json"
            self.assertEqual(load_devices(path), [])
            save_devices([Device("a", given_name="Xbox")], path)
            self.assertEqual(load_devices(path), [Device("a", given_name="Xbox")])
            path.write_text("broken")
            with self.assertRaises(ScanError):
                load_devices(path)
