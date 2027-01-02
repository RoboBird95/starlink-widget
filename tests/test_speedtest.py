import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from starlink_core.speedtest import (
    SpeedResult, SpeedTestError, load_results, parse_result, run_test, save_result,
)

# Shaped like librespeed-cli 1.0.12's output, with made-up values
OUTPUT = json.dumps([{
    "server": {"name": "Test City", "url": "https://example.com/"},
    "client": {"ip": "203.0.113.9"},
    "ping": 30.5, "jitter": 1.2, "upload": 12.34, "download": 156.78,
}])


class RunTest(unittest.TestCase):
    def test_reads_the_result_and_drops_the_ip_address(self):
        result = parse_result(OUTPUT)
        self.assertEqual(result.download_mbps, 156.78)
        self.assertEqual(result.upload_mbps, 12.34)
        self.assertEqual(result.latency_ms, 30.5)
        self.assertEqual(result.server, "Test City")
        self.assertNotIn("203.0.113.9", repr(result))

    def test_every_failure_has_a_plain_reason(self):
        def finished(code, output=""):
            return {"return_value": subprocess.CompletedProcess([], code, output, "")}

        failures = {
            "isn't installed": {"side_effect": FileNotFoundError},
            "couldn't run": {"side_effect": PermissionError},
            "too long": {"side_effect": subprocess.TimeoutExpired("x", 120)},
            "no test server": finished(1),
            "unexpected result": finished(0, "[]"),
        }
        for reason, outcome in failures.items():
            with self.subTest(reason), patch("subprocess.run", **outcome):
                with self.assertRaisesRegex(SpeedTestError, reason):
                    run_test()


class History(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "new-folder" / "speedtests.jsonl"

    def test_no_file_means_no_results(self):
        self.assertEqual(load_results(self.path), [])

    def test_results_come_back_in_order_and_damage_is_skipped(self):
        first = SpeedResult(1.0, 100.0, 10.0, 30.0, "A")
        second = SpeedResult(2.0, 200.0, 20.0, 40.0, "B")
        save_result(first, self.path)
        with self.path.open("a") as file:
            file.write("half a li\n")
        save_result(second, self.path)
        self.assertEqual(load_results(self.path), [first, second])
