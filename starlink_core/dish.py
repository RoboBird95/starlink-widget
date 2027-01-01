"""Read the current status of a Starlink dish over the local network.

Try it from the repo folder:  python3 -m starlink_core.dish
"""

import json
import subprocess
import sys
from dataclasses import dataclass
from enum import Enum

DEFAULT_ADDRESS = "192.168.100.1:9200"


class Connection(Enum):
    ONLINE = "Online"
    NO_INTERNET = "No internet"  # the dish answers, but reports a problem
    UNREACHABLE = "Can't reach dish"  # the dish doesn't answer


@dataclass(frozen=True)
class DishStatus:
    connection: Connection
    reason: str = ""  # why it isn't online, in plain words
    download_mbps: float | None = None
    upload_mbps: float | None = None
    latency_ms: float | None = None
    uptime_s: int | None = None
    dish_id: str = ""  # the dish's own ID, known only once it has answered


def read_status(address: str = DEFAULT_ADDRESS) -> DishStatus:
    """Ask the dish at `address` for its status. Never raises if it's offline."""
    command = [
        "grpcurl", "-plaintext", "-emit-defaults", "-max-time", "5",
        "-d", '{"get_status":{}}',
        address, "SpaceX.API.Device.Device/Handle",
    ]
    try:
        result = subprocess.run(command, capture_output=True, text=True, timeout=10)
    except FileNotFoundError:
        return DishStatus(Connection.UNREACHABLE, "grpcurl isn't installed")
    except OSError:
        return DishStatus(Connection.UNREACHABLE, "couldn't run grpcurl")
    except subprocess.TimeoutExpired:
        return DishStatus(Connection.UNREACHABLE, "the dish took too long to answer")
    if result.returncode != 0:
        return DishStatus(Connection.UNREACHABLE, "no answer from the dish")

    try:
        return parse_status(json.loads(result.stdout)["dishGetStatus"])
    except (ValueError, KeyError, TypeError, AttributeError):
        return DishStatus(Connection.UNREACHABLE, "the dish sent an unexpected reply")


def parse_status(raw: dict) -> DishStatus:
    """Turn the dish's own reply into the few values the app needs."""
    problem = find_problem(raw)
    latency = raw.get("popPingLatencyMs", 0)
    return DishStatus(
        connection=Connection.NO_INTERNET if problem else Connection.ONLINE,
        reason=problem,
        download_mbps=raw.get("downlinkThroughputBps", 0) / 1_000_000,
        upload_mbps=raw.get("uplinkThroughputBps", 0) / 1_000_000,
        latency_ms=latency if latency > 0 else None,
        uptime_s=int(raw["deviceState"]["uptimeS"]),  # the dish sends this as text
        dish_id=(raw.get("deviceInfo") or {}).get("id", ""),
    )


def find_problem(raw: dict) -> str:
    """Return why the dish has no internet, or "" if it reports no problem."""
    outage = raw.get("outage")
    if outage is not None:
        return readable(outage.get("cause", "unknown outage"))

    disablement = raw.get("disablementCode", "OKAY")
    if disablement not in ("OKAY", "UNKNOWN_STATE"):
        return "service disabled: " + readable(disablement)

    return ""


def readable(code: str | int) -> str:
    """NO_SATS -> no sats. Codes too new for grpcurl to name arrive as numbers."""
    return str(code).replace("_", " ").lower()


def main() -> None:
    address = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_ADDRESS
    status = read_status(address)
    print(status.connection.value + (f" ({status.reason})" if status.reason else ""))
    if status.connection is not Connection.UNREACHABLE:
        latency = "unknown" if status.latency_ms is None else f"{status.latency_ms:.0f} ms"
        print(f"Download: {status.download_mbps:.1f} Mb/s")
        print(f"Upload:   {status.upload_mbps:.1f} Mb/s")
        print(f"Latency:  {latency}")
        print(f"Uptime:   {status.uptime_s / 86400:.1f} days")


if __name__ == "__main__":
    main()
