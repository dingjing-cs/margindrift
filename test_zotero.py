"""In-memory fixtures for the two optional Zotero PDF fields. No worker required."""

import json
import struct
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pymupdf as pdf

import margindrift as md
import pdfmarks
import studio
from demo import create_demo

AUTHOR = "测试员 (A)"
TAGS = ["reading 🧭", "课题 / 甲", 'a\\b <tag> "</script>"']
ROOT = Path(__file__).resolve().parent


def put(doc, mark, key, text):
    doc.xref_set_key(mark.xref, key, pdf.get_pdf_str(text))


def set_fields(doc, *, hidden=False):
    page = doc[0]
    mark = next(page.annots())
    mark.set_info(title=AUTHOR)
    if hidden:
        mark.set_flags(pdf.PDF_ANNOT_IS_NO_VIEW)
    mark.update()
    put(doc, mark, "Zotero:Key", "SAMPLE34")
    put(doc, mark, "Zotero:AuthorName", AUTHOR)
    put(doc, mark, "Zotero:Tags", json.dumps(TAGS))
    put(doc, mark, "Zotero:Extra", "not included")


def inputs(*, hidden=False):
    with pdf.open(ROOT / "notes.pdf") as src:
        set_fields(src, hidden=hidden)
        return src.tobytes(), (ROOT / "revision.pdf").read_bytes()


def packet():
    a, b = inputs()
    return struct.pack(">II", len(a), len(b)) + a + b


class ZoteroFields(unittest.TestCase):
    def test_studio_opt_in_copies_only_verified_fields(self):
        files = packet()
        review = json.loads(studio.process(files, "/text"))
        expected = {"author": AUTHOR, "tags": TAGS}
        self.assertEqual(review["items"][0]["zotero"], expected)
        self.assertNotIn("zotero", review["items"][1])
        for keep in (False, True):
            request = {"plan": review["plan"], "choices": {"1": 0}}
            if keep:
                request["zotero"] = True
            data = studio.process(files + json.dumps(request).encode(), "/apply")
            with pdf.open(stream=data, filetype="pdf") as output:
                page = output[2]
                result = next(page.annots())
                self.assertEqual(result.info["title"], AUTHOR)
                self.assertEqual(
                    pdfmarks.zotero_metadata(output, result), expected if keep else {}
                )
                for key in ("Zotero:Key", "Zotero:Extra"):
                    self.assertEqual(output.xref_get_key(result.xref, key)[0], "null")
                self.assertNotIn("SAMPLE34", result.info["id"])

    def test_decisions_cannot_replace_fields(self):
        files = packet()
        key = json.loads(studio.process(files, "/text"))["plan"]
        for value in ("true", 1, {"tags": ["untrusted"]}):
            request = {"plan": key, "choices": {"1": 0}, "zotero": value}
            with self.assertRaisesRegex(ValueError, "preference"):
                studio.process(files + json.dumps(request).encode(), "/apply")

    def test_bad_tags_and_conflicting_author_are_skipped_independently(self):
        with pdf.open(ROOT / "notes.pdf") as doc:
            set_fields(doc)
            page = doc[0]
            mark = next(page.annots())
            put(doc, mark, "Zotero:AuthorName", "other person")
            self.assertEqual(
                pdfmarks.zotero_metadata(doc, mark), {"tags": TAGS, "skipped": True}
            )
            put(doc, mark, "Zotero:AuthorName", AUTHOR)
            for raw in (
                "not json",
                "{}",
                '["a", 9]',
                '["\\u0000"]',
                '["\\ud800"]',
                json.dumps(["t"] * 65),
                json.dumps(["a" * 129]),
                " " * 8193,
                "[" * 1300,
            ):
                put(doc, mark, "Zotero:Tags", raw)
                self.assertEqual(
                    pdfmarks.zotero_metadata(doc, mark),
                    {"author": AUTHOR, "skipped": True},
                )
            doc.xref_set_key(mark.xref, "Zotero:Tags", "[(private)]")
            self.assertEqual(
                pdfmarks.zotero_metadata(doc, mark), {"author": AUTHOR, "skipped": True}
            )

    def test_hidden_source_never_returns_fields(self):
        a, b = inputs(hidden=True)
        with (
            pdf.open(stream=a, filetype="pdf") as src,
            pdf.open(stream=b, filetype="pdf") as dst,
        ):
            items, _ = md.analyze(src, dst, False, zotero=True)
            self.assertNotIn("zotero", items[0])
            self.assertNotIn(AUTHOR, json.dumps(items, ensure_ascii=False))

    def test_portable_review_and_pdf_need_separate_consent(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            src, dst = folder / "a.pdf", folder / "b.pdf"
            a, b = inputs()
            src.write_bytes(a)
            dst.write_bytes(b)
            for keep in (False, True):
                page = folder / f"{keep}.html"
                md.run(src, dst, page, images=False, zotero=keep)
                html = page.read_text(encoding="utf8")
                self.assertNotIn('</script>"', html)
                model = json.JSONDecoder().raw_decode(
                    html.split("const model = ", 1)[1]
                )[0]
                self.assertEqual("zotero" in model["items"][0], keep)
                decisions = folder / "decisions.json"
                decisions.write_text(
                    json.dumps(
                        {"plan": model["plan"], "choices": {"1": 0}, "zotero": True}
                    ),
                    encoding="utf8",
                )
                out = folder / f"{keep}.pdf"
                counts = md.run(
                    src, dst, out, apply=True, decisions=decisions, zotero=keep
                )
                self.assertEqual(counts.get("zotero_copied", 0), int(keep))
                with pdf.open(out) as doc:
                    pg = doc[2]
                    self.assertEqual(
                        bool(pdfmarks.zotero_metadata(doc, next(pg.annots()))), keep
                    )
            self.assertEqual((src.read_bytes(), dst.read_bytes()), (a, b))

    def test_cross_page_only_first_part_inherits_fields(self):
        with tempfile.TemporaryDirectory() as tmp:
            a, b = create_demo(Path(tmp), page_break=True)
            with pdf.open(a) as src, pdf.open(b) as dst:
                set_fields(src)
                rows, mapping = md.analyze(src, dst, False)
                blob = md.render_pdf(src, dst, rows, mapping, {"1": 0}, zotero=True)
            with pdf.open(stream=blob, filetype="pdf") as doc:
                first, second = doc[0], doc[1]
                mark, reply = list(first.annots())
                self.assertEqual(pdfmarks.zotero_metadata(doc, mark)["tags"], TAGS)
                self.assertNotIn("Zotero:Tags", doc.xref_get_keys(reply.xref))
                self.assertEqual(
                    pdfmarks.zotero_metadata(doc, next(second.annots())), {}
                )

    def test_reopen_rejects_missing_field_before_save(self):
        files = packet()
        key = json.loads(studio.process(files, "/text"))["plan"]
        data = json.dumps({"plan": key, "choices": {"1": 0}, "zotero": True}).encode()
        with (
            patch.object(pdfmarks, "write_zotero_metadata"),
            self.assertRaisesRegex(ValueError, "verify Zotero"),
        ):
            studio.process(files + data, "/apply")
