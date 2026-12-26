"""An optional reviewer reply must stay attached to exactly one approved location."""

import json
import tempfile
import unittest
from pathlib import Path

import pymupdf as pdf

from demo import create_demo
from margindrift import analyze, file_key, plan_key, render_pdf, run, validate_choices
from replies import descendants, index_page

MESSAGE = "周日改在北门集合 🧭\n带好观察卡。"


class RevisionNotes(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)

    def pair(self, **kwargs):
        self.a, self.b = create_demo(self.path, **kwargs)
        self.old, self.new = pdf.open(self.a), pdf.open(self.b)
        self.addCleanup(self.old.close)
        self.addCleanup(self.new.close)
        self.rows, self.mapping = analyze(self.old, self.new, False)
        self.key = plan_key(file_key(self.a), file_key(self.b), self.rows)

    def apply(self, choice):
        path = self.path / "decisions.json"
        path.write_text(
            json.dumps({"plan": self.key, "choices": {"1": choice}}), encoding="utf8"
        )
        return run(self.a, self.b, self.path / "output.pdf", apply=True, decisions=path)

    def test_note_does_not_change_original_author_or_require_a_thread(self):
        self.pair(chinese=True, birdwalk=True)
        inputs = self.a.read_bytes(), self.b.read_bytes()
        counts = self.apply({"location": 0, "note": MESSAGE})
        self.assertEqual(counts["written"], 1)
        self.assertEqual(counts["revision_notes"], 1)
        self.assertNotIn("replies", counts)
        self.assertEqual(inputs, (self.a.read_bytes(), self.b.read_bytes()))
        with pdf.open(self.path / "output.pdf") as out:
            page = out[0]
            parent, reply = list(page.annots())
            self.assertEqual(parent.info["title"], self.rows[0]["author"])
            self.assertEqual(parent.info["content"], self.rows[0]["comment"])
            self.assertEqual(reply.irt_xref, parent.xref)
            self.assertEqual(reply.info["content"], MESSAGE)
            self.assertEqual(reply.info["title"], "Revision note")
            self.assertEqual(reply.info["subject"], "MarginDrift")
            self.assertFalse(reply.info["creationDate"] or reply.info["modDate"])
            second, _ = analyze(self.old, out, False)
            self.assertEqual(second[0]["status"], "existing")

    def test_one_direct_reply_preserves_deeper_descendants_on_a_page_move(self):
        self.pair(discussion=True, chinese=True)
        p = self.old[0]
        _, a, _, c = list(p.annots())[:4]
        a.set_irt_xref(c.xref)
        a.update()
        rows, mapping = analyze(self.old, self.new, False)
        original = json.dumps(rows)
        self.assertEqual([r["parent"] for r in rows[0]["replies"]], [0, 1, 2])
        content = render_pdf(
            self.old, self.new, rows, mapping, {"1": 0}, {"1": MESSAGE}
        )
        self.assertEqual(json.dumps(rows), original)
        with pdf.open(stream=content, filetype="pdf") as doc:
            page = doc[1]
            root, first, extra, child, final = list(page.annots())
            self.assertEqual(extra.irt_xref, root.xref)
            self.assertEqual(extra.info["content"], MESSAGE)
            self.assertEqual(child.irt_xref, first.xref)
            self.assertEqual(final.irt_xref, child.xref)
            again, _ = analyze(self.old, doc, False)
            self.assertEqual(again[0]["status"], "existing")
            self.assertEqual(len(again), len(rows))
            extra.set_info(title="Another reader")
            extra.update()
            mismatch, _ = analyze(self.old, doc, False)
            self.assertEqual(sum("not merged" in r["reason"] for r in mismatch), 3)

    def test_split_selection_keeps_both_replies_on_first_page(self):
        self.pair(page_break=True)
        counts = self.apply({"location": 0, "note": MESSAGE})
        self.assertEqual(
            [
                counts[k]
                for k in ("written", "continuations", "replies", "revision_notes")
            ],
            [1, 1, 1, 1],
        )
        with pdf.open(self.path / "output.pdf") as doc:
            page = doc[0]
            root = next(page.annots())
            entries, _ = descendants(index_page(page), root.xref)
            self.assertEqual([entry["parent"] for entry in entries], [0, 0])
            self.assertEqual(entries[1]["content"], MESSAGE)
            self.assertEqual(entries[0], self.rows[0]["replies"][0])
            second = doc[1]
            (end,) = second.annots()
            self.assertFalse(end.info["content"])

    def test_reject_invalid_notes_and_unselected_locations_before_creating_pdf(self):
        self.pair()
        invalid = [
            None,
            [],
            False,
            {},
            1,
            "",
            " \n\t",
            "\x00a",
            "1\r2",
            "a\ud800",
            "\x85x",
            "a" * 281,
            "🐦" * 141,
        ]
        options = [{"location": 0, "note": n} for n in invalid]
        options.extend(
            [
                {"location": 0},
                {"note": MESSAGE},
                {"location": 0, "note": MESSAGE, "title": "Reviewer"},
                {"location": True, "note": MESSAGE},
                {"location": 999, "note": MESSAGE},
                {"location": {"location": 0, "note": "nested"}, "note": MESSAGE},
                {"location": "0.4." + 24 * "a", "note": MESSAGE},
            ]
        )
        for option in options:
            with self.subTest(option=option), self.assertRaises(ValueError):
                self.apply(option)
            self.assertFalse((self.path / "output.pdf").exists())
        with self.assertRaisesRegex(ValueError, "selected location"):
            render_pdf(
                self.old, self.new, self.rows, self.mapping, {"1": 0}, {"2": "orphan"}
            )

    def test_unicode_limit_counts_utf16_units_and_preserves_spaces(self):
        self.pair()
        for value in ["🐦" * 140, "好" * 280, " \t (12) \\ \n "]:
            choices = {
                "plan": self.key,
                "choices": {"1": {"note": value, "location": 0}, "2": 0},
            }
            self.assertEqual(
                validate_choices(choices, self.key, self.rows),
                ({"1": 0, "2": 0}, {"1": value}),
            )
