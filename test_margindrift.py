"""Run with python -m unittest. All PDFs are generated locally."""

import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import pymupdf as pdf

from anchors import edit_bounds, propose
from demo import create_demo
from margindrift import AUTO, analyze, contrast, file_key, report, run, wording_check
from pdfmarks import TextMap


class Locator(unittest.TestCase):
    left = "Thefirstsentencehasenoughdetailtoidentifythispassage."
    right = "Thesecondsentencecontainsadditionalcontextfortheanchor."

    def find(self, q, y):
        x = self.left + q + self.right
        return propose(x, y, len(self.left), len(self.left) + len(q))

    def test_move_over_a_decoy(self):
        quote = "afieldnote"
        decoy = "X" * 80 + quote + "Y" * 80
        dest = decoy + self.left + quote + self.right
        options, reason = self.find(quote, dest)
        self.assertEqual(reason, AUTO)
        self.assertEqual(options[0].start, dest.rindex(quote))

    def test_ambiguous_is_held(self):
        passage = self.left + "note" + self.right
        self.assertEqual(self.find("note", passage * 2)[1], "Similar passages compete")

    def test_revision_even_when_an_exact_hit_exists(self):
        dest = "x" * 80 + "8minutes" + "x" * 80 + self.left + "12minutes" + self.right
        options, reason = self.find("8minutes", dest)
        self.assertEqual(reason, "Selected text changed")
        self.assertEqual(dest[options[0].start : options[0].end], "12minutes")

    def test_removed_text(self):
        self.assertEqual(self.find("missing", self.left + self.right)[0], [])
        self.assertNotEqual(
            self.find("missing", "x" * 80 + "missing" + "z" * 80)[1], AUTO
        )

    def test_edit_bounds_require_both_unique_neighbours_in_order(self):
        l, r = self.left, self.right
        old = l + "abriefphrase" + r
        a, b = len(l), len(l) + len("abriefphrase")
        self.assertEqual(edit_bounds(old, l + r, a, b), (a, a))
        self.assertEqual(edit_bounds(old, l + "new" + r, a, b), (a, a + 3))
        for changed in (l + r + l + r, old, r + l, l + "s" * 200 + r):
            self.assertIsNone(edit_bounds(old, changed, a, b))
        self.assertIsNone(edit_bounds(old + old, l + r, a, b))

    def test_explicit_numbers_and_negation(self):
        x = self.left + "1.5kg" + "signal" + self.right
        first = x.index("signal")
        self.assertEqual(
            propose(x, x.replace("1.5kg", "2.5kg"), first, first + 6)[1],
            "Nearby number changed",
        )
        self.assertNotEqual(
            wording_check(["", "now here", ""], ["", "nowhere", ""]), AUTO
        )
        self.assertNotEqual(
            wording_check(["do not", "move", ""], ["do", "move", ""]), AUTO
        )
        self.assertNotEqual(
            wording_check(["不可", "修改", ""], ["可以", "修改", ""]), AUTO
        )

    def test_limit_repetition(self):
        self.assertEqual(self.find("common", "common" * 251)[0], [])

    def test_show_the_actual_edits(self):
        before = ["do not store at -12.5 degrees", "8 minutes", "with 5% loss"]
        after = ["do store at +12.5 degrees", "12 minutes", "with 15% loss"]
        self.assertEqual(
            contrast(before, after),
            [
                ["selection", "8 minutes", "12 minutes"],
                ["numbers-before", "-12.5", "+12.5"],
                ["negation-before", "not", ""],
                ["numbers-after", "5%", "15%"],
            ],
        )
        self.assertEqual(
            wording_check(["-3.1", "x", ""], ["+3.1", "x", ""]), "Nearby number changed"
        )
        self.assertEqual(contrast(["禁止", "操作", ""], ["禁止", "操作", ""]), [])


