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


class SitesFileError(Exception):
    """The site list has a mistake. The message says what to fix."""


def load_sites(path: Path = SITES_FILE) -> list[Site]:
    """Read the site list. Without a file, watch just the home dish."""
    if not path.exists():
        return [Site("Home")]

    try:
        entries = json.loads(path.read_text())
    except json.JSONDecodeError as error:
        raise SitesFileError(f"{path}, line {error.lineno}: {error.msg}") from error

    if not isinstance(entries, list) or not entries:
        raise SitesFileError(f"{path}: it needs a list with at least one site in it")

    sites = []
    for number, entry in enumerate(entries, start=1):
        problem = find_mistake(entry)
        if problem:
            raise SitesFileError(f"{path}, site {number}: {problem}")
        sites.append(Site(**entry))
    return sites


def find_mistake(entry) -> str:
    """Return what's wrong with one site from the file, or "" if it's fine."""
    if not isinstance(entry, dict):
        return 'it should look like {"name": "Home"}'
    for key, value in entry.items():
        if key not in ("name", "address", "dish_id"):
            return f'"{key}" isn\'t a setting; use name, address or dish_id'
        if not isinstance(value, str):
            return f'"{key}" should be text in quotes'
    if not entry.get("name"):
        return "it needs a name"
    return ""
