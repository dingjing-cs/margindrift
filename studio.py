"""Review two local PDFs in a browser and download a separate annotated copy."""

import argparse
import hmac
import json
import secrets
import struct
import subprocess
import sys
import threading
import time
import webbrowser
from contextlib import ExitStack
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent
FILE_LIMIT = 32 * 1024 * 1024
CHOICE_LIMIT = 2 * 1024 * 1024  # Same as the reviewer's saved decisions limit.
MAX_BODY = 8 + 2 * FILE_LIMIT + CHOICE_LIMIT
SAMPLES = {"/notes.pdf", "/revision.pdf", "/notes-zh.pdf", "/revision-zh.pdf"}
ACTIONS = ("/plan", "/text", "/apply", "/find", "/restore", "/preview")
EAGER_LIMIT = 60


def unpack(body, apply):
    """Two big-endian lengths, two PDFs and optionally a UTF-8 request."""
    if len(body) < 8:
        raise ValueError("Missing files.")
    a, b = struct.unpack_from(">II", body)
    if not (0 < a <= FILE_LIMIT and 0 < b <= FILE_LIMIT):
        raise ValueError("Select two PDFs, up to 32 MiB each.")
    rest = len(body) - 8 - a - b
    if rest < 0 or rest > CHOICE_LIMIT or apply != bool(rest):
        raise ValueError("Incomplete input or decisions.")
    old, new = body[8 : 8 + a], body[8 + a : 8 + a + b]
    if any(b"%PDF-" not in buf[:1024] for buf in (old, new)):
        raise ValueError("Both files must be PDFs.")
    return old, new, json.loads(body[-rest:].decode("utf-8")) if apply else None


def excerpts(docs, hashes, request):
    """Rebuild only the requested pages. This path cannot make an export."""
    import pymupdf as pdf

    from margindrift import pdfmarks, preview

    if not isinstance(request, dict) or request.get("previewFor") != hashes:
        raise ValueError("Select the same PDFs to preview.")
    clips = request.get("clips")
    error = "Invalid page excerpt."
    if not isinstance(clips, list) or not 1 <= len(clips) <= 3:
        raise ValueError(error)
    result = []
    for clip in clips:
        if (
            not isinstance(clip, list)
            or len(clip) != 4
            or not all(type(i) is int for i in clip)
        ):
            raise ValueError(error)
        side, number, start, end = clip
        if side not in (0, 1) or not 1 <= number <= len(docs[side]):
            raise ValueError(error)
        page = docs[side][number - 1]
        mapping = pdfmarks.TextMap([page])
        if start == end:
            if not 0 < start < len(mapping.text):
                raise ValueError(error)
            boxes = [pdf.Rect(g.box) for g in mapping.glyphs[start - 1 : start + 1]]
        else:
            _, boxes = mapping.geometry(start, end)
        crop = preview(page, boxes)
        if crop and start == end:
            crop["boxes"] = []
        result.append(crop)
    return json.dumps(result).encode()


def lookup_key(hashes, key, identity):
    """Catch stale read-only requests. Exports always reconstruct the full plan."""
    import hashlib

    return hashlib.sha256(json.dumps([hashes, key, identity]).encode()).hexdigest()


