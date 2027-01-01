import tempfile
import unittest
from pathlib import Path

from starlink_core.dish import DEFAULT_ADDRESS
from starlink_core.sites import Site, SitesFileError, load_sites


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
