"""Loopback integration checks. Only the bundled example is used."""

import json
import struct
import threading
import unittest
from http.client import HTTPConnection

import pymupdf as pdf

from studio import FILE_LIMIT, ROOT, serve, unpack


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
