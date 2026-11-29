"""Unit tests for scripts/card.py (header card + stack strip)."""
import base64
import struct
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import card  # noqa: E402

SVG_NS = "{http://www.w3.org/2000/svg}"


def fake_png(w=120, h=80):
    """Minimal bytes whose IHDR width/height live at offsets 16..24 (all build() reads)."""
    return b"\x89PNG\r\n\x1a\n" + struct.pack(">I", 13) + b"IHDR" + struct.pack(">II", w, h) + b"\x08\x06\x00\x00\x00"


FONT_B64 = base64.b64encode(b"fake-font").decode()


class BuildCardTests(unittest.TestCase):
    def setUp(self):
        self.svg = card.build("m3lonxd", FONT_B64, fake_png(120, 80))
        self.root = ET.fromstring(self.svg)

    def test_is_well_formed_svg_root(self):
        self.assertEqual(self.root.tag, SVG_NS + "svg")

    def test_dimensions_match_constants(self):
        self.assertEqual(self.root.get("width"), str(card.W))
        self.assertEqual(self.root.get("height"), str(card.H))
        self.assertEqual(self.root.get("viewBox"), f"0 0 {card.W} {card.H}")

    def test_accessibility_attributes(self):
        self.assertEqual(self.root.get("role"), "img")
        label = self.root.get("aria-label")
        self.assertIn("m3lonxd", label)
        self.assertIn(card.FOCUS, label)
        self.assertIn(card.PROJECTS, label)

    def test_identity_tag_is_uppercased(self):
        self.assertIn("M3LONXD / GITHUB", self.svg)

    def test_figure_is_positioned_from_png_header(self):
        svgs = [e for e in self.root.iter(SVG_NS + "svg") if e is not self.root]
        self.assertEqual(len(svgs), 1)
        fig = svgs[0]
        self.assertEqual(fig.get("width"), "120")
        self.assertEqual(fig.get("height"), "80")
        self.assertEqual(fig.get("x"), str(card.W - 120))
        self.assertEqual(fig.get("y"), "0")

    def test_figure_png_is_embedded_as_base64(self):
        png = fake_png()
        self.assertIn(base64.b64encode(png).decode(), card.build("x", FONT_B64, png))

    def test_font_is_embedded(self):
        self.assertIn(f"data:font/woff2;base64,{FONT_B64}", self.svg)

    def test_scan_animation_steps_follow_figure_height(self):
        self.assertIn("steps(10)", self.svg)  # 80 // 8

    def test_deterministic_rendering(self):
        again = card.build("m3lonxd", FONT_B64, fake_png(120, 80))
        self.assertEqual(self.svg, again)

    def test_login_changes_output(self):
        other = card.build("someone", FONT_B64, fake_png(120, 80))
        self.assertNotEqual(self.svg, other)
        self.assertIn("SOMEONE / GITHUB", other)

    def test_xml_special_characters_in_login_are_escaped(self):
        svg = card.build('a<b>&"c', FONT_B64, fake_png())
        ET.fromstring(svg)  # must still parse
        self.assertNotIn("A<B>", svg)
        self.assertIn("A&lt;B&gt;&amp;", svg)

    def test_every_row_is_rendered(self):
        for key, value in card.ROWS:
            self.assertIn(key.upper(), self.svg)
            self.assertIn(value, self.svg)

    def test_intro_lines_rendered(self):
        for line in card.INTRO:
            self.assertIn(line, self.svg)

    def test_reduced_motion_media_query_present(self):
        self.assertIn("prefers-reduced-motion:reduce", self.svg)

    def test_project_strip_width_has_minimum(self):
        self.assertIn('width="700.0" height="28"', self.svg)

    def test_all_dither_patterns_defined(self):
        ids = {p.get("id") for p in self.root.iter(SVG_NS + "pattern")}
        self.assertEqual(ids, {"d25", "d50", "d75"})


