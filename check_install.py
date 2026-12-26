"""Exercise MarginDrift from a freshly installed environment, outside its source tree."""

import importlib.metadata
import json
import os
import struct
import subprocess
import sys
import tempfile
import threading
from http.client import HTTPConnection
from pathlib import Path

import pymupdf as pdf

import margindrift
from margindrift import studio


def check():
    if not __debug__ or not sys.flags.isolated:
        raise SystemExit(
            "Use python -I check_install.py in the installation environment, without -O."
        )
    version = importlib.metadata.version("margindrift")
    assert margindrift.VERSION == version
    exe = Path(sys.executable).with_name(
        "margindrift.exe" if os.name == "nt" else "margindrift"
    )
    assert exe.is_file()
    print(
        "Test", sys.version.split()[0], "PyMuPDF", pdf.VersionBind, version, flush=True
    )
    with tempfile.TemporaryDirectory(prefix="批注 空间 ") as work:
        root = Path(work)
        for name in ("anchors", "pdfmarks", "studio", "replies", "demo", "rewrites"):
            (root / (name + ".py")).write_text(
                "raise RuntimeError('should not import from cwd')", encoding="utf8"
            )

        def run(*args):
            return subprocess.check_output(
                [exe, *args],
                cwd=work,
                timeout=35,
                encoding="utf8",
                env={**os.environ, "PYTHONUTF8": "1"},
            )

        assert run("--version").strip() == version
        assert (
            subprocess.check_output(
                [sys.executable, "-I", "-m", "margindrift", "--version"],
                cwd=work,
                timeout=35,
                encoding="utf8",
            ).strip()
            == version
        )
        assert "--no-browser" in run("studio", "--help")
        assert "--zotero" in run("plan", "--help")
        assert "--zotero" in run("apply", "--help")
        run("demo", "--zh", "--page-break", "读者 示例")
        sample = root / "读者 示例"
        items = [sample / (s + "-zh.pdf") for s in ("notes", "revision")]
        run("plan", *items, "--text-only", "-o", "only-text.html")

        def review(path):
            return json.JSONDecoder().raw_decode(
                path.read_text("utf8").split("const model = ", 1)[1]
            )[0]

        run("demo", "--birdwalk", "birdwalk")
        run("demo", "--ferry", "ferry")
        assert (
            review(root / "ferry" / "review.html")["items"][0]["status"] == "unresolved"
        )
        run("demo", "--zh", "--exhibition", "exhibition")
        gallery = root / "exhibition"
        show = review(gallery / "review.html")
        assert [item["status"] for item in show["items"]] == ["review", "review"]
        note = "需提前登记。"
        picks = {"1": {"location": 0, "note": note}, "2": 1}
        (root / "show.json").write_text(
            json.dumps({"plan": show["plan"], "choices": picks}, ensure_ascii=False),
            "utf8",
        )
        run(
            "apply",
            gallery / "notes-zh.pdf",
            gallery / "revision-zh.pdf",
            "--decisions",
            "show.json",
            "-o",
            "show.pdf",
        )
        with pdf.open(root / "show.pdf") as doc:
            first = doc[0]
            parent, reply = first.annots()
            assert reply.irt_xref == parent.xref and reply.info["content"] == note
            assert len(list(doc[1].annots())) == 1
        walk = review(root / "birdwalk" / "review.html")
        assert [i["status"] for i in walk["items"]] == [
            "ready",
            "ready",
            "review",
            "ready",
        ]
        m = review(sample / "review.html")
        assert m["plan"] == review(root / "only-text.html")["plan"]
        picks = json.dumps({"plan": m["plan"], "choices": {"1": 0}})
        (root / "decisions.json").write_text(picks, "utf8")
        counts = json.loads(
            run(
                "apply", *items, "--decisions", "decisions.json", "-o", "复核后.pdf"
            ).splitlines()[0]
        )
        assert counts == {"review": 1, "written": 1, "replies": 1, "continuations": 1}
        with pdf.open(root / "复核后.pdf") as doc:
            assert [(p.number, a.type[1]) for p in doc for a in p.annots()] == [
                (0, "Highlight"),
                (0, "Text"),
                (1, "Highlight"),
            ]
        with pdf.open(items[0]) as src:
            first = src[0]
            mark = next(first.annots())
            src.xref_set_key(mark.xref, "Zotero:Tags", pdf.get_pdf_str('["Sample"]'))
            src.save(root / "tagged.pdf")
        tagged = ["tagged.pdf", items[1], "--zotero"]
        run("plan", *tagged, "-o", "tags.html")
        model = review(root / "tags.html")
        assert model["items"][0]["zotero"]["tags"] == ["Sample"]
        (root / "tags.json").write_text(
            json.dumps({"plan": model["plan"], "choices": {"1": 0}}), "utf8"
        )
        summary = run("apply", *tagged, "--decisions", "tags.json", "-o", "tags.pdf")
        assert json.loads(summary.splitlines()[0])["zotero_copied"] == 1
        with pdf.open(root / "tags.pdf") as doc:
            first = doc[0]
            key = next(first.annots()).xref
            assert doc.xref_get_key(key, "Zotero:Tags") == ("string", '["Sample"]')

    with studio.serve() as server:
        t = threading.Thread(target=server.serve_forever, daemon=True)
        t.start()
        try:
            check_studio(server)
        finally:
            server.shutdown()
            t.join()


def check_studio(server):
    def request(path, body=None):
        c = HTTPConnection("127.0.0.1", server.server_port, timeout=30)
        try:
            c.request(
                "GET" if body is None else "POST",
                path,
                body,
                {
                    "Authorization": "Bearer " + server.key,
                    "Content-Type": "application/octet-stream",
                },
            )
            res = c.getresponse()
            data = res.read()
            assert res.status == 200, (res.status, data[:150])
            return data
        finally:
            c.close()

    home = request("/")
    assert b"Try the example" in home
    assert b'id="zKeep"' in home and b'id="narrow"' in home
    for suffix, n in [("", 5), ("-zh", 6)]:
        a, b = [request("/" + name + suffix + ".pdf") for name in ("notes", "revision")]
        pair = struct.pack(">II", len(a), len(b)) + a + b
        r = json.loads(request("/plan", pair))
        assert len(r["items"]) == n
        choices = {i["id"]: 0 for i in r["items"] if i["status"] == "ready"}
        response = request(
            "/apply",
            pair + json.dumps({"plan": r["plan"], "choices": choices}).encode(),
        )
        with pdf.open(stream=response, filetype="pdf") as result:
            assert sum(1 for p in result for mark in p.annots()) == len(choices)
        print("Studio", n, len(choices), "OK", flush=True)
        x, y = [request(f"/ferry-{kind}{suffix}.pdf") for kind in ("notes", "revision")]
        ferry = struct.pack(">II", len(x), len(y)) + x + y
        plan = json.loads(request("/text", ferry))
        assert plan["items"][0]["status"] == "unresolved"
        payload = {"plan": plan["plan"], "id": "1", "rewrite": True}
        result = json.loads(request("/find", ferry + json.dumps(payload).encode()))
        assert len(result["hits"]) == 1 and "manual" in result["hits"][0]


if __name__ == "__main__":
    check()
