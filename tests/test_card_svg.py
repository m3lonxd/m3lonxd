import sys
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import card


class TestCardSvgEdges(unittest.TestCase):
    def test_build_escapes_login_and_parses_as_xml(self):
        # Minimal valid 24-byte PNG signature + IHDR chunk (4x4 image).
        fake_png = b"\x89PNG\r\n\x1a\n" + (13).to_bytes(4, "big") + b"IHDR" + (4).to_bytes(4, "big") + (4).to_bytes(4, "big")
        svg = card.build("m3<l>&n", "AAAA", fake_png)
        root = ET.fromstring(svg)
        self.assertTrue(root.tag.endswith("svg"))
        self.assertIn("M3&lt;L&gt;&amp;N / GITHUB", svg)
        self.assertNotIn("<L>", svg)

    def test_stack_svg_and_giant_glyphs(self):
        svg = card.stack_svg("AAAA")
        root = ET.fromstring(svg)
        self.assertTrue(root.tag.endswith("svg"))
        g = card.giant("M3LON", 0, 0, 10)
        self.assertIn("url(#d50)", g)


if __name__ == "__main__":
    unittest.main()
