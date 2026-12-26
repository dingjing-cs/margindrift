"""Generate marked papers and grade output PDFs. Never launch third-party software."""

import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from itertools import pairwise
from pathlib import Path

import pymupdf as pdf

from benchmark import samples
from margindrift import file_key, run
from pdfmarks import TextMap, copy_mark
from revisions import PAPERS, longer_flanks

TAG = re.compile(r"\bMDProbe-(short|long)-(\d+)\b")


def longer_samples(x, y):
    """One unique phrase per 1,600-character bucket. No score-based filtering."""
    used = set()
    for start, first in enumerate(x.glyphs):
        bucket = start // 1600
        if bucket in used or not first.space or not first.text.isalpha():
            continue
        end = next(
            (
                j
                for j in range(start + 40, min(start + 73, len(x.text)))
                if x.glyphs[j].space
            ),
            None,
        )
        if end is None or sum(g.space for g in x.glyphs[start:end]) < 6:
            continue
        quote = x.text[start:end]
        if x.text.count(quote) != 1 or y.text.count(quote) != 1:
            continue
        target = y.text.index(quote)
        try:
            x.geometry(start, end)
            y.geometry(target, target + len(quote))
        except ValueError:
            continue
        used.add(bucket)
        yield start, end, target


def inputs(folder):
    for name, first, last in PAPERS:
        yield name, folder / f"{name}v{first}.pdf", folder / f"{name}v{last}.pdf"


def make_pair(original, revision, marked):
    refs = {}
    with pdf.open(original) as src, pdf.open(revision) as dst:
        if any(True for doc in (src, dst) for page in doc for _ in page.annots()):
            raise ValueError(
                "The evaluation needs annotation-free source and target files."
            )
        x, y = TextMap(src), TextMap(dst)
        for group, spans in (("short", samples(x, y)), ("long", longer_samples(x, y))):
            for a, b, j in spans:
                p, boxes = x.geometry(a, b)
                page = src[p]
                mark = page.add_highlight_annot([r.quad for r in boxes])
                tag = f"MDProbe-{group}-{len(refs)}"
                mark.set_info(content=tag)
                mark.update()
                refs[tag] = [j, j + b - a, len(boxes)]
        src.save(marked)
    return refs


def simple_match(x, y, a, b):
    """Use a unique exact hit, otherwise require the reciprocal context match."""
    quote = x[a:b]
    if x.count(quote) == 1 and y.count(quote) == 1:
        return y.index(quote)
    pos = longer_flanks(x, y, a, b)
    if pos is not None and longer_flanks(y, x, pos, pos + len(quote)) == a:
        return pos
    return None


def simple_output(marked, revision, path):
    """Share extraction and geometry checks but skip MarginDrift's ranking and review."""
    with pdf.open(marked) as src, pdf.open(revision) as dst:
        x, y = TextMap(src), TextMap(dst)
        for page in src:
            for mark in page.annots():
                try:
                    a, b = x.locate(page.number, mark.vertices)
                    j = simple_match(x.text, y.text, a, b)
                    if j is None:
                        continue
                    p, boxes = y.geometry(j, j + b - a)
                    if y.coverage(p, boxes) != (j, j + b - a):
                        continue
                except ValueError:
                    continue
                copy_mark(dst[p], mark, boxes)
        dst.save(path)


def build(folder, work):
    work.mkdir(parents=True, exist_ok=False)
    (work / "marked").mkdir()
    (work / "ready").mkdir()
    (work / "simple").mkdir()
    (work / "external").mkdir()
    manifest = {}
    for name, original, revision in inputs(folder):
        print(name, "preparing", file=sys.stderr, flush=True)
        marked = work / "marked" / (name + ".pdf")
        refs = make_pair(original, revision, marked)
        manifest[name] = {
            "source": file_key(original),
            "target": file_key(revision),
            "references": refs,
        }
        run(marked, revision, work / "ready" / (name + ".pdf"), apply=True)
        simple_output(marked, revision, work / "simple" / (name + ".pdf"))
    (work / "manifest.json").write_text(json.dumps(manifest), encoding="utf8")


