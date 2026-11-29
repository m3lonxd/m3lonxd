"""Unit tests for scripts/cards.py (stats + languages cards). No network access."""
import io
import json
import os
import re
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import cards  # noqa: E402

SVG_NS = "{http://www.w3.org/2000/svg}"


def repo(commits=0, langs=()):
    return {
        "stargazerCount": 0,
        "defaultBranchRef": {"target": {"history": {"totalCount": commits}}},
        "languages": {"edges": [{"size": s, "node": {"name": n, "color": "#000"}} for n, s in langs]},
    }


def user(repos, total=None, contributions=0):
    return {
        "createdAt": "2020-01-01T00:00:00Z",
        "contributionsCollection": {"contributionCalendar": {"totalContributions": contributions}},
        "repositories": {"totalCount": len(repos) if total is None else total, "nodes": repos},
    }


def texts(svg):
    return [t.text for t in ET.fromstring(svg).iter(SVG_NS + "text")]


class LanguagesCardTests(unittest.TestCase):
    def sample(self):
        return user([repo(langs=[("Python", 600), ("Rust", 300)]), repo(langs=[("Python", 100)])])

    def test_percentages_are_aggregated_across_repos(self):
        t = texts(cards.langs_card(self.sample()))
        self.assertIn("Python", t)
        self.assertIn("Rust", t)
        self.assertIn("70.0%", t)  # 700 / 1000
        self.assertIn("30.0%", t)

    def test_languages_ordered_by_size_descending(self):
        t = texts(cards.langs_card(user([repo(langs=[("Go", 10), ("C", 90), ("Zig", 50)])])))
        names = [x for x in t if x in {"Go", "C", "Zig"}]
        self.assertEqual(names, ["C", "Zig", "Go"])

    def test_percentages_sum_to_one_hundred(self):
        svg = cards.langs_card(user([repo(langs=[("A", 1), ("B", 1), ("C", 1)])]))
        total = sum(float(p.rstrip("%")) for p in texts(svg) if p and re.fullmatch(r"[\d.]+%", p))
        self.assertAlmostEqual(total, 100.0, delta=0.2)

    def test_only_top_six_languages_shown(self):
        langs = [(f"L{i}", 100 - i) for i in range(9)]
        t = texts(cards.langs_card(user([repo(langs=langs)])))
        shown = [x for x in t if re.fullmatch(r"L\d", x)]
        self.assertEqual(shown, [f"L{i}" for i in range(6)])

    def test_skipped_languages_are_excluded(self):
        t = texts(cards.langs_card(user([repo(langs=[("Python", 10), ("Dockerfile", 9999), ("Makefile", 9999)])])))
        self.assertNotIn("Dockerfile", t)
        self.assertNotIn("Makefile", t)
        self.assertIn("100.0%", t)

    def test_output_is_valid_svg_with_expected_size(self):
        root = ET.fromstring(cards.langs_card(self.sample()))
        self.assertEqual((root.get("width"), root.get("height")), ("400", "196"))
        self.assertEqual(root.get("aria-label"), "Languages")

    def test_bar_segment_widths_fill_the_bar(self):
        svg = cards.langs_card(self.sample())
        widths = [float(w) for w in re.findall(r'<rect x="[\d.]+" y="52" width="([\d.]+)" height="14"', svg)]
        self.assertAlmostEqual(sum(widths), 176.0, delta=0.05)

    def test_language_name_is_escaped(self):
        svg = cards.langs_card(user([repo(langs=[("C<&>", 5)])]))
        ET.fromstring(svg)
        self.assertIn("C&lt;&amp;&gt;", svg)

    def test_deterministic(self):
        self.assertEqual(cards.langs_card(self.sample()), cards.langs_card(self.sample()))


class StatsCardTests(unittest.TestCase):
    def test_values_are_rendered_with_thousands_separators(self):
        u = user([repo(commits=1200), repo(commits=34)], total=2, contributions=4567)
        t = texts(cards.stats_card(u))
        self.assertIn("2", t)
        self.assertIn("1,234", t)
        self.assertIn("4,567", t)

    def test_labels_present(self):
        t = texts(cards.stats_card(user([])))
        for label in ("PUBLIC REPOSITORIES", "COMMITS ACROSS REPOS", "CONTRIBUTIONS, LAST YEAR"):
            self.assertIn(label, t)

    def test_commits_summed_over_all_repos(self):
        t = texts(cards.stats_card(user([repo(commits=1), repo(commits=2), repo(commits=3)])))
        self.assertIn("6", t)

    def test_repo_count_uses_total_count_not_node_length(self):
        t = texts(cards.stats_card(user([repo()], total=250)))
        self.assertIn("250", t)

    def test_valid_svg_and_title(self):
        root = ET.fromstring(cards.stats_card(user([])))
        self.assertEqual(root.get("aria-label"), "Activity")
        self.assertEqual((root.get("width"), root.get("height")), ("400", "196"))

    def test_deterministic(self):
        u = user([repo(commits=5)], contributions=9)
        self.assertEqual(cards.stats_card(u), cards.stats_card(u))


