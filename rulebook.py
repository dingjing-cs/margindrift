"""Compare placements against numbered clauses in historical WCA rulebooks."""

import argparse
import io
import json
import re
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass
from itertools import groupby
from pathlib import Path

import pymupdf as pdf
import pypdf
import pypdfium2 as engine

from compare_outputs import simple_match
from margindrift import analyze, file_key, render_pdf
from pdfmarks import TextMap
from revisions import token_diff
from verify_marks import centers, covered

SOURCES = {
    "2017-06-19": "4c78bbe2e0b65b8193daa394a308ecca3b58bd5b90cf8d37a77e7f6db4685170",
    "2022-06-01": "d6ea6feadee4208d88149683bd6eb4f5551286a632cd84e1f00e294b7c5f282e",
    "2023-08-01": "50df0f6014027f971957e3ae145991d6b8df3a6edad87d63550c75d4bc23b16f",
    "2024-01-01": "a1e750f1abd7438bdd21c172d5979892e2a35a84b208be006dfa739f480926fb",
    "2025-01-01": "de1775db10609d704abe6435e2651ad8051bb1ece19e9c2aa542deb99fd1e582",
}
PAIRS = [
    ("2024-01-01", "2025-01-01"),
    ("2022-06-01", "2023-08-01"),
    ("2017-06-19", "2025-01-01"),
]
LABEL = re.compile(r"^[-–•∗●◦○]?((?:\d+[a-z]|[A-H]\d)[a-z0-9]*\+*)\)(?![.)\],;:])")


@dataclass
class Clause:
    start: int
    end: int
    modal: tuple
    action: tuple
    words: tuple
    page: int


def first_modal(mapping, a, b):
    """Take the first qualifying modal plus three plain alphabetic tokens."""
    tokens = []
    starts = [
        i
        for i in range(a, b)
        if i == a
        or (mapping.glyphs[i].space and mapping.glyphs[i - 1] is not mapping.glyphs[i])
    ]
    for start, end in zip(starts, starts[1:] + [b]):
        tokens.append((mapping.text[start:end], start, end))
    for i, (word, left, _) in enumerate(tokens):
        if word not in ("must", "may", "should"):
            continue
        j = i + 1
        if j < len(tokens) and tokens[j][0] == "not":
            j += 1
        if j + 3 > len(tokens):
            continue
        verb = tuple(w for w, s, e in tokens[j : j + 3])
        if not all(w.isalpha() for w in verb):
            continue
        return Clause(
            a,
            b,
            (left, tokens[j - 1][2]),
            (tokens[j][1], tokens[j + 2][2]),
            verb,
            mapping.glyphs[left].page,
        )
    return None


def clauses(mapping):
    """Use the printed label and stop at the next label or page margin."""
    found = defaultdict(list)
    for a, b in zip(mapping.starts, mapping.starts[1:]):
        pos = a
        labels = []
        for _, line in groupby(mapping.glyphs[a:b], key=lambda g: g.line):
            glyphs = list(line)
            y = glyphs[0].box[1]
            if y < 32 or y > 750:
                break
            name = LABEL.match(mapping.text[pos : pos + len(glyphs)])
            if name:
                labels.append((name[1], pos))
            pos += len(glyphs)
        for (name, start), (_, stop) in zip(labels, labels[1:] + [("", pos)]):
            found[name].append((start, stop))
    unique = {name: ranges[0] for name, ranges in found.items() if len(ranges) == 1}
    results = {k: first_modal(mapping, *v) for k, v in unique.items()}
    return {k: v for k, v in results.items() if v}, len(unique)


def safe(mapping, span):
    try:
        p, boxes = mapping.geometry(*span)
        return tuple(mapping.coverage(p, boxes)) == tuple(span)
    except ValueError:
        return False


def samples(x, y):
    a, na = clauses(x)
    b, nb = clauses(y)
    matched = {}
    flags = Counter()
    for label, item in a.items():
        if label not in b:
            flags["no_paired_modal"] += 1
            continue
        target = b[label]
        if item.words != target.words:
            flags["different_action"] += 1
            continue
        if not all(
            safe(doc, getattr(row, field))
            for field in ("action", "modal")
            for doc, row in ((x, item), (y, target))
        ):
            flags["invalid_geometry"] += 1
            continue
        matched[label] = (item, target)
        flags["eligible"] += 1
        if item.page != target.page:
            flags["different_page"] += 1
        if x.read(*item.modal) != y.read(*target.modal):
            flags["different_modal"] += 1
        if "+" in label:
            flags["guideline"] += 1
    return matched, {"labels": [na, nb], "with_modal": [len(a), len(b)], **flags}


def add_marks(path, mapping, spans):
    with pdf.open(path) as doc:
        for name, span in spans.items():
            p, rects = mapping.geometry(*span)
            page = doc[p]
            a = page.add_highlight_annot([box.quad for box in rects])
            a.set_info(content=name)
            a.update()
        return doc.tobytes(deflate=True)


