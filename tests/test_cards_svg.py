import sys
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import cards


class TestCardsSvgEdges(unittest.TestCase):
    def test_stats_and_langs_filter_skipped_languages(self):
        user = {
            "contributionsCollection": {"contributionCalendar": {"totalContributions": 1234}},
            "repositories": {
                "totalCount": 2,
                "nodes": [
                    {
                        "defaultBranchRef": {"target": {"history": {"totalCount": 50}}},
                        "languages": {
                            "edges": [
                                {"size": 9000, "node": {"name": "Makefile"}},
                                {"size": 300, "node": {"name": "Python"}},
                                {"size": 100, "node": {"name": "Rust"}},
                            ]
                        },
                    },
                    {
                        "defaultBranchRef": None,
                        "languages": {"edges": []},
                    },
                ],
            },
        }
        stats_svg = cards.stats_card(user)
        ET.fromstring(stats_svg)
        self.assertIn("1,234", stats_svg)

        langs_svg = cards.langs_card(user)
        ET.fromstring(langs_svg)
        self.assertIn("75.0%", langs_svg)
        self.assertIn("25.0%", langs_svg)
        self.assertNotIn("Makefile", langs_svg)

    def test_langs_empty_shows_placeholder(self):
        empty_user = {
            "contributionsCollection": {"contributionCalendar": {"totalContributions": 0}},
            "repositories": {"totalCount": 0, "nodes": []},
        }
        svg = cards.langs_card(empty_user)
        ET.fromstring(svg)
        self.assertIn("No public code yet.", svg)


if __name__ == "__main__":
    unittest.main()