def inside(quad, x, y):
    """PDF quads store the bottom two points in reading order."""
    polygon = [quad.ul, quad.ur, quad.lr, quad.ll, quad.ul]
    sides = [
        (b.x - a.x) * (y - a.y) - (b.y - a.y) * (x - a.x) for a, b in pairwise(polygon)
    ]
    return min(sides) >= 0 or max(sides) <= 0


def hits(mapping, page, vertices):
    """Count every covered non-space character, including separated occurrences."""
    if not vertices or len(vertices) % 4:
        raise ValueError("Invalid highlight")
    found = set()
    lo, hi = mapping.starts[page : page + 2]
    for i in range(0, len(vertices), 4):
        quad = pdf.Quad(vertices[i : i + 4])
        rect = quad.rect
        for k in range(lo, hi):
            x0, y0, x1, y1 = mapping.glyphs[k].box
            if (
                rect.x0 <= (x0 + x1) / 2 < rect.x1
                and rect.y0 <= (y0 + y1) / 2 < rect.y1
                and inside(quad, (x0 + x1) / 2, (y0 + y1) / 2)
            ):
                found.add(k)
    return found


def category(actual, expected):
    if actual is None:
        return "absent"
    if actual == expected:
        return "exact"
    if expected < actual:
        return "extra"
    if actual & expected:
        return "partial"
    return "elsewhere"


def grade(path, target, refs):
    counts = defaultdict(Counter)
    with pdf.open(path) as output:
        visible = TextMap(output)
        if target.text != visible.text or target.starts != visible.starts:
            raise ValueError(f"Text or pagination changed in {path.name}")
        observed = {}
        for page in output:
            for mark in page.annots():
                content = mark.info.get("content", "")
                matches = list(TAG.finditer(content))
                if mark.type[1] != "Highlight" or len(matches) != 1:
                    raise ValueError(
                        f"Unexpected annotation or missing ID in {path.name}"
                    )
                tag = matches[0][0]
                if tag not in refs or tag in observed:
                    raise ValueError(f"Unknown or duplicate ID in {path.name}")
                observed[tag] = hits(visible, page.number, mark.vertices)
                if content != tag:
                    counts[matches[0][1]]["comment_modified"] += 1
        for tag, (start, end, boxes) in refs.items():
            group = TAG.fullmatch(tag)[1]
            counter = counts[group]
            counter["total"] += 1
            counter["multiline_source"] += int(boxes > 1)
            expected = set(range(start, end))
            actual = observed.get(tag)
            outcome = category(actual, expected)
            counter[outcome] += 1
            if outcome == "extra":
                over = len(actual - expected)
                counter["extra_at_most_two" if over <= 2 else "extra_over_two"] += 1
                if max(actual) - min(actual) + 1 != len(actual):
                    counter["extra_separated"] += 1
            if (
                outcome == "elsewhere"
                and actual
                and visible.glyphs[min(actual)].page != target.glyphs[start].page
            ):
                counter["elsewhere_other_page"] += 1
    return counts


def score(folder, work, method):
    manifest = json.loads((work / "manifest.json").read_text(encoding="utf8"))
    summary = defaultdict(Counter)
    papers = {}
    for name, original, revision in inputs(folder):
        entry = manifest[name]
        if entry["source"] != file_key(original) or entry["target"] != file_key(
            revision
        ):
            raise ValueError(f"Changed input for {name}")
        with pdf.open(revision) as doc:
            counts = grade(
                work / method / (name + ".pdf"), TextMap(doc), entry["references"]
            )
        papers[name] = counts
        for group, counter in counts.items():
            summary[group].update(counter)
    print(json.dumps({"summary": summary, "papers": papers}, sort_keys=True, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("build", "ready", "simple", "external"))
    parser.add_argument(
        "folder", type=Path, help="Directory of source PDF version pairs"
    )
    parser.add_argument(
        "work", type=Path, help="New local scratch directory for the build step"
    )
    args = parser.parse_args()
    if args.action == "build":
        build(args.folder, args.work)
    else:
        score(args.folder, args.work, args.action)
