"""Ordinary text replies, unsupported relationships and a second export."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pymupdf as pdf

from demo import create_demo
from margindrift import analyze, render_pdf, run
from replies import descendants, index_page


class Discussions(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name)
        self.old, self.new = create_demo(self.path, chinese=True, discussion=True)

    def open_doc(self, path):
        doc = pdf.open(path)
        self.addCleanup(doc.close)
        return doc

    def test_three_replies_follow_a_page_move_only_after_approval(self):
        out = self.path / "result.pdf"
        review = self.path / "review.html"
        run(self.old, self.new, review)
        model = json.JSONDecoder().raw_decode(
            review.read_text("utf8").split("const model = ", 1)[1]
        )[0]
        rows = model["items"]
        self.assertEqual(len(rows), 6)
        root = rows[0]
        self.assertEqual(root["status"], "review")
        self.assertEqual(root["author"], "读者")
        self.assertEqual([r["parent"] for r in root["replies"]], [0, 0, 1])
        self.assertEqual(
            [r["title"] for r in root["replies"]], ["小林", "小许", "小周"]
        )
        unattended = self.path / "default.pdf"
        run(self.old, self.new, unattended, apply=True)
        with pdf.open(unattended) as check:
            self.assertFalse(any(a.irt_xref for p in check for a in p.annots()))
        decisions = self.path / "picks.json"
        decisions.write_text(
            json.dumps({"plan": model["plan"], "choices": {"1": 0}}), encoding="utf8"
        )
        count = run(self.old, self.new, out, apply=True, decisions=decisions)
        self.assertEqual((count["written"], count["replies"]), (1, 3))
        doc = self.open_doc(out)
        self.assertFalse(list(doc[0].annots()))
        page = doc[1]
        marks = list(page.annots())
        self.assertEqual(len(marks), 4)
        self.assertEqual(marks[0].info["content"], root["comment"])
        self.assertEqual(marks[3].irt_xref, marks[1].xref)
        self.assertEqual(marks[3].info["content"], root["replies"][2]["content"])
        self.assertEqual(
            descendants(index_page(page), marks[0].xref)[0], root["replies"]
        )
        again, _ = analyze(self.open_doc(self.old), doc, False)
        self.assertEqual(len(again), 6)
        self.assertEqual(again[0]["status"], "existing")

    def test_missing_replies_on_existing_parent_are_not_silently_merged(self):
        source, target = self.open_doc(self.old), self.open_doc(self.new)
        rows, mapping = analyze(source, target, False)
        del rows[0]["replies"]
        content = render_pdf(source, target, rows, mapping, {"1": 0})
        with pdf.open(stream=content, filetype="pdf") as result:
            again, _ = analyze(source, result, False)
        self.assertEqual(again[0]["status"], "existing")
        left = [r for r in again if r["kind"] == "Text"]
        self.assertEqual(len(left), 3)
        self.assertTrue(
            all(
                "not merged" in r["reason"] and r["status"] == "unresolved"
                for r in left
            )
        )

    def test_state_group_hidden_and_cycle_are_not_replies(self):
        source, target = self.open_doc(self.old), self.open_doc(self.new)
        page = source[0]
        root = next(page.annots())

        def add(name, parent):
            note = page.add_text_annot((10, 500), name)
            note.set_irt_xref(parent)
            note.update()
            return note

        status = add("Accepted", root.xref)
        source.xref_set_key(status.xref, "State", "(Accepted)")
        source.xref_set_key(status.xref, "StateModel", "(Review)")
        group = add("Grouped", root.xref)
        source.xref_set_key(group.xref, "RT", "/Group")
        hidden = add("Not visible", root.xref)
        hidden.set_flags(pdf.PDF_ANNOT_IS_NO_VIEW)
        loop = add("A", root.xref)
        second = add("B", loop.xref)
        loop.set_irt_xref(second.xref)
        rows, _ = analyze(source, target, False)
        self.assertEqual(len(rows[0]["replies"]), 3)
        self.assertEqual(
            {
                r["comment"]
                for r in rows
                if r["kind"] == "Text" and r["status"] == "unresolved"
            },
            {"Accepted", "Grouped", "", "A", "B"},
        )
        self.assertNotIn("Not visible", json.dumps(rows))

    def test_dates_and_subject_survive_and_out_of_order_links_resolve(self):
        source, target = self.open_doc(self.old), self.open_doc(self.new)
        page = source[0]
        _, a, _, c = list(page.annots())[:4]
        a.set_irt_xref(c.xref)
        a.set_info(
            subject="Follow-up",
            creationDate="D:20260101093000Z",
            modDate="D:20260101123000Z",
        )
        a.update()
        source.xref_set_key(c.xref, "RT", "/R")
        rows, mapping = analyze(source, target, False)
        self.assertEqual([r["parent"] for r in rows[0]["replies"]], [0, 1, 2])
        output = render_pdf(source, target, rows, mapping, {"1": 0})
        with pdf.open(stream=output, filetype="pdf") as doc:
            shifted = doc[1]
            moved = list(shifted.annots())
            self.assertEqual(moved[2].info["subject"], "Follow-up")
            self.assertEqual(moved[2].info["creationDate"], "D:20260101093000Z")
            self.assertEqual(moved[2].info["modDate"], "D:20260101123000Z")
            self.assertEqual(moved[2].irt_xref, moved[1].xref)
            self.assertEqual(moved[3].irt_xref, moved[2].xref)

    def test_missing_reply_aborts_output(self):
        source, target = self.open_doc(self.old), self.open_doc(self.new)
        rows, mapping = analyze(source, target, False)
        with (
            patch("margindrift.replies.copy_replies"),
            self.assertRaisesRegex(ValueError, "reply thread"),
        ):
            render_pdf(source, target, rows, mapping, {"1": 0})
