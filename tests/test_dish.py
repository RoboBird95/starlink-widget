"""Run from the repo folder:  python3 -m unittest -v"""

import json
import subprocess
import unittest
from unittest.mock import patch

from starlink_core.dish import Connection, DishStatus, as_json, as_text, parse_status, read_status


def reply(**changes):
    """A made-up healthy reply, shaped like a real one, with any changes applied."""
    return {
        "deviceInfo": {"id": "ut-made-up"},
        "deviceState": {"uptimeS": "86400"},
        "downlinkThroughputBps": 50_000_000,
        "uplinkThroughputBps": 5_000_000,
        "popPingLatencyMs": 25.0,
        "outage": None,
        "disablementCode": "OKAY",
    } | changes


class ParseStatus(unittest.TestCase):
    def test_healthy_dish_is_online(self):
        status = parse_status(reply())
        self.assertEqual(status.connection, Connection.ONLINE)
        self.assertEqual(status.reason, "")
        self.assertEqual(status.download_mbps, 50)
        self.assertEqual(status.upload_mbps, 5)
        self.assertEqual(status.latency_ms, 25)
        self.assertEqual(status.uptime_s, 86400)
        self.assertEqual(status.dish_id, "ut-made-up")

    def test_outage_means_no_internet(self):
        status = parse_status(reply(outage={"cause": "NO_SATS"}, popPingLatencyMs=-1))
        self.assertEqual(status.connection, Connection.NO_INTERNET)
        self.assertEqual(status.reason, "no sats")
        self.assertIsNone(status.latency_ms)

    def test_unnamed_outage_code_still_works(self):
        status = parse_status(reply(outage={"cause": 99}))
        self.assertEqual(status.connection, Connection.NO_INTERNET)
        self.assertEqual(status.reason, "99")

    def test_disabled_service_means_no_internet(self):
        status = parse_status(reply(disablementCode="NO_ACTIVE_ACCOUNT"))
        self.assertEqual(status.connection, Connection.NO_INTERNET)
        self.assertEqual(status.reason, "service disabled: no active account")

    def test_missing_dish_id_is_left_empty(self):
        # grpcurl writes null for a section the dish didn't send
        status = parse_status(reply(deviceInfo=None))
        self.assertEqual(status.connection, Connection.ONLINE)
        self.assertEqual(status.dish_id, "")

    def test_extra_details(self):
        status = parse_status(reply(
            obstructionStats={"fractionObstructed": 0.25},
            popPingDropRate=0.5,
            ethSpeedMbps=1000,
            softwareUpdateState="REBOOT_REQUIRED",
            alerts={"thermalThrottle": True, "isHeating": False},
        ))
        self.assertEqual(status.obstructed_percent, 25)
        self.assertEqual(status.ping_drop_percent, 50)
        self.assertEqual(status.ethernet_mbps, 1000)
        self.assertEqual(status.update_state, "reboot required")
        self.assertEqual(status.alerts, ("thermal throttle",))

    def test_missing_extra_details_dont_hide_a_healthy_dish(self):
        status = parse_status(reply(obstructionStats=None, popPingDropRate="NaN", alerts=None))
        self.assertEqual(status.connection, Connection.ONLINE)
        self.assertIsNone(status.obstructed_percent)
        self.assertIsNone(status.ping_drop_percent)
        self.assertEqual(status.alerts, ())


class ReadStatus(unittest.TestCase):
    """These replace the real grpcurl, so they pass without a dish."""

    def read(self, **result):
        with patch("subprocess.run", **result):
            return read_status()

    def finished(self, code, output=""):
        return subprocess.CompletedProcess([], code, stdout=output, stderr="")

    def test_good_reply(self):
        output = json.dumps({"dishGetStatus": reply()})
        status = self.read(return_value=self.finished(0, output))
        self.assertEqual(status.connection, Connection.ONLINE)

    def test_every_failure_is_unreachable(self):
        failures = {
            "no answer": {"return_value": self.finished(1)},
            "not json": {"return_value": self.finished(0, "hello")},
            "wrong json": {"return_value": self.finished(0, "{}")},
            "null status": {"return_value": self.finished(0, '{"dishGetStatus": null}')},
            "list status": {"return_value": self.finished(0, '{"dishGetStatus": []}')},
            "text outage": {"return_value": self.finished(
                0, json.dumps({"dishGetStatus": reply(outage="oops")}))},
            "no grpcurl": {"side_effect": FileNotFoundError},
            "grpcurl not executable": {"side_effect": PermissionError},
            "too slow": {"side_effect": subprocess.TimeoutExpired("grpcurl", 10)},
        }
        for name, result in failures.items():
            with self.subTest(name):
                self.assertEqual(self.read(**result).connection, Connection.UNREACHABLE)


class Output(unittest.TestCase):
    """What the `starlink` command prints."""

    outage = parse_status(reply(outage={"cause": "NO_SATS"}, popPingLatencyMs=-1))

    def test_text_reports_an_outage(self):
        text = as_text(self.outage)
        self.assertIn("No internet (no sats)", text)
        self.assertIn("Latency:  unknown", text)

    def test_json_reports_an_outage(self):
        data = json.loads(as_json(self.outage))
        self.assertEqual(data["connection"], "no_internet")
        self.assertEqual(data["reason"], "no sats")
        self.assertIsNone(data["latency"])
        self.assertEqual(data["uptime"], 1)

    def test_an_unreachable_dish_has_no_numbers(self):
        status = DishStatus(Connection.UNREACHABLE, "no answer from the dish")
        self.assertEqual(as_text(status), "Can't reach dish (no answer from the dish)")
        self.assertIsNone(json.loads(as_json(status))["download"])


if __name__ == "__main__":
    unittest.main()
