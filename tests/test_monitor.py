import unittest
from unittest.mock import patch

from starlink_core.dish import Connection, DishStatus
from starlink_core.monitor import LOG_LENGTH, SIMULATED, SiteLog, check_all, check_site
from starlink_core.sites import Site


def fake_read(address):
    """Stands in for a real dish: each address answers with its own ID."""
    if address == "dead":
        return DishStatus(Connection.UNREACHABLE, "no answer from the dish")
    return DishStatus(Connection.ONLINE, dish_id="dish-at-" + address)


@patch("starlink_core.monitor.read_status", fake_read)
class Monitor(unittest.TestCase):
    def test_each_reading_goes_in_its_own_log(self):
        home, cabin, dead = logs = [
            SiteLog(Site("Home", "a")), SiteLog(Site("Cabin", "b")), SiteLog(Site("Shed", "dead")),
        ]
        check_all(logs)
        self.assertEqual(home.latest.dish_id, "dish-at-a")
        self.assertEqual(cabin.latest.dish_id, "dish-at-b")
        self.assertEqual(dead.latest.connection, Connection.UNREACHABLE)

    def test_log_drops_the_oldest_readings(self):
        log = SiteLog(Site("Practice", SIMULATED))
        for _ in range(LOG_LENGTH + 5):
            check_site(log)
        self.assertEqual(len(log.readings), LOG_LENGTH)

    def test_warns_only_when_a_different_dish_answers(self):
        cases = {"dish-at-a": False, "another-dish": True, "": False}
        for expected_id, warning in cases.items():
            with self.subTest(expected_id):
                log = SiteLog(Site("Home", "a", expected_id))
                check_site(log)
                self.assertEqual(log.wrong_dish, warning)
