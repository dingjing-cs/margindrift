"""Independent output grading, including multi-location highlights."""

import tempfile
import unittest
from pathlib import Path

import pymupdf as pdf

from compare_outputs import grade, inside
from edits import adaptive, fixed
from pdfmarks import TextMap


class SideLookup(unittest.TestCase):
    def test_shorter_context_recovers_an_edit_after_another_change(self):
        old = "a" * 32 + "abcdefghij" + "old" + "klmnopqrst" + "z" * 32
        new = "b" * 32 + "abcdefghij" + "revised" + "klmnopqrst" + "z" * 32
        self.assertIsNone(fixed(old, new, 42, 45))
        self.assertEqual(adaptive(old, new, 42, 45), (42, 49))
        self.assertIsNone(adaptive(old, new * 2, 42, 45))

    def test_closed_gap_has_no_destination_for_either_rule(self):
        old = "a" * 42 + "old" + "z" * 42
        new = old.replace("old", "")
        for rule in (fixed, adaptive):
            self.assertIsNone(rule(old, new, 42, 45))


class OutputScoring(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "out.pdf"
        self.doc = pdf.open()
        self.addCleanup(self.doc.close)
        self.page = self.doc.new_page()
        self.page.insert_text((72, 72), "apple pear apple")
        self.text = TextMap(self.doc)
        self.assertEqual(self.text.text, "applepearapple")

    def mark(self, tag, *spans):
        boxes = [self.text.geometry(*span)[1][0].quad for span in spans]
        note = self.page.add_highlight_annot(boxes)
        note.set_info(content=tag)
        note.update()

    def test_grade_separates_extra_coverage_from_exact_and_wrong_hits(self):
        refs = {f"MDProbe-short-{i}": [9, 14, 1] for i in range(5)}
        self.mark("MDProbe-short-0", (9, 14))
        self.mark("MDProbe-short-1", (0, 5))
        self.mark("MDProbe-short-2", (0, 5), (9, 14))
        self.mark("extra note\nMDProbe-short-3", (10, 14))
        self.doc.save(self.path)
        counts = grade(self.path, self.text, refs)["short"]
        self.assertEqual(counts["total"], 5)
        for field in (
            "exact",
            "extra",
            "partial",
            "elsewhere",
            "absent",
            "comment_modified",
        ):
            self.assertEqual(counts[field], 1, field)

    def test_duplicate_id_is_not_silently_overwritten(self):
        self.mark("MDProbe-short-0", (0, 5))
        self.mark("MDProbe-short-0", (9, 14))
        self.doc.save(self.path)
        with self.assertRaisesRegex(ValueError, "duplicate"):
            grade(self.path, self.text, {"MDProbe-short-0": [9, 14, 1]})

    def test_sloping_search_results_use_the_quad_not_its_bounding_box(self):
        quad = pdf.Quad((0, 0), (50, 2), (0, 10), (50, 12))
        self.assertTrue(inside(quad, 45, 8))
        self.assertFalse(inside(quad, 45, 1))
        self.assertFalse(inside(quad, 5, 11))