class PdfReview(unittest.TestCase):
    def test_birdwalk_same_phrases_different_context(self):
        for chinese in (False, True):
            with self.subTest(chinese=chinese), TemporaryDirectory() as temp:
                old, new = create_demo(temp, chinese=chinese, birdwalk=True)
                with pdf.open(old) as a, pdf.open(new) as b:
                    items, _ = analyze(a, b, False)
                    self.assertEqual(
                        [r["status"] for r in items],
                        ["ready", "ready", "review", "ready"],
                    )
                    for r in items:
                        self.assertEqual(r["quote"][1], r["options"][0]["quote"][1])
                    self.assertIn(
                        "周六" if chinese else "Saturday", items[0]["quote"][2]
                    )
                    self.assertIn(
                        "周日" if chinese else "Sunday",
                        items[0]["options"][0]["quote"][2],
                    )
                    self.assertEqual(items[2]["reason"], "Nearby number changed")

    def setUp(self):
        td = TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.dir = Path(td.name)
        self.old, self.new = create_demo(self.dir)
        self.review = self.dir / "check.html"
        self.decisions = self.dir / "choices.json"
        self.out = self.dir / "merged.pdf"

    def plan(self, images=False):
        run(self.old, self.new, self.review, images=images)
        html = self.review.read_text(encoding="utf8")
        return json.JSONDecoder().raw_decode(html.split("const model = ", 1)[1])[0]

    def apply(self, choices, plan):
        self.decisions.write_text(
            json.dumps({"plan": plan, "choices": choices}), encoding="utf8"
        )
        return run(self.old, self.new, self.out, apply=True, decisions=self.decisions)

    def test_default_review_and_explicit_change(self):
        ids = [file_key(p) for p in (self.old, self.new)]
        data = self.plan(images=True)
        items = data["items"]
        self.assertEqual(
            [r["status"] for r in items],
            ["ready", "review", "unresolved", "ready", "ready"],
        )
        self.assertTrue(items[0]["image"]["png"].startswith("iVBOR"))
        self.assertEqual(items[0]["options"][0]["page"], 3)
        self.assertEqual(items[1]["options"][0]["quote"][1], "12 minutes")
        result = self.apply({"1": 0, "2": 0, "4": 0, "5": 0}, data["plan"])
        self.assertEqual(result["written"], 4)
        self.assertEqual([file_key(p) for p in (self.old, self.new)], ids)
        with pdf.open(self.out) as doc:
            loc = TextMap(doc)
            notes = {}
            for pg in doc:
                for mark in pg.annots():
                    a, b = loc.locate(pg.number, mark.vertices)
                    notes[mark.info["content"]] = (
                        mark.type[1],
                        pg.number + 1,
                        loc.read(a, b),
                    )
                    self.assertEqual(mark.info["title"], "Field team")
            self.assertEqual(len(notes), 4)
            self.assertIn(("Underline", 3, "12 minutes"), notes.values())
            self.assertIn(("Squiggly", 2, "amber signal key"), notes.values())
            self.assertEqual(
                notes["Pack a dry case for this unit."],
                ("Highlight", 3, "spare sensor"),
            )

    def test_ready_only_and_second_pass(self):
        r = run(self.old, self.new, self.out, apply=True)
        self.assertEqual(r["written"], 3)
        result = run(self.old, self.out, self.review, images=False)
        self.assertEqual(result["existing"], 3)
        with self.assertRaisesRegex(ValueError, "No approved"):
            run(self.old, self.out, self.dir / "again.pdf", apply=True)

    def test_reject_outdated_input(self):
        key = self.plan()["plan"]
        with self.new.open("ab") as f:
            f.write(b"\n")
        with self.assertRaisesRegex(ValueError, "different inputs"):
            self.apply({"1": 0}, key)
        self.assertFalse(self.out.exists())

    def test_decision_validation(self):
        key = self.plan()["plan"]
        for obj in [{"1": -1}, {"1": True}, {"3": 0}, {"17": 0}, {"1": 10}, {}]:
            with self.subTest(choices=obj), self.assertRaises(ValueError):
                self.apply(obj, key)
        self.assertFalse(self.out.exists())

    def test_never_overwrite(self):
        with self.assertRaises(FileExistsError):
            run(self.old, self.new, self.old, apply=True)
        self.plan()
        with self.assertRaises(FileExistsError):
            run(self.old, self.new, self.review)

    def test_no_script_interpolation(self):
        unsafe = "</script><img src=x onerror=alert(1)>"
        output = report(unsafe, "test", "abc", [{"comment": unsafe}]).decode()
        self.assertNotIn(unsafe, output)
        self.assertIn("\\u003c/script\\u003e", output)

    def test_line_end_hyphen_has_ink_but_no_matching_offset(self):
        with pdf.open() as doc:
            page = doc.new_page()
            page.insert_text((70, 70), "Ask the reader to re-\nsign the form today.")
            mapping = TextMap(doc)
            a = mapping.text.index("resign")
            b = a + len("resign")
            self.assertEqual(mapping.read(a, b), "re-sign")
            self.assertEqual(mapping.read(a, a + 2), "re")
            self.assertEqual(mapping.read(a + 2, b), "sign")
            dash = page.search_for("-", flags=0)[0]
            _, both = mapping.geometry(a, b)
            _, first = mapping.geometry(a, a + 2)
            self.assertEqual(len(both), 2)
            self.assertTrue(both[0].contains(dash))
            self.assertLessEqual(first[0].x1, dash.x0 + 0.01)
            self.assertEqual(mapping.coverage(0, both), (a, b))
            self.assertNotEqual(
                wording_check(mapping.snippet(a, b), ["", "resign", ""]), AUTO
            )

    def test_chinese_and_multiline(self):
        rows = [
            "这是记录水质变化的样例需要保护不同站点的原有文字信息",
            "雨后的河流需要复测水温并且记录最新的环境数据",
            "当天的观测数据必须送回营地并在回访时再次核实全部记录",
        ]
        with pdf.open() as a, pdf.open() as b:
            for doc in (a, b):
                if doc is b:
                    doc.new_page()
                page = doc.new_page()
                for i, s in enumerate(rows):
                    page.insert_text(
                        (40, 100 + 25 * i), s, fontname="china-s", fontsize=12
                    )
            old = a[0]
            quads = old.search_for("环境数据", quads=True) + old.search_for(
                "当天的观测", quads=True
            )
            self.assertEqual(len(quads), 2)
            ann = old.add_strikeout_annot(quads)
            ann.set_info(content="请核对中文批注")
            ann.update()
            marks, _ = analyze(a, b, images=False)
            self.assertEqual(marks[0]["status"], "ready")
            self.assertEqual(marks[0]["options"][0]["page"], 2)
            self.assertEqual(marks[0]["comment"], "请核对中文批注")
            self.assertEqual(marks[0]["quote"][1], "环境数据当天的观测")

    def test_chinese_notes_follow_reordered_pages(self):
        south = "南岸观测组每天出发前会检查记录本、电池和工具箱。备用传感器需要先擦干外壳再放回有编号的防潮袋中，最后记录本次维护时间。"
        north = "北岸的现场观测员准备检查所有测量设备。备用传感器和标定液分开放置，以防海水污染端口。每周三例行检查盐度。"
        with pdf.open() as a, pdf.open() as b:
            for doc, rows in [(a, [south, north]), (b, [north, south])]:
                for text in rows:
                    page = doc.new_page(width=580, height=350)
                    page.insert_textbox(
                        pdf.Rect(40, 90, 525, 310),
                        text,
                        fontsize=13,
                        fontname="china-s",
                    )
                    if doc is a:
                        ann = page.add_highlight_annot(page.search_for("备用传感器"))
                        ann.set_info(content="复查" + text[:2])
                        ann.update()
            marks, _ = analyze(a, b, images=False)
            self.assertEqual([row["status"] for row in marks], ["ready", "ready"])
            self.assertEqual([row["options"][0]["page"] for row in marks], [2, 1])
            self.assertEqual(["".join(row["quote"]) for row in marks], [south, north])
            self.assertEqual(
                ["".join(row["options"][0]["quote"]) for row in marks], [south, north]
            )

    def test_sticky_note_and_empty_scan(self):
        with pdf.open() as a, pdf.open() as b:
            p = a.new_page()
            p.add_text_annot((72, 72), "Keep this note")
            blank = b.new_page()
            with self.assertRaisesRegex(ValueError, "OCR"):
                analyze(a, b)
            blank.insert_text((80, 80), "Text")
            items, _ = analyze(a, b)
            self.assertEqual(items[0]["status"], "unresolved")

    def test_reject_detached_markups(self):
        with pdf.open() as d:
            page = d.new_page()
            page.insert_text((72, 72), "Thin red line")
            m = TextMap(d)
            mark = page.add_highlight_annot(
                page.search_for("Thin") + page.search_for("line")
            )
            with self.assertRaisesRegex(ValueError, "Discontinuous"):
                m.locate(0, mark.vertices)

    def test_one_surviving_copy_cannot_identify_the_source(self):
        line = (
            "Trace the path from the intake toward the second station and confirm "
            "the spare sensor has been inspected for damage before leaving the "
            "field office with the rest of the equipment."
        )
        with pdf.open() as original, pdf.open() as revision:
            for doc in (original, original, revision):
                page = doc.new_page()
                page.insert_textbox(pdf.Rect(40, 40, 450, 300), line)
            page = original[0]
            page.add_highlight_annot(page.search_for("sensor"))
            marks, _ = analyze(original, revision, images=False)
            item = marks[0]
            self.assertEqual(item["status"], "review")
            self.assertIn("Reverse match", item["reason"])
            self.assertEqual(item["options"][0]["page"], 1)

    def test_single_quad_crossing_two_lines_is_not_a_safe_selection(self):
        with pdf.open() as doc:
            page = doc.new_page()
            page.insert_text((60, 70), "upper")
            page.insert_text((60, 88), "lower")
            one, two = page.search_for("upper")[0], page.search_for("lower")[0]
            merged = page.add_highlight_annot(one | two)
            separate = page.add_highlight_annot([one, two])
            mapping = TextMap(doc)
            with self.assertRaisesRegex(ValueError, "overlaps multiple"):
                mapping.locate(0, merged.vertices)
            self.assertEqual(mapping.locate(0, separate.vertices), (0, 10))

    def test_center_index_matches_rectangle_membership(self):
        with pdf.open() as doc:
            page = doc.new_page()
            page.insert_text((30, 40), "slim wide glyphs and spaces")
            mapping = TextMap(doc)
            for x0 in range(25, 155, 7):
                box = pdf.Rect(x0, 24, x0 + 17, 48)
                expected = []
                for k, glyph in enumerate(mapping.glyphs):
                    x, y, right, bottom = glyph.box
                    if pdf.Point((x + right) / 2, (y + bottom) / 2) in box:
                        expected.append(k)
                if expected:
                    self.assertEqual(
                        mapping.coverage(0, [box]), (expected[0], expected[-1] + 1)
                    )
                else:
                    with self.assertRaises(ValueError):
                        mapping.coverage(0, [box])

    def test_search_quad_with_slight_slant_survives_pdf_round_trip(self):
        with pdf.open() as doc:
            page = doc.new_page()
            page.insert_text((72, 72), "left green sensor right")
            box = page.search_for("green sensor")[0]
            quad = pdf.Quad(box.tl, box.tr + (0, 1), box.bl, box.br + (0, 1))
            page.add_highlight_annot([quad])
            with pdf.open(stream=doc.tobytes(), filetype="pdf") as reopened:
                pg = reopened[0]
                mark = next(pg.annots())
                mapping = TextMap(reopened)
                a, b = mapping.locate(0, mark.vertices)
                self.assertEqual(mapping.read(a, b), "green sensor")

    def test_closed_gap_shows_evidence_and_excludes_an_unrelated_match(self):
        left = "Record the temperature and identify the station before handling"
        right = "in the lab and sign the sample form before leaving the room."
        with pdf.open() as old, pdf.open() as new:
            src = old.new_page()
            src.insert_text((24, 60), left + " the samples " + right, fontsize=8)
            src.add_highlight_annot(src.search_for("the samples"))
            dst = new.new_page()
            dst.insert_text((24, 60), left + " " + right, fontsize=8)
            dst.insert_text(
                (24, 100), "Elsewhere the samples might still be mentioned."
            )
            items, _ = analyze(old, new, True)
            self.assertEqual(items[0]["status"], "unresolved")
            self.assertEqual(items[0]["options"], [])
            gap = items[0]["gap"]
            self.assertEqual(gap["page"], 1)
            self.assertEqual(gap["quote"][1], "")
            self.assertTrue(gap["quote"][0].endswith("handling"))
            self.assertTrue(gap["quote"][2].startswith("in the lab"))
            self.assertEqual(gap["image"]["boxes"], [])

    def test_major_rewrite_has_a_candidate_but_is_never_preselected(self):
        left = "After checking the room temperature and humidity, place"
        right = "on the table before the inspector arrives and record the time."
        with pdf.open() as old, pdf.open() as new:
            src = old.new_page()
            src.insert_text(
                (24, 60), left + " three long copper rods " + right, fontsize=8
            )
            src.add_underline_annot(src.search_for("three long copper rods"))
            dst = new.new_page()
            dst.insert_text((24, 60), left + " ice " + right, fontsize=8)
            items, _ = analyze(old, new, False)
            self.assertEqual(items[0]["status"], "review")
            self.assertEqual(items[0]["options"][0]["quote"][1], "ice")

    def test_inserted_neighbour_is_not_part_of_the_exact_words(self):
        left = "The collection team in the field should examine the"
        right = "before returning to the office for the evening briefing."
        for source, target, expected in [
            ("sample bottle", "sample bottle and cap", "sample bottle"),
            ("sample bottle", "new sample bottle", "sample bottle"),
            ("8 minutes", "18 minutes", "18 minutes"),
            ("12", "120", "120"),
        ]:
            with self.subTest(target=target), pdf.open() as old, pdf.open() as new:
                p = old.new_page()
                p.insert_text((24, 60), f"{left} {source} {right}", fontsize=8)
                p.add_highlight_annot(p.search_for(source))
                new.new_page().insert_text(
                    (24, 60), f"{left} {target} {right}", fontsize=8
                )
                rows, _ = analyze(old, new, False)
                self.assertEqual(rows[0]["status"], "review")
                self.assertEqual(rows[0]["options"][0]["quote"][1], expected)

    def test_slanted_quad_ignores_empty_corner_and_refuses_extreme_skew(self):
        with pdf.open() as doc:
            page = doc.new_page()
            page.insert_text((72, 72), "ABCDEFGHIJ", fontname="cour")
            mapping = TextMap(doc)
            a, b, _, d = mapping.glyphs[0].box
            y = (b + d) / 2
            end = mapping.glyphs[-1].box[2]
            # Top edge crosses the center line after the fifth character.
            vertices = [(a, y - 1), (end, y + 1), (a, y + 8), (end, y + 10)]
            self.assertEqual(mapping.locate(0, vertices), (0, 5))
            with self.assertRaisesRegex(ValueError, "Skewed"):
                mapping.locate(
                    0, [(a, y - 1), (end, y + 17), (a, y + 8), (end, y + 26)]
                )


if __name__ == "__main__":
    unittest.main()
