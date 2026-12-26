"""A single decision can cover two revised pages but never a footer."""

import json
import tempfile
import unittest
from pathlib import Path

import pymupdf as pdf

from demo import create_demo
from margindrift import analyze, plan_key, run
from pdfmarks import TextMap


class PageBreak(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)

    def test_explicit_choice_writes_two_marks_with_one_thread(self):
        for zh in (True, False):
            with self.subTest(chinese=zh):
                folder = self.folder / str(zh)
                old, new = create_demo(folder, chinese=zh, page_break=True)
                report, out = folder / "review.html", folder / "result.pdf"
                self.assertEqual(run(old, new, report), {"review": 1})
                model = json.JSONDecoder().raw_decode(
                    report.read_text("utf8").split("const model = ", 1)[1]
                )[0]
                (row,) = model["items"]
                (option,) = row["options"]
                self.assertTrue(row["reason"].startswith("Check both pages"))
                self.assertEqual(option["footer"], "1")
                self.assertEqual(option["quote"][1], row["quote"][1])
                self.assertNotIn("changes", option)
                parts = option["parts"]
                self.assertEqual([p["page"] for p in parts], [1, 2])
                self.assertTrue(all(p["image"]["boxes"] for p in parts))
                with self.assertRaisesRegex(ValueError, "No approved moves"):
                    run(old, new, out, apply=True)
                self.assertFalse(out.exists())
                decisions = folder / "decisions.json"
                decisions.write_text(
                    json.dumps({"plan": model["plan"], "choices": {"1": 0}}),
                    encoding="utf8",
                )
                count = run(old, new, out, apply=True, decisions=decisions)
                self.assertEqual(
                    count, {"review": 1, "written": 1, "continuations": 1, "replies": 1}
                )
                with pdf.open(out) as doc, pdf.open(old) as src:
                    mapping = TextMap(doc)
                    first, second = doc[0], doc[1]
                    parent, reply = list(first.annots())
                    (continuation,) = list(second.annots())
                    self.assertEqual(parent.info["content"], row["comment"])
                    self.assertEqual(reply.irt_xref, parent.xref)
                    self.assertEqual(
                        reply.info["content"], row["replies"][0]["content"]
                    )
                    self.assertFalse(continuation.info["content"])
                    for i, mark in enumerate((parent, continuation)):
                        self.assertEqual(
                            list(mapping.locate(i, mark.vertices)), parts[i]["span"]
                        )
                    self.assertEqual(
                        analyze(src, doc, False)[0][0]["status"], "existing"
                    )
                    second.delete_annot(continuation)
                    item = analyze(src, doc, False)[0][0]
                    self.assertEqual(item["status"], "unresolved")
                    self.assertIn("Part of", item["reason"])
                    self.assertFalse(item["options"])

    def test_both_spans_are_bound_to_the_decision(self):
        old, new = create_demo(self.folder, page_break=True)
        with pdf.open(old) as src, pdf.open(new) as dst:
            rows, _ = analyze(src, dst, False)
        before = plan_key("a", "b", rows)
        rows[0]["options"][0]["parts"][1]["span"][0] -= 1
        self.assertNotEqual(before, plan_key("a", "b", rows))

    def ranges(
        self,
        footer="",
        y=766,
        left="first",
        right="second",
        blank=False,
        expected="firstsecond",
    ):
        with pdf.open() as doc:
            page = doc.new_page(width=612, height=792)
            page.insert_text((60, 540), left)
            if footer:
                page.insert_text((290, y), footer)
            if blank:
                doc.new_page()
            doc.new_page().insert_text((60, 56), right)
            mapping = TextMap(doc)
            return mapping.destination_ranges(doc, 0, len(mapping.text), expected)

    def test_adjacent_exact_text_with_or_without_a_page_number(self):
        self.assertEqual(self.ranges(), [[0, 5], [5, 11]])
        self.assertEqual(self.ranges("1"), [[0, 5], [6, 12]])

    def test_do_not_drop_other_material(self):
        for args in (
            {"footer": "2"},
            {"footer": "1", "y": 610},
            {"footer": "p. 1"},
            {"left": "first1"},
            {"right": "other"},
            {"blank": True},
            {"left": "fi", "right": "rstsecond"},
            {"left": "firstseco", "right": "nd"},
        ):
            with (
                self.subTest(args=args),
                self.assertRaisesRegex(ValueError, "crosses a page"),
            ):
                self.ranges(**args)
