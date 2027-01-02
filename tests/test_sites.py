import tempfile
import unittest
from pathlib import Path

from starlink_core.dish import DEFAULT_ADDRESS
from starlink_core.sites import Site, SitesFileError, load_sites, new_site, save_sites


class LoadSites(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "sites.json"

    def test_no_file_gives_the_home_dish(self):
        self.assertEqual(load_sites(self.path), [Site("Home", DEFAULT_ADDRESS)])

    def test_reads_every_site(self):
        self.path.write_text(
            '[{"name": "Home"}, {"name": "Cabin", "address": "10.0.0.5:9200", "dish_id": "abc"}]'
        )
        self.assertEqual(
            load_sites(self.path),
            [Site("Home", DEFAULT_ADDRESS), Site("Cabin", "10.0.0.5:9200", "abc")],
        )

    def test_mistakes_say_what_to_fix(self):
        mistakes = {
            '[\n{"name": "Home",}\n]': "line 2",
            "[]": "at least one site",
            '{"name": "Home"}': "needs a list",
            '["Home"]': "should look like",
            '[{"name": "Home"}, {"address": "10.0.0.5:9200"}]': "site 2: it needs a name",
            '[{"name": "Home", "adress": "x"}]': '"adress" isn\'t a setting',
            '[{"name": 5}]': "text in quotes",
        }
        for text, hint in mistakes.items():
            with self.subTest(text):
                self.path.write_text(text)
                with self.assertRaises(SitesFileError) as caught:
                    load_sites(self.path)
                self.assertIn(hint, str(caught.exception))
                self.assertIn("sites.json", str(caught.exception))


class SaveSites(unittest.TestCase):
    def test_a_saved_list_loads_back_the_same(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "new-folder" / "sites.json"
            sites = [Site("Home"), Site("Cabin", "10.0.0.5:9200", "abc")]
            save_sites(sites, path)
            self.assertEqual(load_sites(path), sites)
            self.assertEqual([file.name for file in path.parent.iterdir()], ["sites.json"])


class NewSite(unittest.TestCase):
    home = [Site("Home")]

    def test_tidies_what_was_typed(self):
        self.assertEqual(new_site(" Cabin ", " 10.0.0.5 ", self.home), Site("Cabin", "10.0.0.5:9200"))
        self.assertEqual(new_site("A", "10.0.0.5:99", self.home), Site("A", "10.0.0.5:99"))
        self.assertEqual(new_site("Test", "simulated", self.home), Site("Test", "simulated"))

    def test_says_whats_wrong(self):
        mistakes = {
            ("", "10.0.0.5"): "name",
            ("Cabin", " "): "address",
            ("Cabin", "http://10.0.0.5"): "should look like",
            ("Cabin", "-plaintext"): "should look like",
            ("home", "10.0.0.5"): "already have",
            ("Cabin", "192.168.100.1"): "Home already uses",
        }
        for (name, address), hint in mistakes.items():
            with self.subTest(name=name, address=address):
                with self.assertRaisesRegex(ValueError, hint):
                    new_site(name, address, self.home)