class GiantTextTests(unittest.TestCase):
    def test_rect_count_matches_glyph_pixels(self):
        expected = sum(row.count("#") for ch in "M3LON" for row in card.GLYPHS[ch])
        self.assertEqual(card.giant("M3LON", 0, 0, 10).count("<rect"), expected)

    def test_bottom_two_rows_use_dither(self):
        out = card.giant("L", 0, 0, 10)
        self.assertIn('fill="url(#d50)"', out)
        self.assertIn(f'fill="{card.CREAM}"', out)

    def test_unknown_glyph_raises(self):
        with self.assertRaises(KeyError):
            card.giant("Z", 0, 0, 10)

    def test_all_glyphs_are_5x7(self):
        for ch, rows in card.GLYPHS.items():
            self.assertEqual(len(rows), 7, ch)
            self.assertTrue(all(len(r) == 5 for r in rows), ch)


class IconTests(unittest.TestCase):
    def test_empty_bitmap_has_no_runs(self):
        out = card.icon(" ".join(["0000000"] * card.ICON), 0, 0, "#fff")
        self.assertIn('d=""', out)

    def test_single_run_path(self):
        rows = ["fffffff"] + ["0000000"] * (card.ICON - 1)
        out = card.icon(" ".join(rows), 3, 5, "#abc")
        self.assertIn("M3 5h28v1h-28z", out)
        self.assertIn('fill="#abc"', out)

    def test_split_runs_in_one_row(self):
        # bits: 1 at column 0 and column 27
        rows = ["8000001"] + ["0000000"] * (card.ICON - 1)
        out = card.icon(" ".join(rows), 0, 0, "#000")
        self.assertIn("M0 0h1v1h-1z", out)
        self.assertIn("M27 0h1v1h-1z", out)

    def test_every_stack_icon_is_28_rows_of_28_bits(self):
        for name in card.STACK:
            words = card.ICONS[name].split()
            self.assertEqual(len(words), card.ICON, name)
            for w in words:
                self.assertLess(int(w, 16), 1 << card.ICON, name)


class StackSvgTests(unittest.TestCase):
    def setUp(self):
        self.svg = card.stack_svg(FONT_B64)
        self.root = ET.fromstring(self.svg)

    def test_well_formed_and_sized_consistently(self):
        self.assertEqual(self.root.get("viewBox"), f"0 0 {self.root.get('width')} {self.root.get('height')}")
        self.assertEqual(self.root.get("height"), "48")

    def test_one_tile_per_stack_entry(self):
        rects = [r for r in self.root.iter(SVG_NS + "rect") if r.get("stroke") == card.CREAM]
        self.assertEqual(len(rects), len(card.STACK))

    def test_labels_present_and_aria_lists_stack(self):
        for name in card.STACK:
            self.assertIn(f">{name}</text>", self.svg)
        label = self.root.get("aria-label")
        self.assertIn("C++", label)
        self.assertIn("Python", label)

    def test_deterministic(self):
        self.assertEqual(self.svg, card.stack_svg(FONT_B64))

    def test_every_icon_has_a_path(self):
        self.assertEqual(len(list(self.root.iter(SVG_NS + "path"))), len(card.STACK))

    def test_ends_with_newline(self):
        self.assertTrue(self.svg.endswith("</svg>\n"))


class MainTests(unittest.TestCase):
    def test_main_writes_both_svgs(self):
        with tempfile.TemporaryDirectory() as tmp:
            argv = sys.argv
            sys.argv = ["card.py", "m3lonxd", tmp]
            try:
                card.main()
            finally:
                sys.argv = argv
            for name in ("card.svg", "stack.svg"):
                ET.parse(Path(tmp) / name)

    def test_main_creates_missing_output_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "nested" / "dir"
            argv = sys.argv
            sys.argv = ["card.py", "m3lonxd", str(out)]
            try:
                card.main()
            finally:
                sys.argv = argv
            self.assertTrue((out / "card.svg").is_file())

    def test_committed_assets_still_parse(self):
        for name in ("card.svg", "stack.svg"):
            ET.parse(ROOT / "assets" / name)


if __name__ == "__main__":
    unittest.main()
