"""The list of dishes to watch. Nothing in here contacts a dish.

The management page edits the list. It's kept in
~/.config/starlink-widget/sites.json and looks like this:

[
  {"name": "Home", "address": "192.168.100.1:9200"},
  {"name": "Practice dish", "address": "simulated"}
]

A site can also have a "dish_id", to get a warning if a different dish answers.
"""

import json
import os
from dataclasses import asdict, dataclass
from pathlib import Path

from starlink_core.dish import DEFAULT_ADDRESS

SIMULATED = "simulated"  # use this as a site's address to get a pretend dish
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


def save_sites(sites: list[Site], path: Path = SITES_FILE) -> None:
    """Replace the saved list with this one."""
    entries = [
        {key: value for key, value in asdict(site).items() if value} for site in sites
    ]
    path.parent.mkdir(parents=True, exist_ok=True)
    # Write a new file, then swap it in, so a crash can't leave half a list
    new_file = path.with_name(path.name + ".new")
    new_file.write_text(json.dumps(entries, indent=2) + "\n")
    os.replace(new_file, path)


def new_site(name: str, address: str, sites: list[Site]) -> Site:
    """Make a site from what someone typed, or raise ValueError saying what's wrong."""
    name, address = name.strip(), address.strip()
    if not name:
        raise ValueError("Give the dish a name.")
    if not address:
        raise ValueError("Enter the dish's address.")
    if " " in address or "/" in address or address.startswith("-"):
        raise ValueError("The address should look like 10.0.0.5 or 10.0.0.5:9200.")
    if ":" not in address and address != SIMULATED:
        address += ":9200"  # the port every dish uses
    if any(site.name.lower() == name.lower() for site in sites):
        raise ValueError(f"You already have a dish called {name}.")
    for site in sites:
        if site.address == address != SIMULATED:
            raise ValueError(f"{site.name} already uses that address.")
    return Site(name, address)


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
