"""A cue for the reader must not turn a second choice into an automatic match."""

import unittest

import pymupdf as pdf

from demo import exhibition_sheet
from margindrift import AUTO, analyze, contrast, render_pdf, show_labels, wording_check
from pdfmarks import TextMap


class RuleCues(unittest.TestCase):
    def test_copied_paragraph_wins_bidirectionally_but_conflicts_with_original_label(
        self,
    ):
        for zh in (True, False):
            with (
                self.subTest(chinese=zh),
                pdf.open(stream=exhibition_sheet(False, zh), filetype="pdf") as a,
                pdf.open(stream=exhibition_sheet(True, zh), filetype="pdf") as b,
            ):
                rows, mapping = analyze(a, b, False)
                instruction, copy = rows
                self.assertEqual([r["status"] for r in rows], ["review", "review"])
                self.assertEqual(
                    instruction["reason"], "Adjacent modal wording changed"
                )
                self.assertEqual(
                    copy["reason"], "Another exact match is near the original label"
                )
                wrong, right = copy["options"]
                self.assertNotEqual(wrong["label"], copy["label"])
                self.assertEqual(right["label"], copy["label"])
                self.assertEqual([wrong["page"], right["page"]], [1, 2])
                self.assertTrue(wrong["exact"] and right["exact"])
                out = render_pdf(a, b, rows, mapping, {copy["id"]: 1})
                with pdf.open(stream=out, filetype="pdf") as check:
                    self.assertFalse(list(check[0].annots()))
                    page = check[1]
                    (mark,) = page.annots()
                    self.assertEqual(mark.info["content"], copy["comment"])

    def test_replacements_next_to_the_selection_in_both_languages(self):
        for a, b in [
            ("must not", "should not"),
            ("should", "must"),
            ("SHALL", "MAY"),
            ("可以", "必须"),
            ("应当", "可以"),
        ]:
            with self.subTest(a=a, b=b):
                old, new = (
                    ["Visitors " + a, "check in", "at the desk"],
                    ["Visitors " + b, "check in", "at the desk"],
                )
                self.assertIn(["modal-before", a, b], contrast(old, new))
                self.assertNotEqual(wording_check(old, new), AUTO)
                old, new = (
                    ["All", "visitors", a + " check in"],
                    ["All", "visitors", b + " check in"],
                )
                self.assertIn(["modal-after", a, b], contrast(old, new))
                self.assertNotEqual(wording_check(old, new), AUTO)

    def test_inconclusive_context_and_case_changes(self):
        for a, b in [
            ("must", "MUST"),
            ("may be", "should be"),
            ("shall", ""),
            ("mustard", "may"),
            ("foremost", "must"),
            ("notable", "optional"),
        ]:
            with self.subTest(a=a, b=b):
                old, new = [a, "arrive", "soon"], [b, "arrive", "soon"]
                self.assertEqual(contrast(old, new), [])
                self.assertEqual(wording_check(old, new), AUTO)

    def test_changed_guidance_keeps_unchanged_highlight_out_of_default(self):
        with pdf.open() as a, pdf.open() as b:
            for doc, word in ((a, "must not"), (b, "should not")):
                p = doc.new_page()
                p.insert_text(
                    (40, 60),
                    "Participants registered on the main roster for the afternoon session",
                )
                p.insert_text(
                    (40, 78),
                    "and guests of the host group "
                    + word
                    + " move the chairs until the final count.",
                )
                p.insert_text(
                    (40, 96),
                    "Ask the room coordinator for a list of available tables and shelf space.",
                )
                if doc is a:
                    p.add_highlight_annot(p.search_for("move the chairs"))
            (item,), _ = analyze(a, b, False)
            self.assertEqual(item["status"], "review")
            self.assertEqual(item["reason"], "Adjacent modal wording changed")
            self.assertIn(
                ["modal-before", "must not", "should not"],
                item["options"][0]["changes"],
            )

    def test_measurements_are_not_section_numbers(self):
        with pdf.open() as doc:
            page = doc.new_page()
            page.insert_text((32, 45), "0.84 Average weight")
            page.insert_text((32, 66), "12.6 Total duration")
            page.insert_text((32, 87), "1.2.3kg")
            mapping = TextMap(doc)
            for word in ("weight", "duration", "kg"):
                self.assertIsNone(mapping.line_label(mapping.text.index(word)))

    def test_labels_are_local_and_leave_the_ranking_untouched(self):
        with pdf.open() as doc:
            page = doc.new_page()
            for i, line in enumerate(
                [
                    "B2c) Some text",
                    "The first target",
                    "A4b1) Another target",
                    "3.1.4 A third target",
                ]
            ):
                page.insert_text((24, 50 + 25 * i), line)
            page = doc.new_page()
            page.insert_text((24, 50), "A fourth target refers to B2c) in a sentence.")
            page.insert_text((24, 80), "Fifth target")
            page.insert_text((24, 126), "第十二条 读者须登记", fontname="china-s")
            m = TextMap(doc)
            a, b, c, d, e = [
                i for i in range(len(m.text)) if m.text.startswith("target", i)
            ]
            self.assertEqual(
                [m.line_label(i) for i in (a, b, c, d, e)],
                ["B2c)", "A4b1)", "3.1.4", None, None],
            )
            self.assertEqual(m.line_label(m.text.index("读者")), "第十二条")
            row = {
                "span": [a, a + 6],
                "options": [{"span": [b, b + 6]}, {"span": [a, a + 6]}],
            }
            show_labels(row, m, m)
            self.assertEqual(row["label"], "B2c)")
            self.assertEqual([o["label"] for o in row["options"]], ["A4b1)", "B2c)"])
            row = {
                "span": [a, a + 6],
                "options": [{"span": [b, b + 6]}, {"span": [c, c + 6]}],
            }
            show_labels(row, m, m)
            self.assertNotIn("label", row)
