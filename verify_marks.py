"""Check a page shift with third-party marks and independent PDF readers."""

import argparse
import hashlib
import io
import logging
from collections import Counter, defaultdict
from pathlib import Path

import pymupdf
import pypdf
import pypdfium2 as engine

from margindrift import analyze, render_pdf

# The text markup fixtures in 0xabu/pdfannots at 0c555d8. See MARKUP.md.
FIXTURES = {
    "caret.pdf": "380b1e2c3655d6d48de7d91813d04901ea8d1aff6b5ff4c9476e3d4f2fc4ffe0",
    "hotos17.pdf": "7d11a4db4199f919544e21e7654ed9111be59d977c98d00d2fea1b9baddfcc5b",
    "issue13.pdf": "3fd4396daa88307850e964df9b144dcac8a7797e0ba74216b4174c7933c42a52",
    "issue132.pdf": "509943823c1e8806fe9ad1057ede9bf0c0062dcacbee6e8aa821ffe8ff103ffa",
    "issue46.pdf": "6c7031f7d1925756ab08c0c83d074cdc52753197196763261c3ad11ee88552eb",
    "issue9.pdf": "5d245f71d07defdaf703d5ba537dafcf1a382a95d6f89bdb5151afd712331f0b",
    "pr24.pdf": "d7b9515e69693c0eeb3699c194c8974d367e2f1afc2c4b0ce964d6385851061c",
    "word2column.pdf": "ceb6d3a12d2f56bf049b06fc25bc6eb4fbf7423fd175441ebee6c702e5756fc2",
}
TYPES = {"Highlight", "Underline", "StrikeOut", "Squiggly"}


def centers(page):
    text = page.get_textpage()
    try:
        for i in range(text.count_chars()):
            code = engine.raw.FPDFText_GetUnicode(text, i)
            if code and not chr(code).isspace():
                x0, y0, x1, y1 = text.get_charbox(i)
                yield (i, code), (x0 + x1) / 2, (y0 + y1) / 2
    finally:
        text.close()


def covered(glyphs, points):
    hits = set()
    if not points or len(points) % 8:
        raise ValueError("Expected complete quadrilaterals")
    for j in range(0, len(points), 8):
        xs, ys = points[j : j + 8 : 2], points[j + 1 : j + 8 : 2]
        left, bottom, right, top = min(xs), min(ys), max(xs), max(ys)
        hits.update(k for k, x, y in glyphs if left <= x < right and bottom <= y < top)
    return hits


def inspect_marks(data):
    reader = pypdf.PdfReader(io.BytesIO(data), strict=False)
    marks = defaultdict(list)
    with engine.PdfDocument(data) as doc:
        for n, pg in enumerate(reader.pages):
            glyphs = None
            if not pg.get("/Annots"):
                continue
            for ref in pg["/Annots"]:
                obj = ref.get_object()
                kind = str(obj.get("/Subtype", "")).removeprefix("/")
                if kind not in TYPES:
                    continue
                if glyphs is None:
                    page = doc[n]
                    glyphs = list(centers(page))
                    page.close()
                hits = covered(glyphs, list(map(float, obj["/QuadPoints"])))
                marks[n + 1].append(
                    (kind, hits, str(obj.get("/Contents", "")), str(obj.get("/T", "")))
                )
    return marks


def verify(blob):
    expected = inspect_marks(blob)
    # Control with a known edit: keep the marked original and prepend a page.
    # No anchor matching or reconstruction of annotations involved.
    with pymupdf.open(stream=blob, filetype="pdf") as control:
        control.new_page(pno=0)
        shifted = inspect_marks(control.tobytes())
        if shifted != {page + 1: marks for page, marks in expected.items()}:
            raise ValueError("The simple page insertion control changed a mark")
    with pymupdf.open(stream=blob, filetype="pdf") as src, pymupdf.open() as dst:
        dst.new_page()
        dst.insert_pdf(src, annots=False, links=False)
        rows, mapping = analyze(src, dst, images=False)
        source = [r for r in rows if r["kind"] in TYPES]
        choices = {r["id"]: 0 for r in source if r["options"]}
        result = render_pdf(src, dst, rows, mapping, choices) if choices else None
    produced = inspect_marks(result) if result else {}
    if sum(map(len, expected.values())) != len(source) or sum(
        map(len, produced.values())
    ) != len(choices):
        raise ValueError("Markup count changed")
    counts = Counter(control=len(source))
    for row in source:
        n = row["page"]
        kind, wanted, comment, author = expected[n].pop(0)
        if row["kind"] != kind:
            raise ValueError("Source order changed")
        counts[row["status"]] += 1
        if not row["options"]:
            continue
        pos = row["options"][0]["page"]
        fmt, got, note, by = produced[pos].pop(0)
        if (note, by) != (comment, author):
            counts["metadata_different"] += 1
        if fmt != kind or n + 1 != pos:
            counts["wrong_page_or_kind"] += 1
        elif wanted == got and wanted:
            counts["same"] += 1
        elif not wanted:
            counts["no_reference"] += 1
        else:
            counts["different"] += 1
    return counts


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "folder", type=Path, help="Path to the pinned pdfannots tests folder"
    )
    args = parser.parse_args()
    logging.getLogger("pypdf").setLevel(logging.ERROR)
    stats = Counter()
    for name, digest in FIXTURES.items():
        blob = (args.folder / name).read_bytes()
        if hashlib.sha256(blob).hexdigest() != digest:
            raise ValueError(f"Wrong fixture version: {name}")
        counts = verify(blob)
        print(name, dict(counts))
        stats += counts
    print("Total", dict(stats))
    if stats != Counter(control=31, unresolved=2, ready=21, review=8, same=29):
        raise SystemExit("Fixture totals changed. Check each result.")
