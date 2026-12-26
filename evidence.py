"""Local QASPER v0.3 diagnostic. Inputs stay local. Prints counts, never paper text."""

import argparse
import hashlib
import json
import re
import tarfile
import unicodedata
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

import pymupdf as pdf

from compare_outputs import simple_output
from margindrift import analyze, render_pdf
from pdfmarks import TextMap
from verify_marks import inspect_marks

PAPERS = {
    "1610.03807": 2,
    "1803.08419": 2,
    "1810.02268": 3,
    "1905.07562": 2,
    "2003.07459": 2,
}
# A second set, selected after freezing the transfer code at 34ef531.
ADDITIONAL = {
    "1908.11046": 3,
    "1908.05908": 2,
    "1806.07042": 4,
    "1606.07947": 4,
    "2004.04060": 2,
    "1911.03854": 2,
    "1603.07252": 3,
    "1911.04474": 3,
    "1907.12984": 2,
    "1911.12722": 2,
    "1908.06024": 2,
}
ARCHIVE = "72a52a41193e2838b8074f80ac074b94f956b84886c36a61c58a7df4171bdd72"


def plain(s):
    return "".join(unicodedata.normalize("NFKC", s).split())


def collect(paper):
    selected = [
        plain(s)
        for qa in paper["qas"]
        for a in qa["answers"]
        for s in a["answer"].get("highlighted_evidence", [])
    ]
    distinct = sorted(
        {
            t
            for t in selected
            if len(t) >= 12
            and not re.search(r"FLOATSELECTED|BIBREF|TABREF|FIGREF|EQREF", t)
        }
    )
    return distinct


def exclusion(t, old, new):
    if t in old:
        return "repeated"
    if t in new:
        return "present_in_later_version"
    if re.search("SECREF|INLINEFORM", t):
        return "has_placeholder"
    if "".join(c for c in t if c.isalnum()) in "".join(c for c in old if c.isalnum()):
        return "alphanumeric_match"
    if "".join(c for c in t if c.isalpha()) in "".join(c for c in old if c.isalpha()):
        return "letters_match"
    return "other_missing"


def score(blob, refs):
    result = Counter()
    tagged, continued = {}, []
    for page, entries in inspect_marks(blob).items():
        for kind, hits, tag, _ in entries:
            assert kind == "Highlight"
            # Ignore the PDFium discretionary hyphen marker, U+0002.
            text = plain("".join(chr(c) for _, c in sorted(hits) if c != 2))
            result["fragments"] += 1
            if tag:
                assert tag in refs and tag not in tagged
                tagged[tag] = (page, text)
            else:
                continued.append((page, text))
    for tag, (page, text) in tagged.items():
        expected, pno = refs[tag]
        result["written"] += 1
        if page == pno and text == expected:
            result["independent_exact"] += 1
            continue
        matches = [
            (p, tail)
            for p, tail in continued
            if p == page + 1 and tail and text and text + tail == expected
        ]
        if len(matches) == 1 and pno is None:
            # The only split in this sample. Check the expected pages and boundary
            # from the independently inspected 1905.07562 revision.
            assert page == 7 and len(text) == 116 and len(expected) == 142
            assert hashlib.sha256(expected.encode()).hexdigest() == (
                "99365eb6288295f6d1abee99ba7f863f3402181e079f9c4a4ff07e56fa29053e"
            )
            continued.remove(matches[0])
            result["reconstructed"] += 1
        else:
            result["inspect"] += 1
    assert not continued, continued
    return result


def evaluate(original, revision, quotes, work):
    counters = Counter(inputs=len(quotes))
    refs = {}
    marked = work / "marked.pdf"
    with pdf.open(original) as src, pdf.open(revision) as dst:
        assert not any(a for doc in (src, dst) for p in doc for a in p.annots())
        x, y = TextMap(src), TextMap(dst)
        for i, t in enumerate(quotes):
            if x.text.count(t) != 1:
                counters[exclusion(t, x.text, y.text)] += 1
                continue
            start = x.text.index(t)
            try:
                pg, boxes = x.geometry(start, start + len(t))
                if x.coverage(pg, boxes) != (start, start + len(t)):
                    raise ValueError()
            except ValueError:
                counters["source_geometry"] += 1
                continue
            page = src[pg]
            mark = page.add_highlight_annot(boxes)
            tag = f"probe-{i}"
            mark.set_info(content=tag)
            mark.update()
            counters["eligible"] += 1
            counters["multiline"] += int(len(boxes) > 1)
            if y.text.count(t) == 1:
                refs[tag] = (t, y.glyphs[y.text.index(t)].page + 1)
                counters["unique_revision"] += 1
            else:
                refs[tag] = (t, None)
        if not refs:
            return counters
        src.save(marked)
    simple = work / "simple.pdf"
    simple_output(marked, revision, simple)
    counters.update(
        {"simple." + k: v for k, v in score(simple.read_bytes(), refs).items()}
    )
    for method in ("ready", "first"):
        with pdf.open(marked) as src, pdf.open(revision) as dst:
            items, mapping = analyze(src, dst, False)
            assert len(items) == len(refs)
            if method == "ready":
                counters.update("status." + r["status"] for r in items)
                counters.update(
                    "reason." + r["reason"] for r in items if r["status"] != "ready"
                )
            choices = {
                r["id"]: 0
                for r in items
                if r["options"] and (method == "first" or r["status"] == "ready")
            }
            if not choices:
                continue
            data = render_pdf(src, dst, items, mapping, choices)
            counters.update({method + "." + k: v for k, v in score(data, refs).items()})
    return counters


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without -O to enable verification.")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inputs", type=Path)
    parser.add_argument(
        "--additional",
        type=Path,
        metavar="PDF_DIRECTORY",
        help="Run only the additional 11 pairs in the forward direction using PDFs in this directory.",
    )
    args = parser.parse_args()
    arc = args.inputs / "qasper-test.tgz"
    assert hashlib.sha256(arc.read_bytes()).hexdigest() == ARCHIVE
    with tarfile.open(arc) as f:
        papers = json.load(f.extractfile("qasper-test-v0.3.json"))
    results = {}
    pairs = ADDITIONAL if args.additional else PAPERS
    root = args.additional or args.inputs
    for reverse in (False,) if args.additional else (False, True):
        total = Counter()
        by_paper = {}
        for key, v in pairs.items():
            paths = [root / f"{key}v{i}.pdf" for i in (1, v)]
            if reverse:
                paths.reverse()
            with TemporaryDirectory() as temp:
                counts = evaluate(*paths, collect(papers[key]), Path(temp))
            total.update(counts)
            by_paper[key] = dict(counts)
        results["reverse" if reverse else "forward"] = {
            "counts": dict(total),
            "papers": by_paper,
        }
    print(json.dumps(results, ensure_ascii=True, indent=2, sort_keys=True))