def process(body, action):
    # Run in a short-lived process. No PDF handles or session state cross requests.
    from margindrift import (
        analyze,
        deferred_clips,
        digest,
        find_rewrites,
        find_targets,
        open_pdf,
        pdfmarks,
        plan_key,
        render_pdf,
        rewrites,
        validate_choices,
    )

    needs_data = action in ("/apply", "/find", "/restore", "/preview")
    old, new, decisions = unpack(body, needs_data)
    with ExitStack() as stack:
        src, dst = open_pdf(old, stack), open_pdf(new, stack)
        if max(len(src), len(dst)) > 200:
            raise ValueError("Use the command line for documents over 200 pages.")
        hashes = [digest(old), digest(new)]
        if action == "/preview":
            return excerpts((src, dst), hashes, decisions)
        count = sum(1 for p in range(len(src)) for _ in pdfmarks.mark_refs(src, p))
        if not count:
            raise ValueError(
                "No embedded annotations in the first PDF. Export it with annotations first."
            )
        if count > 500:
            raise ValueError("Use the command line for more than 500 annotations.")
        lazy = count > EAGER_LIMIT
        # A search needs only the source mark and its eligibility. Recheck
        # both documents, but skip scoring the other notes in a long queue.
        focus = None
        if (
            action == "/find"
            and lazy
            and isinstance(decisions, dict)
            and "lookup" in decisions
        ):
            focus = decisions.get("id")
            key = decisions.get("plan")
            if (
                not isinstance(focus, str)
                or not isinstance(key, str)
                or decisions["lookup"] != lookup_key(hashes, key, focus)
            ):
                raise ValueError(
                    "These decisions belong to different inputs or a different plan."
                )
        rewrite = (
            action == "/find"
            and isinstance(decisions, dict)
            and decisions.get("rewrite") is True
        )
        source_map = pdfmarks.TextMap(src) if rewrite else None
        items, mapping = analyze(
            src,
            dst,
            images=action == "/plan" and not lazy,
            deferred=action == "/plan" and lazy,
            focus=focus,
            zotero=action in ("/plan", "/text"),
            source_map=source_map,
        )
        if focus is None:
            key = plan_key(*hashes, items)
        if needs_data:
            if not isinstance(decisions, dict) or decisions.get("plan") != key:
                raise ValueError(
                    "These decisions belong to different inputs or a different plan."
                )
            show = decisions.get("images") is True and action != "/apply"
            images = show and not lazy
            if action == "/find":
                row = next((r for r in items if r["id"] == decisions.get("id")), None)
                if row is None:
                    raise ValueError("Unsupported manual location.")
                if rewrite:
                    if "query" in decisions or "page" in decisions:
                        raise ValueError("Choose one search mode.")
                    result = find_rewrites(
                        row,
                        key,
                        rewrites.SentenceSearch(source_map, mapping),
                        dst,
                        images,
                    )
                else:
                    result = find_targets(
                        row,
                        key,
                        mapping,
                        dst,
                        decisions.get("query"),
                        decisions.get("page"),
                        images,
                    )
                if show and lazy:
                    for hit in result["hits"]:
                        deferred_clips(mapping, hit)
                return json.dumps(result).encode()
            choices, notes = validate_choices(
                decisions, key, items, mapping, dst, images
            )
            if action == "/restore":
                manual = {k: v for k, v in choices.items() if isinstance(v, dict)}
                if show and lazy:
                    for option in manual.values():
                        deferred_clips(mapping, option)
                return json.dumps(manual).encode()
            keep = decisions.get("zotero", False)
            if type(keep) is not bool:
                raise ValueError("Invalid Zotero export preference.")
            return render_pdf(src, dst, items, mapping, choices, notes, zotero=keep)
        model = {"items": items, "plan": key}
        if lazy and action == "/plan":
            model["previewFor"] = hashes
            for r in items:
                if "span" in r and r["status"] != "existing":
                    r["lookup"] = lookup_key(hashes, key, r["id"])
        return json.dumps(model).encode()


def worker(action):
    try:
        result = process(sys.stdin.buffer.read(MAX_BODY + 1), action)
    except (UnicodeError, json.JSONDecodeError, RecursionError):
        sys.stdout.buffer.write(b"Invalid decision data.")
        return 2
    except ValueError as exc:
        sys.stdout.buffer.write(str(exc).encode("utf-8")[:512])
        return 2
    sys.stdout.buffer.write(result)
    return 0


def home():
    review = (ROOT / "review.html").read_text(encoding="utf-8")
    panel = (ROOT / "studio.html").read_text(encoding="utf-8")
    return (
        review.replace("<!--STUDIO-->", panel, 1)
        .replace("default-src 'none';", "default-src 'none'; connect-src 'self';", 1)
        .replace("MarginDrift · Review", "MarginDrift · Local studio", 1)
        .encode("utf-8")
    )


