"""Read the current status of a Starlink dish over the local network.

Try it from the repo folder:  python3 -m starlink_core.dish
"""

import argparse
import json
import re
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
    obstructed_percent: float | None = None  # how much of its sky view is blocked
    ping_drop_percent: float | None = None  # pings that got no answer
    ethernet_mbps: int | None = None  # speed of the cable link, not the internet
    update_state: str = ""  # what the dish's software updater is doing
    alerts: tuple[str, ...] = ()  # problems the dish is warning about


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
        obstructed_percent=percent((raw.get("obstructionStats") or {}).get("fractionObstructed")),
        ping_drop_percent=percent(raw.get("popPingDropRate")),
        ethernet_mbps=raw.get("ethSpeedMbps") or None,
        update_state=readable(raw.get("softwareUpdateState") or ""),
        alerts=active_alerts(raw.get("alerts") or {}),
    )


def percent(fraction) -> float | None:
    """0.25 -> 25.0. Anything that isn't a number becomes None, meaning unknown."""
    return fraction * 100 if isinstance(fraction, (int, float)) else None


def active_alerts(alerts: dict) -> tuple[str, ...]:
    """{"thermalThrottle": true, "isHeating": false} -> ("thermal throttle",)"""
    names = [name for name, is_on in alerts.items() if is_on is True]
    return tuple(re.sub("([A-Z])", r" \1", name).lower() for name in names)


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


def as_json(status: DishStatus) -> str:
    """The status as JSON, for other programs. Values we don't know are null."""
    def rounded(value, digits=None):
        return None if value is None else round(value, digits)

    return json.dumps({
        "connection": status.connection.name.lower(),
        "reason": status.reason,
        "latency": rounded(status.latency_ms),
        "download": rounded(status.download_mbps, 1),
        "upload": rounded(status.upload_mbps, 1),
        "uptime": None if status.uptime_s is None else round(status.uptime_s / 86400, 1),
    }, indent=2)


def as_text(status: DishStatus) -> str:
    """The status as a short summary for people."""
    lines = [status.connection.value + (f" ({status.reason})" if status.reason else "")]
    if status.connection is not Connection.UNREACHABLE:
        latency = "unknown" if status.latency_ms is None else f"{status.latency_ms:.0f} ms"
        lines += [
            f"Download: {status.download_mbps:.1f} Mb/s",
            f"Upload:   {status.upload_mbps:.1f} Mb/s",
            f"Latency:  {latency}",
            f"Uptime:   {status.uptime_s / 86400:.1f} days",
        ]
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(prog="starlink", description="Quick look at the dish.")
    parser.add_argument("address", nargs="?", default=DEFAULT_ADDRESS, help="default: %(default)s")
    parser.add_argument("--json", action="store_true", help="print JSON for other programs")
    options = parser.parse_args()

    status = read_status(options.address)
    print(as_json(status) if options.json else as_text(status))
    return 1 if status.connection is Connection.UNREACHABLE else 0


if __name__ == "__main__":
    sys.exit(main())
