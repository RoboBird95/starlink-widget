"""Run an internet speed test and keep a history of the results.

Try it from the repo folder:  python3 -m starlink_core.speedtest

The measuring is done by librespeed-cli, an open-source tool from Ubuntu's
own packages. It sends and receives as much data as it can for 10 seconds each.
"""

import json
import subprocess
import sys
import time
from dataclasses import asdict, dataclass
from pathlib import Path

SECONDS_EACH_WAY = 10
HISTORY_FILE = Path.home() / ".local" / "share" / "starlink-widget" / "speedtests.jsonl"


class SpeedTestError(Exception):
    """The test didn't finish. The message says why, in plain words."""


@dataclass(frozen=True)
class SpeedResult:
    time: float  # seconds since 1970
    download_mbps: float
    upload_mbps: float
    latency_ms: float
    server: str  # where the test server is


def run_test() -> SpeedResult:
    """Run one test. This takes about half a minute and uses a lot of data."""
    command = [
        "librespeed-cli", "--json", "--secure", "--no-icmp",
        "--duration", str(SECONDS_EACH_WAY),
    ]
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=120)
    except FileNotFoundError:
        raise SpeedTestError("librespeed-cli isn't installed") from None
    except OSError:
        raise SpeedTestError("couldn't run librespeed-cli") from None
    except subprocess.TimeoutExpired:
        raise SpeedTestError("the test took too long") from None
    if result.returncode != 0:
        raise SpeedTestError("no test server answered; check your internet connection")
    return parse_result(result.stdout)


def parse_result(text: str) -> SpeedResult:
    """Keep only what we need. The tool also reports your public IP; we drop it."""
    try:
        raw = json.loads(text)[0]  # a list, with one result for each server tested
        return SpeedResult(
            time=time.time(),
            download_mbps=float(raw["download"]),
            upload_mbps=float(raw["upload"]),
            latency_ms=float(raw["ping"]),
            server=str(raw["server"]["name"]),
        )
    except (ValueError, KeyError, TypeError, IndexError):
        raise SpeedTestError("the test gave an unexpected result") from None


def save_result(result: SpeedResult, path: Path = HISTORY_FILE) -> None:
    """Add one line to the end of the history file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a") as file:
        file.write(json.dumps(asdict(result)) + "\n")


def load_results(path: Path = HISTORY_FILE) -> list[SpeedResult]:
    """Every saved result, oldest first. A damaged line is skipped, not fatal."""
    try:
        lines = path.read_text().splitlines()
    except (OSError, ValueError):
        return []
    results = []
    for line in lines:
        try:
            results.append(SpeedResult(**json.loads(line)))
        except (ValueError, TypeError):
            continue
    return results


def main() -> None:
    print("Testing, about half a minute...")
    try:
        result = run_test()
    except SpeedTestError as error:
        sys.exit(f"Speed test failed: {error}")
    save_result(result)
    print(f"Download: {result.download_mbps:.1f} Mb/s")
    print(f"Upload:   {result.upload_mbps:.1f} Mb/s")
    print(f"Latency:  {result.latency_ms:.0f} ms")
    print(f"Server:   {result.server}")


if __name__ == "__main__":
    main()
