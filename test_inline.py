"""Generated mixed /Annots arrays, no external files or network."""

import json
import struct
import tempfile
import unittest
from pathlib import Path

import pymupdf as pdf

from margindrift import run
from pdfmarks import HIDDEN, index_inline_marks, mark_refs
from studio import process


def make_pdf(*, shifted=False, inline=(), referenced=(), flags=0, indirect_array=False):
    with pdf.open() as doc:
        if shifted:
            doc.new_page()
        pg = doc.new_page()
        pg.insert_text(
            (50, 100), "Before the rain copy the first reading into the book."
        )
        pg.insert_text(
            (50, 130), "For the second reading ask the next person to check the dial."
        )
        refs = []
        for word in (*referenced, *inline):
            mark = pg.add_highlight_annot(pg.search_for(word))
            mark.set_info(content="Look at " + word, title="Sample reviewer")
            mark.set_flags(flags)
            mark.update()
            if word in inline:
                refs.append(doc.xref_object(mark.xref, compressed=True))
            else:
                refs.append(f"{mark.xref} 0 R")
        array = "[" + " ".join(refs) + "]"
        if indirect_array:
            xref = doc.get_new_xref()
            doc.update_object(xref, array)
            array = f"{xref} 0 R"
        doc.xref_set_key(pg.xref, "Annots", array)
        return doc.tobytes()


def encode(old, new):
    return struct.pack(">II", len(old), len(new)) + old + new


class InlineAnnotations(unittest.TestCase):
    def test_mixed_references_survive_preview_replay_and_write(self):
        old = make_pdf(referenced=("first",), inline=("second",), indirect_array=True)
        new = make_pdf(shifted=True)
        with pdf.open(stream=old, filetype="pdf") as doc:
            self.assertEqual(list(mark_refs(doc, 0))[-1], 0)
            index_inline_marks(doc)
            refs = list(mark_refs(doc, 0))
            self.assertTrue(all(refs))
            self.assertEqual(len(set(refs)), 2)
            index_inline_marks(doc)
            self.assertEqual(list(mark_refs(doc, 0)), refs)
        body = encode(old, new)
        data = json.loads(process(body, "/plan"))
        self.assertEqual(data["plan"], json.loads(process(body, "/text"))["plan"])
        self.assertEqual([r["quote"][1] for r in data["items"]], ["first", "second"])
        choices = {"plan": data["plan"], "choices": {"1": 0, "2": 0}}
        out = process(body + json.dumps(choices).encode(), "/apply")
        with pdf.open(stream=out, filetype="pdf") as doc:
            self.assertFalse(list(doc[0].annots()))
            self.assertEqual(
                [a.info["content"] for a in doc[1].annots()],
                ["Look at first", "Look at second"],
            )
        again = json.loads(process(encode(old, out), "/text"))
        self.assertEqual([r["status"] for r in again["items"]], ["existing"] * 2)

    def test_existing_inline_mark_in_revision_is_retained_once(self):
        old = make_pdf(inline=("first", "second"))
        new = make_pdf(shifted=True, inline=("second",))
        with tempfile.TemporaryDirectory() as td:
            a, b, c, html, dec = [
                Path(td) / n for n in ("a.pdf", "b.pdf", "c.pdf", "r.html", "dec.json")
            ]
            a.write_bytes(old)
            b.write_bytes(new)
            run(a, b, html)
            model = json.JSONDecoder().raw_decode(
                html.read_text("utf8").split("const model = ", 1)[1]
            )[0]
            self.assertEqual(model["items"][1]["status"], "existing")
            dec.write_text(
                json.dumps({"plan": model["plan"], "choices": {"1": 0}}),
                encoding="utf8",
            )
            run(a, b, c, apply=True, decisions=dec)
            self.assertEqual((a.read_bytes(), b.read_bytes()), (old, new))
            with pdf.open(c) as doc:
                self.assertEqual(
                    [a.info["content"] for a in doc[1].annots()],
                    ["Look at second", "Look at first"],
                )

    def test_hidden_marks_cannot_become_visible_or_leak_into_review_text(self):
        for flag in (
            pdf.PDF_ANNOT_IS_HIDDEN,
            pdf.PDF_ANNOT_IS_INVISIBLE,
            pdf.PDF_ANNOT_IS_NO_VIEW,
        ):
            with self.subTest(flag=flag):
                self.assertTrue(flag & HIDDEN)
                old = make_pdf(inline=("second",), referenced=("first",), flags=flag)
                body = encode(old, make_pdf(shifted=True))
                raw = process(body, "/plan")
                self.assertNotIn(b"Sample reviewer", raw)
                self.assertNotIn(b"Look at", raw)
                data = json.loads(raw)
                self.assertEqual(len(data["items"]), 2)
                for row in data["items"]:
                    self.assertEqual(row["status"], "unresolved")
                    self.assertNotIn("span", row)
                    self.assertNotIn("image", row)
                    self.assertFalse(row["options"])
                with self.assertRaisesRegex(ValueError, "Invalid selection"):
                    process(
                        body
                        + json.dumps(
                            {"plan": data["plan"], "choices": {"1": 0}}
                        ).encode(),
                        "/apply",
                    )
