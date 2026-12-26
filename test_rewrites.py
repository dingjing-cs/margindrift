"""Reader-approved sentence search. Every move is a normal manual decision."""

import json
import struct
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import pymupdf as pdf

import margindrift as md
import studio
from demo import ferry_sheet
from rewrites import SentenceSearch, fuzzy, project_words


def example(zh):
    old, new = [ferry_sheet(revised, zh) for revised in (False, True)]
    return struct.pack(">II", len(old), len(new)) + old + new


def send(pair, route, **details):
    return studio.process(pair + json.dumps(details).encode(), route)


class Rewrites(unittest.TestCase):
    def test_preview_restore_export_both_languages(self):
        for zh in (False, True):
            with self.subTest(zh=zh):
                pair = example(zh)
                plan = json.loads(studio.process(pair, "/text"))
                (row,) = plan["items"]
                self.assertEqual((row["options"], row["status"]), ([], "unresolved"))
                key = plan["plan"]
                result = json.loads(
                    send(pair, "/find", id="1", plan=key, rewrite=True, images=True)
                )
                (hit,) = result["hits"]
                self.assertEqual(hit["method"], "sentence" if zh else "both")
                self.assertIn(
                    "三十分钟到北岸" if zh else "north pier thirty", hit["quote"][1]
                )
                self.assertTrue(hit["image"])
                self.assertNotIn("choices", result)
                self.assertEqual(json.loads(studio.process(pair, "/text")), plan)
                restore = json.loads(
                    send(pair, "/restore", plan=key, choices={"1": hit["manual"]})
                )
                self.assertEqual(restore["1"]["span"], hit["span"])
                note = "请到北岸。" if zh else "Meet at the north pier."
                choice = {"1": {"location": hit["manual"], "note": note}}
                data = send(pair, "/apply", plan=key, choices=choice)
                with pdf.open(stream=data, filetype="pdf") as doc:
                    page = doc[0]
                    mark, reply = page.annots()
                    self.assertEqual(mark.info["content"], row["comment"])
                    self.assertEqual(reply.irt_xref, mark.xref)
                    self.assertEqual(reply.info["content"], note)
                    items, _ = md.analyze(doc, doc, False)
                    self.assertEqual(items[0]["quote"][1], hit["quote"][1])
                    self.assertEqual(items[0]["status"], "existing")
                    with self.assertRaises(ValueError):
                        md.find_rewrites(items[0], key, None, doc)

    def test_deferred_lookup_bound_to_pair(self):
        with patch.object(studio, "EAGER_LIMIT", 0):
            pair = example(True)
            plan = json.loads(studio.process(pair, "/plan"))
            request = {
                "id": "1",
                "plan": plan["plan"],
                "rewrite": True,
                "images": True,
                "lookup": plan["items"][0]["lookup"],
            }
            result = json.loads(send(pair, "/find", **request))
            (hit,) = result["hits"]
            self.assertIn("clip", hit)
            self.assertNotIn("image", hit)
            with self.assertRaises(ValueError):
                send(example(False), "/find", **request)

    def test_reject_stale_or_ambiguous_search(self):
        pair = example(False)
        key = json.loads(studio.process(pair, "/text"))["plan"]
        params = {"id": "1", "plan": key, "rewrite": True}
        for extra in (
            {"plan": "other"},
            {"id": "2"},
            {"query": "ticket"},
            {"page": None},
        ):
            with self.subTest(extra=extra), self.assertRaises(ValueError):
                send(pair, "/find", **(params | extra))

    def test_no_guess_on_tied_sentences_or_short_selections(self):
        quote = "The manuscript was received on Thursday."
        n = len(quote)
        mapping = SimpleNamespace(text=quote * 2)
        self.assertIsNone(fuzzy(quote, mapping, [(0, n), (n, 2 * n)]))
        self.assertIsNone(project_words(mapping, SimpleNamespace(text="x" * 250001)))
        with pdf.open(stream=ferry_sheet(True, False), filetype="pdf") as doc:
            x = md.pdfmarks.TextMap(doc)
            engine = SentenceSearch(x, x)
            for length in (31, 301):
                with self.assertRaises(ValueError):
                    list(engine.candidates(0, length))

    def test_duplicate_revision_mark_is_skipped(self):
        pair = example(True)
        old, new, _ = studio.unpack(pair, False)
        with (
            pdf.open(stream=old, filetype="pdf") as src,
            pdf.open(stream=new, filetype="pdf") as dst,
        ):
            rows, y = md.analyze(src, dst, False)
            engine = SentenceSearch(md.pdfmarks.TextMap(src), y)
            (row,) = rows
            (first,) = md.find_rewrites(row, "test", engine, dst)["hits"]
            occupied = {(*first["span"], row["kind"], row["comment"])}
            result = md.find_rewrites(row, "test", engine, dst, existing=occupied)
            self.assertEqual((result["hits"], result["skipped"]), ([], 1))
