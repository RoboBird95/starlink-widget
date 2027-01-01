import tempfile
import unittest
from pathlib import Path

from starlink_core.dish import DEFAULT_ADDRESS
from starlink_core.sites import Site, load_sites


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

    def test_mistakes_name_the_file(self):
        for text in ("not json", '[{"address": "no name"}]', '[{"name": "A", "typo": 1}]'):
            with self.subTest(text):
                self.path.write_text(text)
                with self.assertRaisesRegex(ValueError, "sites.json"):
                    load_sites(self.path)