class FrameTests(unittest.TestCase):
    def test_title_is_uppercased_in_banner_and_raw_in_label(self):
        svg = cards.frame(300, 100, "Hello", "")
        self.assertIn(">HELLO</text>", svg)
        self.assertIn('aria-label="Hello"', svg)

    def test_title_is_xml_escaped(self):
        svg = cards.frame(300, 100, "A&B<C>", "")
        ET.fromstring(svg)
        self.assertIn("A&amp;B&lt;C&gt;", svg)

    def test_dimensions_and_border(self):
        svg = cards.frame(321, 123, "T", "")
        self.assertIn('width="321" height="123" viewBox="0 0 321 123"', svg)
        self.assertIn('width="309" height="111" fill="none"', svg)

    def test_inner_markup_is_embedded(self):
        self.assertIn('<g id="marker"/>', cards.frame(300, 100, "T", '<g id="marker"/>'))

    def test_font_is_embedded_as_base64(self):
        self.assertIn("data:font/woff2;base64,", cards.frame(300, 100, "T", ""))

    def test_banner_width_grows_with_title(self):
        def w(title):
            m = re.search(r'<rect x="18" y="14" width="([\d.]+)"', cards.frame(300, 100, title, ""))
            return float(m.group(1))
        self.assertGreater(w("LONGER TITLE"), w("TI"))


class NetworkAndFigureTests(unittest.TestCase):
    def test_network_draws_six_nodes_and_a_hub(self):
        out = cards.network(50, 50)
        self.assertEqual(out.count("<line"), 6)
        self.assertEqual(out.count("<circle"), 7)

    def test_figure_embeds_png_with_position(self):
        out = cards.figure("card-eyes.png", 1, 2, 3, 4)
        self.assertIn('x="1" y="2" width="3" height="4"', out)
        self.assertIn("data:image/png;base64,iVBOR", out)

    def test_fills_cycle_has_six_entries_ending_in_none(self):
        self.assertEqual(len(cards.FILLS), 6)
        self.assertEqual(cards.FILLS[-1], "none")


class FetchTests(unittest.TestCase):
    def fake_urlopen(self, payload):
        resp = io.BytesIO(json.dumps(payload).encode())
        resp.__enter__ = lambda s=resp: s
        resp.__exit__ = lambda *a: False
        return mock.patch.object(cards.urllib.request, "urlopen", return_value=resp)

    def test_returns_user_node(self):
        with self.fake_urlopen({"data": {"user": {"createdAt": "x"}}}) as m:
            self.assertEqual(cards.fetch("me", "tok"), {"createdAt": "x"})
        req = m.call_args[0][0]
        self.assertEqual(req.get_header("Authorization"), "bearer tok")
        body = json.loads(req.data)
        self.assertEqual(body["variables"], {"login": "me"})
        self.assertIn("contributionCalendar", body["query"])

    def test_graphql_errors_exit(self):
        with self.fake_urlopen({"errors": [{"message": "boom"}]}):
            with self.assertRaises(SystemExit) as cm:
                cards.fetch("me", "tok")
        self.assertIn("boom", str(cm.exception))


class MainTests(unittest.TestCase):
    def run_main(self, argv, env):
        with mock.patch.object(sys, "argv", argv), mock.patch.dict(os.environ, env, clear=False), \
                redirect_stdout(io.StringIO()):
            cards.main()

    def test_missing_token_exits(self):
        env = {k: v for k, v in os.environ.items() if k != "GITHUB_TOKEN"}
        with mock.patch.dict(os.environ, env, clear=True), mock.patch.object(sys, "argv", ["cards.py", "me", "x"]):
            with self.assertRaises(SystemExit) as cm:
                cards.main()
        self.assertIn("GITHUB_TOKEN", str(cm.exception))

    def test_writes_both_cards(self):
        u = user([repo(commits=3, langs=[("Python", 10)])], contributions=7)
        with tempfile.TemporaryDirectory() as tmp:
            out = os.path.join(tmp, "dist")
            with mock.patch.object(cards, "fetch", return_value=u):
                self.run_main(["cards.py", "me", out], {"GITHUB_TOKEN": "t"})
            for name in ("stats.svg", "langs.svg"):
                ET.parse(os.path.join(out, name))


if __name__ == "__main__":
    unittest.main()