class Handler(BaseHTTPRequestHandler):
    server_version = "MarginDrift"
    sys_version = ""

    def setup(self):
        super().setup()
        self.connection.settimeout(20)

    def log_message(self, *args):
        pass

    def send(self, code, content, mime="text/plain; charset=utf-8"):
        if isinstance(content, str):
            content = content.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "frame-ancestors 'none'")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        if mime == "application/pdf":
            self.send_header("Content-Disposition", "attachment")
        self.end_headers()
        self.wfile.write(content)

    def allowed(self):
        host = f"127.0.0.1:{self.server.server_port}"
        return (
            self.headers.get("Host") == host
            and self.headers.get("Origin", "http://" + host) == "http://" + host
        )

    def do_GET(self):
        if not self.allowed():
            return self.send(403, "Invalid host or origin.")
        if self.path == "/":
            return self.send(200, home(), "text/html; charset=utf-8")
        if self.path in self.server.ferry:
            return self.send(200, self.server.ferry[self.path], "application/pdf")
        if self.path in SAMPLES:
            return self.send(
                200, (ROOT / self.path[1:]).read_bytes(), "application/pdf"
            )
        self.send(404, "Not found.")

    def reject(self, code, message):
        # Reply immediately. Closing over unread data can reset the connection
        # on Windows and hide the status. Discard in-flight bytes in small chunks.
        self.send(code, message)
        try:
            remaining = min(int(self.headers.get("Content-Length", "0")), MAX_BODY)
            deadline = time.monotonic() + 0.25
            self.connection.settimeout(0.1)
            while remaining > 0 and time.monotonic() < deadline:
                chunk = self.rfile.read1(min(remaining, 65536))
                if not chunk:
                    break
                remaining -= len(chunk)
        except (OSError, ValueError):
            pass

    def do_POST(self):
        if not self.allowed():
            return self.reject(403, "Invalid host or origin.")
        if self.path not in ACTIONS:
            return self.reject(404, "Not found.")
        auth = self.headers.get("Authorization", "")
        if not auth.isascii() or not hmac.compare_digest(
            auth, "Bearer " + self.server.key
        ):
            return self.reject(401, "Reopen the private link printed by the studio.")
        if self.headers.get_content_type() != "application/octet-stream":
            return self.reject(415, "Expected a binary PDF pair.")
        try:
            size = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            size = 0
        if not 8 <= size <= MAX_BODY:
            return self.reject(413, "Invalid size. Each PDF must be 32 MiB or smaller.")
        if not self.server.busy.acquire(blocking=False):
            return self.reject(409, "Another comparison is running. Try again shortly.")
        try:
            body = self.rfile.read(size)
            if len(body) != size:
                return self.send(400, "Incomplete PDF pair.")
            result = subprocess.run(
                [sys.executable, "-B", str(ROOT / "studio.py"), "--worker", self.path],
                input=body,
                capture_output=True,
                timeout=120,
                check=False,
            )
        except subprocess.TimeoutExpired:
            return self.send(408, "Comparison timed out. Try text only or use the CLI.")
        finally:
            self.server.busy.release()
        if result.returncode == 2 and result.stdout:
            return self.send(400, result.stdout)
        if result.returncode or not result.stdout:
            return self.send(
                422, "Could not process this pair. Check the PDFs or try the CLI."
            )
        mime = "application/pdf" if self.path == "/apply" else "application/json"
        self.send(200, result.stdout, mime)


def serve():
    if __package__:
        from .demo import ferry_sheet
    else:
        from demo import ferry_sheet

    # Generate the four fictional sheets once, before serving concurrent requests.
    samples = {
        f"/ferry-{kind}{suffix}.pdf": ferry_sheet(kind == "revision", bool(suffix))
        for kind in ("notes", "revision")
        for suffix in ("", "-zh")
    }
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    server.ferry = samples
    server.key = secrets.token_urlsafe(24)
    server.busy = threading.Lock()
    return server


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--no-browser",
        action="store_true",
        help="Print the private link without opening a tab",
    )
    parser.add_argument("--worker", choices=ACTIONS, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.worker:
        return worker(args.worker)
    return launch(args.no_browser)


def launch(no_browser=False):
    with serve() as server:
        link = f"http://127.0.0.1:{server.server_port}/#{server.key}"
        print(
            "MarginDrift | Keep this link private | Ctrl+C stops the studio", flush=True
        )
        print(link, flush=True)
        if not no_browser:
            webbrowser.open(link)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            print("Studio closed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