class Reader:
    """Keep one PDFium text layer. A reference mark and each output use identical pages."""

    def __init__(self, data):
        self.pages = []
        with engine.PdfDocument(data) as doc:
            for p in doc:
                self.pages.append(list(centers(p)))
                p.close()

    def read(self, data):
        result = defaultdict(list)
        doc = pypdf.PdfReader(io.BytesIO(data), strict=False)
        for i, p in enumerate(doc.pages):
            for ref in p.get("/Annots", []):
                mark = ref.get_object()
                if mark.get("/Subtype") != "/Highlight":
                    continue
                name = str(mark.get("/Contents", ""))
                hits = covered(self.pages[i], list(map(float, mark["/QuadPoints"])))
                if name and not hits:
                    raise ValueError("Empty highlighted passage")
                result[name].append((i, hits))
        return result


def inside_label(y, target, q):
    start = y.text.find(q, target.start, target.end)
    if start >= 0 and y.text.find(q, start + 1, target.end) < 0:
        return start
    return None


def locations(method, field, pairs, x, y, align):
    for label, (a, b) in pairs.items():
        start, stop = getattr(a, field)
        q = x.text[start:stop]
        if method == "reciprocal":
            j = simple_match(x.text, y.text, start, stop)
        elif method == "word_diff":
            j = align(start, stop)
        elif method == "number":
            j = inside_label(y, b, q)
        else:
            raise ValueError(method)
        if j is not None and safe(y, (j, j + len(q))):
            yield label, (j, j + len(q))


def study(old, new, x, y, pairs, field, align, reader):
    inputs = {k: getattr(a, field) for k, (a, b) in pairs.items()}
    expected = {k: getattr(b, field) for k, (a, b) in pairs.items()}
    truth = reader.read(add_marks(new, y, expected))
    assert truth.keys() == pairs.keys()
    marked = add_marks(old, x, inputs)
    with pdf.open(stream=marked, filetype="pdf") as src, pdf.open(new) as dst:
        rows, _ = analyze(src, dst, images=False)
    assert len(rows) == len(pairs)
    indexed = {r["comment"]: r for r in rows}
    assert indexed.keys() == pairs.keys()
    for k, r in indexed.items():
        if tuple(r.get("span", [])) != inputs[k]:
            raise ValueError("Source range did not survive")
    records = {}
    for label, (a, b) in pairs.items():
        r = indexed[label]
        records[label] = {
            "label": r.get("label"),
            "options": [[o.get("label"), o["span"]] for o in r["options"]],
            "modal_cue": bool(r["options"])
            and any(
                d[0].startswith("modal-") for d in r["options"][0].get("changes", [])
            ),
            "pages": [a.page + 1, b.page + 1],
            "modal": [x.text[slice(*a.modal)], y.text[slice(*b.modal)]],
            "reason": r["reason"],
            "status": r["status"],
            "reference": list(expected[label]),
            "proposed": r["options"][0]["span"] if r["options"] else None,
        }
    result = {"status": dict(Counter(r["status"] for r in rows))}
    for method in ("reciprocal", "word_diff", "number", "auto", "first"):
        if method in ("auto", "first"):
            choices = {
                r["id"]: 0
                for r in rows
                if r["options"] and (method == "first" or r["status"] == "ready")
            }
        else:
            spans = locations(method, field, pairs, x, y, align)
            choices = {indexed[k]["id"]: {"span": list(span)} for k, span in spans}
        with pdf.open(stream=marked, filetype="pdf") as src, pdf.open(new) as dst:
            data = render_pdf(src, dst, rows, y, choices)
        landed = reader.read(data)
        assert landed.keys() <= pairs.keys()
        assert len(landed) == len(choices)
        counts = Counter()
        for label, ref in truth.items():
            out = landed.get(label)
            grade = "held" if not out else "equal" if out == ref else "different"
            counts[grade] += 1
            records[label][method] = grade
            if grade == "different":
                records[label][method + "_page"] = out[0][0] + 1
        result[method] = dict(counts)
    return result, records


def run(folder, idx):
    names = PAIRS[idx]
    paths = []
    for name in names:
        p = folder / (name + ".pdf")
        if file_key(p) != SOURCES[name]:
            raise ValueError(name)
        paths.append(p)
    with pdf.open(paths[0]) as src, pdf.open(paths[1]) as dst:
        x, y = TextMap(src), TextMap(dst)
    pairs, stats = samples(x, y)
    print(names, stats, file=sys.stderr, flush=True)
    reader = Reader(paths[1].read_bytes())
    align = token_diff(x, y)
    summary = {"pair": names, "selection": stats}
    records = {}
    for field in ("action", "modal"):
        summary[field], records[field] = study(
            *paths, x, y, pairs, field, align, reader
        )
        print(field, summary[field], file=sys.stderr, flush=True)
    return summary, records


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without -O to keep the checks.")
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "folder",
        type=Path,
        help="Directory with date-named historical PDFs, see RULEBOOK.md",
    )
    p.add_argument("pair", type=int, choices=[0, 1, 2])
    p.add_argument("--details", action="store_true")
    args = p.parse_args()
    summary, records = run(args.folder, args.pair)
    print(json.dumps([summary, records] if args.details else summary))
