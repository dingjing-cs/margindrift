"""Loopback integration checks. Only the bundled example is used."""

import json
import struct
import tempfile
import threading
import unittest
from http.client import HTTPConnection
from pathlib import Path
from unittest.mock import patch

import pymupdf as pdf

from demo import create_demo
from margindrift import run
from pdfmarks import TextMap
from studio import FILE_LIMIT, ROOT, process, serve, unpack


def pair(a, b):
    return struct.pack(">II", len(a), len(b)) + a + b


class LocalStudio(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = serve()
        cls.addClassCleanup(cls.server.server_close)
        cls.addClassCleanup(cls.server.shutdown)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.old = (ROOT / "notes.pdf").read_bytes()
        cls.new = (ROOT / "revision.pdf").read_bytes()
        cls.files = pair(cls.old, cls.new)

    def request(self, path, body=None, **headers):
        connection = HTTPConnection("127.0.0.1", self.server.server_port, timeout=30)
        self.addCleanup(connection.close)
        options = {
            "Authorization": "Bearer " + self.server.key,
            "Content-Type": "application/octet-stream",
            "Origin": f"http://127.0.0.1:{self.server.server_port}",
        }
        connection.request(
            "GET" if body is None else "POST", path, body, {**options, **headers}
        )
        response = connection.getresponse()
        self.assertEqual(response.getheader("Cache-Control"), "no-store")
        return response.status, response.read()

    def test_only_sample_files_and_page_are_public(self):
        status, home = self.request("/", Authorization="")
        self.assertEqual(status, 200)
        self.assertIn(b"Try the example", home)
        self.assertNotIn(self.server.key.encode(), home)
        self.assertEqual(self.request("/notes.pdf", Authorization=""), (200, self.old))
        self.assertEqual(self.request("/revision.pdf"), (200, self.new))
        self.assertEqual(self.request("/studio.py")[0], 404)

    def test_request_guards(self):
        for overrides, code in [
            ({"Host": "example.org"}, 403),
            ({"Origin": "https://example.org"}, 403),
            ({"Authorization": "Bearer expired"}, 401),
            ({"Content-Type": "text/plain"}, 415),
            ({"Content-Length": str(FILE_LIMIT * 3)}, 413),
        ]:
            self.assertEqual(self.request("/plan", b"12345678", **overrides)[0], code)
        with self.server.busy:
            self.assertEqual(self.request("/plan", b"12345678")[0], 409)

    def test_binary_framing(self):
        for body, apply in [
            (self.files[:-1], False),
            (self.files + b"{}", False),
            (self.files, True),
            (b"bad", False),
            (pair(b"not a PDF", self.new), False),
            (struct.pack(">II", FILE_LIMIT + 1, 2), False),
        ]:
            with self.assertRaises(ValueError):
                unpack(body, apply)

    def test_rejection_does_not_wait_for_pdf_bytes(self):
        connection = HTTPConnection("127.0.0.1", self.server.server_port, timeout=2)
        self.addCleanup(connection.close)
        connection.putrequest("POST", "/plan")
        connection.putheader("Content-Length", str(FILE_LIMIT))
        connection.endheaders()
        response = connection.getresponse()
        self.assertEqual(response.status, 401)
        self.assertIn(b"private link", response.read())

    def test_review_then_download(self):
        code, body = self.request("/plan", self.files)
        self.assertEqual(code, 200, body[:120])
        data = json.loads(body)
        self.assertIn("image", data["items"][0])
        code, lite = self.request("/text", self.files)
        self.assertEqual(code, 200)
        self.assertNotIn(b'"image"', lite)
        self.assertEqual(json.loads(lite)["plan"], data["plan"])
        picks = {
            r["id"]: 0 for r in data["items"] if r["status"] in ("review", "ready")
        }
        self.assertEqual(len(picks), 4)
        choices = json.dumps({"plan": data["plan"], "choices": picks}).encode()
        code, content = self.request("/apply", self.files + choices)
        self.assertEqual(code, 200, content[:120])
        self.assertTrue(content.startswith(b"%PDF-"))
        with pdf.open(stream=content, filetype="pdf") as doc:
            self.assertEqual([sum(1 for _ in page.annots()) for page in doc], [0, 2, 2])
        self.assertEqual(self.old, (ROOT / "notes.pdf").read_bytes())
        self.assertEqual(self.new, (ROOT / "revision.pdf").read_bytes())
        changed = pair(self.old, self.new + b"\n% new revision\n")
        self.assertEqual(self.request("/apply", changed + choices)[0], 400)

    def test_manual_destination_resumes_and_exports_in_both_interfaces(self):
        source, target = ROOT / "notes-zh.pdf", ROOT / "revision-zh.pdf"
        files = pair(source.read_bytes(), target.read_bytes())
        data = json.loads(process(files, "/text"))
        row = data["items"][5]
        query = "自助终端完成离馆登记"

        def request(**extra):
            return json.dumps(dict(plan=data["plan"], **extra)).encode()

        payload = files + request(id=row["id"], page=1, query=query, images=True)
        self.assertEqual(self.request("/find", payload, Authorization="")[0], 401)
        code, result = self.request("/find", payload)
        self.assertEqual(code, 200)
        (option,) = json.loads(result)["hits"]
        self.assertTrue(option["image"]["boxes"])
        self.assertEqual(option["quote"][1], query)
        self.assertNotEqual(option["span"], row["options"][0]["span"])
        saved = request(choices={"1": 0, row["id"]: option["manual"]})
        code, restored = self.request("/restore", files + saved)
        self.assertEqual(code, 200)
        self.assertEqual(
            json.loads(restored),
            {row["id"]: {k: v for k, v in option.items() if k != "image"}},
        )
        code, returned = self.request("/apply", files + saved)
        self.assertEqual(code, 200)
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "out.pdf"
            choices = Path(td) / "decisions.json"
            choices.write_bytes(saved)
            counts = run(source, target, out, apply=True, decisions=choices)
            self.assertEqual(counts["written"], 2)
            for raw in (returned, out.read_bytes()):
                with pdf.open(stream=raw, filetype="pdf") as doc:
                    mapping = TextMap(doc)
                    marks = [
                        (
                            p.number + 1,
                            a.info["content"],
                            mapping.read(*mapping.locate(p.number, a.vertices)),
                        )
                        for p in doc
                        for a in p.annots()
                    ]
                    self.assertEqual(
                        marks,
                        [
                            (1, row["comment"], query),
                            (2, data["items"][0]["comment"], "预约凭证"),
                        ],
                    )

    def test_revision_note_with_a_manual_location_roundtrips_in_the_studio(self):
        data = json.loads(process(self.files, "/text"))
        row = data["items"][1]

        def request(**params):
            return self.files + json.dumps(dict(plan=data["plan"], **params)).encode()

        found = process(
            request(id=row["id"], query="12 minutes before taking a reading"), "/find"
        )
        (target,) = json.loads(found)["hits"]
        text = "Please allow the full 12 minutes.\n新版本有改动。"
        req = request(choices={row["id"]: {"location": target["manual"], "note": text}})
        self.assertEqual(json.loads(process(req, "/restore")), {row["id"]: target})
        code, returned = self.request("/apply", req)
        self.assertEqual(code, 200)
        with pdf.open(stream=returned, filetype="pdf") as doc:
            page = doc[target["page"] - 1]
            mark, reply = list(page.annots())
            self.assertEqual(reply.info["content"], text)
            self.assertEqual(reply.irt_xref, mark.xref)
            self.assertEqual(mark.info["content"], row["comment"])
        bad = request(
            choices={row["id"]: {"location": target["manual"], "note": "x" * 281}}
        )
        for route in ("/restore", "/apply"):
            self.assertEqual(self.request(route, bad)[0], 400)

    def test_manual_search_handles_spaces_multiple_hits_and_invalid_requests(self):
        data = json.loads(process(self.files, "/text"))
        row = next(r for r in data["items"] if r["status"] == "unresolved")

        def find(**change):
            request = {
                "plan": data["plan"],
                "id": row["id"],
                "query": "spare  sen\nsor",
            }
            return json.loads(
                process(
                    self.files + json.dumps({**request, **change}).encode(), "/find"
                )
            )

        result = find()
        self.assertEqual([hit["page"] for hit in result["hits"]], [2, 3])
        self.assertEqual(find(page=3)["hits"], result["hits"][1:])
        self.assertEqual(find(page=1)["hits"], [])
        self.assertTrue(find(query="e")["more"])
        self.assertEqual(len(find(query="e")["hits"]), 8)
        self.assertEqual(find(query="spare sensor Z")["hits"], [])
        for args in (
            {"id": "missing"},
            {"plan": "stale"},
            {"page": False},
            {"page": 4},
            {"query": "  "},
            {"query": 5},
            {"query": "x" * 301},
        ):
            with self.subTest(args=args), self.assertRaises(ValueError):
                find(**args)

    def test_manual_choice_does_not_cross_annotations_or_accept_edited_ranges(self):
        data = json.loads(process(self.files, "/text"))
        row = next(r for r in data["items"] if r["status"] == "unresolved")

        def body(**extra):
            return self.files + json.dumps({"plan": data["plan"], **extra}).encode()

        result = json.loads(process(body(id=row["id"], query="spare sensor"), "/find"))
        token = result["hits"][0]["manual"]
        wrong = next(r["id"] for r in data["items"] if r["id"] != row["id"])
        for picks in (
            {wrong: token},
            {row["id"]: "1.3." + "0" * 24},
            {row["id"]: "1" + token},
            {row["id"]: {"manual": token}},
            {row["id"]: False},
        ):
            for action in ("/restore", "/apply"):
                with self.subTest(action=action), self.assertRaises(ValueError):
                    process(body(choices=picks), action)

    def test_deferred_crops_match_eager_previews_including_gaps_and_page_breaks(self):
        with tempfile.TemporaryDirectory() as folder:
            split = create_demo(Path(folder), chinese=True, page_break=True)
            pairs = [self.files, pair(*(p.read_bytes() for p in split))]
        for files in pairs:
            eager = json.loads(process(files, "/plan"))
            with patch("studio.EAGER_LIMIT", 0):
                lazy = json.loads(process(files, "/plan"))
                text = json.loads(process(files, "/text"))
            self.assertNotIn("previewFor", text)
            self.assertNotIn("previewFor", eager)
            self.assertNotIn('"image"', json.dumps(lazy))
            self.assertEqual(lazy["plan"], eager["plan"])
            self.assertEqual(lazy["plan"], text["plan"])
            for row, ref in zip(lazy["items"], eager["items"], strict=True):

                def pieces(r):
                    target = r["options"][0] if r["options"] else r.get("gap", {})
                    return [r, *target.get("parts", [target])]

                clips = [
                    [int(i > 0), *p["clip"]] for i, p in enumerate(pieces(row)) if p
                ]
                expected = [p["image"] for p in pieces(ref) if p]
                body = (
                    files
                    + json.dumps(
                        {"previewFor": lazy["previewFor"], "clips": clips}
                    ).encode()
                )
                self.assertEqual(json.loads(process(body, "/preview")), expected)

    @patch("studio.EAGER_LIMIT", 0)
    def test_lazy_manual_location_restores_and_only_loads_matching_pages(self):
        data = json.loads(process(self.files, "/plan"))
        row = next(r for r in data["items"] if r["status"] == "unresolved")

        def request(**kwargs):
            return (
                self.files
                + json.dumps(dict(plan=data["plan"], images=True, **kwargs)).encode()
            )

        result = json.loads(
            process(request(id=row["id"], query="spare sensor"), "/find")
        )
        args = {"id": row["id"], "query": "spare sensor", "lookup": row["lookup"]}
        self.assertEqual(json.loads(process(request(**args), "/find")), result)
        for change in ({"id": "different"}, {"lookup": None}, {"lookup": "old search"}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                process(request(**(args | change)), "/find")
        altered = pair(self.old, self.new + b"\n% modified\n")
        with self.assertRaisesRegex(ValueError, "different inputs"):
            process(altered + request(**args)[len(self.files) :], "/find")
        hit = result["hits"][0]
        body = request(choices={row["id"]: hit["manual"]}, **args)
        self.assertEqual(json.loads(process(body, "/restore"))[row["id"]], hit)
        # Lookup hints must never limit which rows can be rechecked or exported.
        with pdf.open(
            stream=process(
                request(choices={"1": 0, row["id"]: hit["manual"]}, **args), "/apply"
            ),
            filetype="pdf",
        ) as doc:
            self.assertEqual(sum(1 for p in doc for a in p.annots()), 2)
        self.assertNotIn("image", hit)
        clips = [[1, *hit["clip"]]]
        payload = request(previewFor=data["previewFor"], clips=clips)
        self.assertEqual(self.request("/preview", payload, Authorization="")[0], 401)
        code, body = self.request("/preview", payload)
        self.assertEqual(code, 200)
        self.assertTrue(json.loads(body)[0]["boxes"])
        for invalid in (
            [],
            clips * 4,
            [[2, 1, 0, 1]],
            [[1, 0, 0, 1]],
            [[1, 1, 1, -1]],
            [[0, 1, 0, 0]],
            [[True, 1, 1, 2]],
            [[1, 1, 1, 10**8]],
            None,
        ):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                process(
                    request(previewFor=data["previewFor"], clips=invalid), "/preview"
                )
        with self.assertRaisesRegex(ValueError, "same PDFs"):
            process(
                request(previewFor=data["previewFor"][::-1], clips=clips), "/preview"
            )

    def test_swapped_pair_and_missing_decisions(self):
        code, message = self.request("/text", pair(self.new, self.old))
        self.assertEqual(code, 400)
        self.assertIn(b"No embedded annotations", message)
        self.assertEqual(self.request("/apply", self.files)[0], 400)

    def test_library_example_with_moved_pages_and_a_deleted_requirement(self):
        files = pair(
            self.request("/notes-zh.pdf")[1], self.request("/revision-zh.pdf")[1]
        )
        code, body = self.request("/plan", files)
        self.assertEqual(code, 200)
        data = json.loads(body)
        rows = data["items"]
        self.assertEqual(
            [r["status"] for r in rows],
            ["ready", "review", "unresolved", "ready", "review", "review"],
        )
        self.assertEqual([rows[i]["options"][0]["page"] for i in (0, 3)], [2, 1])
        self.assertEqual(rows[1]["options"][0]["quote"][1], "14天")
        self.assertTrue(rows[2]["gap"]["gap"])
        self.assertEqual(rows[2]["options"], [])
        self.assertIn(["negation-before", "", "不"], rows[4]["options"][0]["changes"])
        self.assertEqual(rows[5]["options"][0]["quote"][1], "自助终端")
        # Keep both credentials and the amended time limit, no other comments.
        choices = {rows[i]["id"]: 0 for i in (0, 1, 3)}
        request = json.dumps({"plan": data["plan"], "choices": choices}).encode()
        code, answer = self.request("/apply", files + request)
        self.assertEqual(code, 200)
        with pdf.open(stream=answer, filetype="pdf") as pdf_out:
            found = [
                (p.number + 1, a.info["content"]) for p in pdf_out for a in p.annots()
            ]
        self.assertCountEqual(
            found,
            [(2, rows[0]["comment"]), (2, rows[1]["comment"]), (1, rows[3]["comment"])],
        )


if __name__ == "__main__":
    unittest.main()
