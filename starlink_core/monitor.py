"""Check every site and keep a separate log of readings for each one.

Try it from the repo folder:  python3 -m starlink_core.monitor
"""

import random
import sys
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field

from starlink_core.dish import Connection, DishStatus, read_status
from starlink_core.sites import Site, SitesFileError, load_sites

SIMULATED = "simulated"  # use this as a site's address to get a pretend dish
LOG_LENGTH = 180  # 15 minutes of readings, at one every 5 seconds


@dataclass(frozen=True)
class Reading:
    time: float  # seconds since 1970, the way computers usually store time
    status: DishStatus


@dataclass
class SiteLog:
    """One site, together with its own recent readings."""

    site: Site
    readings: deque = field(default_factory=lambda: deque(maxlen=LOG_LENGTH))

    @property
    def latest(self) -> DishStatus | None:
        return self.readings[-1].status if self.readings else None

    @property
    def wrong_dish(self) -> bool:
        """True if a different dish answered than the one this site expects."""
        if not self.site.dish_id or self.latest is None or not self.latest.dish_id:
            return False
        return self.latest.dish_id != self.site.dish_id


def take_reading(site: Site) -> Reading:
    """Ask one site for its status. This can take several seconds."""
    if site.address == SIMULATED:
        status = simulated_status()
    else:
        status = read_status(site.address)
    return Reading(time.time(), status)


def check_site(log: SiteLog) -> None:
    """Take one reading from a site and add it to that site's log."""
    log.readings.append(take_reading(log.site))


def check_all(logs: list[SiteLog]) -> None:
    """Check every site at the same time, so a dead one doesn't hold up the rest."""
    if not logs:
        return
    with ThreadPoolExecutor(max_workers=len(logs)) as pool:
        list(pool.map(check_site, logs))


def simulated_status() -> DishStatus:
    """A pretend dish, for trying out several sites with only one real dish."""
    return DishStatus(
        Connection.ONLINE,
        download_mbps=random.uniform(20, 200),
        upload_mbps=random.uniform(2, 20),
        latency_ms=random.uniform(20, 60),
        uptime_s=3 * 86400,
        dish_id="simulated-dish",
        obstructed_percent=2.5,
        ping_drop_percent=random.uniform(0, 1),
        ethernet_mbps=1000,
        update_state="idle",
        alerts=("made-up alert",),
    )


def main() -> None:
    try:
        sites = load_sites()
    except SitesFileError as error:
        sys.exit(f"There's a mistake in your site list.\n{error}")

    logs = [SiteLog(site) for site in sites]
    check_all(logs)
    for log in logs:
        status = log.latest
        print(f"{log.site.name}: {status.connection.value}")
        if status.reason:
            print(f"  Reason:   {status.reason}")
        if status.connection is Connection.ONLINE:
            print(f"  Download: {status.download_mbps:.1f} Mb/s")
            print(f"  Upload:   {status.upload_mbps:.1f} Mb/s")
        if status.dish_id:
            print(f"  Dish ID:  ends in {status.dish_id[-4:]}")
        if log.wrong_dish:
            print("  Warning:  this isn't the dish you expected here")


if __name__ == "__main__":
    main()
