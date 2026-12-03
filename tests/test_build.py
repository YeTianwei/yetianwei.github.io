import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import build  # noqa: E402

SITE = {"first_name": "Tianwei", "last_name": "Ye"}

SAMPLE = """
@InProceedings{demo2026,
    bibtex_show={true},
    abbr      = {ECCV 2026},
    arxiv     = {2603.12937},
    author    = {Ye*, Tianwei and Mei, Xiaoguang and Ma†, Jiayi},
    title     = {A {Nested} Title, with a comma},
    booktitle = "ECCV",
    pages     = {10--20},
    year      = 2026,
    abstract  = {Has = signs, commas, and {braces}.}
}

@Article{second2025,
    author = {Xia, Yifan},
    title  = {Second},
    year   = {2025}
}
"""


class ParseBibtex(unittest.TestCase):
    def setUp(self):
        self.entries = build.parse_bibtex(SAMPLE)

    def test_entries_and_keys(self):
        self.assertEqual([e["key"] for e in self.entries], ["demo2026", "second2025"])
        self.assertEqual(self.entries[0]["type"], "inproceedings")

    def test_value_forms(self):
        f = self.entries[0]["fields"]
        self.assertEqual(f["title"], "A Nested Title, with a comma")  # nested braces dropped
        self.assertEqual(f["booktitle"], "ECCV")  # quoted
        self.assertEqual(f["year"], "2026")  # bare
        self.assertEqual(f["pages"], "10–20")
        self.assertEqual(f["abstract"], "Has = signs, commas, and braces.")

    def test_malformed_input_is_reported(self):
        with self.assertRaises(build.BibError):
            build.parse_bibtex("@Article{broken, title = {never closed")


class Authors(unittest.TestCase):
    def test_marks_and_name_order(self):
        authors = build.parse_authors("Ye*, Tianwei and Ma†, Jiayi and Gim Hee Lee")
        self.assertEqual(authors[0], {"first": "Tianwei", "last": "Ye", "marks": "*"})
        self.assertEqual(authors[1], {"first": "Jiayi", "last": "Ma", "marks": "†"})
        self.assertEqual(authors[2], {"first": "Gim Hee", "last": "Lee", "marks": ""})

    def test_render_highlights_owner_and_links_coauthors(self):
        authors = build.parse_authors("Ye*, Tianwei and Mei, Xiaoguang and Ma†, Jiayi")
        out = build.render_authors(authors, SITE, {"Jiayi Ma": "https://example.org/ma"})
        self.assertIn('<strong class="me">Tianwei Ye<sup>*</sup></strong>', out)
        self.assertIn(", Xiaoguang Mei, and <a href=\"https://example.org/ma\"", out)
        self.assertTrue(out.endswith("Jiayi Ma</a><sup>†</sup>"))


class PublicBibtex(unittest.TestCase):
    def test_strips_page_only_fields_and_author_marks(self):
        raw = build.parse_bibtex(SAMPLE)[0]["raw"]
        public = build.public_bibtex(raw)
        for hidden in ("abbr", "arxiv", "abstract", "bibtex_show"):
            self.assertNotIn(hidden, public)
        self.assertIn("author    = {Ye, Tianwei and Mei, Xiaoguang and Ma, Jiayi}", public)
        self.assertIn("booktitle", public)


class Rendering(unittest.TestCase):
    def test_publication_escapes_and_buttons(self):
        entry = build.parse_bibtex(
            "@Article{x, title={A <b> & C}, author={Ye, Tianwei}, year={2026}, "
            "arxiv={1234.5678}, code={https://example.org/code}, bibtex_show={true}}"
        )[0]
        out = build.render_publication(entry, SITE, {})
        self.assertIn("A &lt;b&gt; &amp; C", out)
        self.assertIn("https://arxiv.org/abs/1234.5678", out)
        self.assertIn(">Code</a>", out)
        self.assertIn("data-bibtex", out)
        self.assertNotIn("Project Page", out)

    def test_missing_required_field_fails(self):
        entry = build.parse_bibtex("@Article{x, title={T}, year={2026}}")[0]
        with self.assertRaises(build.BibError):
            build.render_publication(entry, SITE, {})

    def test_missing_local_file_fails(self):
        entry = build.parse_bibtex("@Article{x, title={T}, author={Ye, Tianwei}, year={2026}, pdf={nope.pdf}}")[0]
        with self.assertRaises(build.BibError):
            build.render_publication(entry, SITE, {})

    def test_inline_markdown(self):
        out = build.inline_markdown("See [A & B](https://example.org/?a=1&b=2) <now>")
        self.assertEqual(
            out,
            'See <a href="https://example.org/?a=1&amp;b=2" target="_blank" rel="noopener">A &amp; B</a> &lt;now&gt;',
        )


if __name__ == "__main__":
    unittest.main()
