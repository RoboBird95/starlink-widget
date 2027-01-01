"""The list of dishes to watch. Nothing in here contacts a dish.

The list lives in ~/.config/starlink-widget/sites.json and looks like this:

[
  {"name": "Home", "address": "192.168.100.1:9200"},
  {"name": "Practice dish", "address": "simulated"}
]

A site can also have a "dish_id", to get a warning if a different dish answers.
"""

import json
from dataclasses import dataclass
from pathlib import Path

from starlink_core.dish import DEFAULT_ADDRESS

SITES_FILE = Path.home() / ".config" / "starlink-widget" / "sites.json"


@dataclass(frozen=True)
class Site:
    name: str  # what you call it
    address: str = DEFAULT_ADDRESS  # how to reach it
    dish_id: str = ""  # which dish should answer; empty means any


def load_sites(path: Path = SITES_FILE) -> list[Site]:
    """Read the site list. Without a file, watch just the home dish."""
    if not path.exists():
        return [Site("Home")]

    sites = []
    try:
        for entry in json.loads(path.read_text()):
            sites.append(Site(**entry))
    except (ValueError, TypeError) as error:
        raise ValueError(f"There's a mistake in {path}: {error}") from error
    return sites
