"""Evaluate unmodified revisions, controlled page reordering and missing pages.

Outputs only counts and source digests. Do not redistribute the source PDFs.
"""

import argparse
import itertools
import json
import sys
from bisect import bisect_right
from collections import Counter
from difflib import SequenceMatcher
from pathlib import Path

import pymupdf as pdf

from anchors import occurrences
from benchmark import samples
from margindrift import analyze, file_key, render_pdf
from pdfmarks import TextMap

PAPERS = [
    ("1807.06209", 1, 4),
    ("2210.05687", 1, 2),
    ("2202.00057", 1, 2),
    ("1706.03734", 1, 2),
    ("1207.7235", 1, 2),
]


def token_diff(old, new):
    """Map complete unchanged tokens through a single whole-document diff."""

    def tokens(doc):
        starts = [
            i
            for i, g in enumerate(doc.glyphs)
            if g.space and (not i or doc.glyphs[i - 1] is not g)
        ] + [len(doc.text)]
        return starts, [doc.text[i:j] for i, j in itertools.pairwise(starts)]

    a, left = tokens(old)
    b, right = tokens(new)
    matches = SequenceMatcher(None, left, right).get_matching_blocks()
    blocks = [(a[i], a[i + k], b[j]) for i, j, k in matches if k]
    starts = [l for l, r, j in blocks]

    def locate(left, right):
        i = bisect_right(starts, left) - 1
        if i >= 0 and right <= blocks[i][1]:
            return blocks[i][2] + left - blocks[i][0]

    return locate


def longer_flanks(x, y, a, b):
    """Consider all exact matches, require .8 context and a .1 lead."""
    q = x[a:b]
    w = 64
    ranks = sorted(
        (
            (
                SequenceMatcher(
                    None,
                    x[max(0, a - w) : b + w],
                    y[max(0, k - w) : k + len(q) + w],
                    autojunk=False,
                ).ratio(),
                k,
            )
            for k in occurrences(y, q)
        ),
        reverse=True,
    )
    if (
        ranks
        and ranks[0][0] >= 0.8
        and (len(ranks) < 2 or ranks[0][0] - ranks[1][0] >= 0.1)
    ):
        return ranks[0][1]
    return None


def fixed(x, y, a, b):
    near = list(occurrences(y, x[a - 12 : b + 12]))
    return near[0] + 12 if len(near) == 1 else None


def mutual_snippet(x, y, a, b):
    for size in (64, 32, 16, 8, 4):
        if a < size or b + size > len(x):
            continue
        key = x[a - size : b + size]
        pos = y.find(key)
        if (
            pos >= 0
            and y.find(key, pos + 1) < 0
            and x.find(key) == a - size
            and x.find(key, a - size + 1) < 0
        ):
            return pos + size


def readable(y, l, r):
    try:
        page, rects = y.geometry(l, r)
        if y.coverage(page, rects) == (l, r):
            return l, r
    except ValueError:
        return None


def tally(table, name, guess, gold):
    label = "held" if guess is None else ("correct" if guess == gold else "wrong")
    table[f"{name}.{label}"] += 1


def run_variant(source, dest, x, gold):
    counts = Counter()
    # Each gold span is attached to the original destination page and an offset in it.
    rows, y = analyze(source, dest, images=False)
    diff = token_diff(x, y)
    choices = {}
    for row in rows:
        if row["xref"] not in gold:
            continue
        a, b, j = gold[row["xref"]]
        correct = None if j is None else (j, j + b - a)
        counts["probes"] += 1
        if row.get("span") != [a, b]:
            counts["read_mismatch"] += 1
        if row.get("span"):
            a, b = row["span"]
            longer = longer_flanks(x.text, y.text, a, b)
            returns = (
                longer is not None
                and longer_flanks(y.text, x.text, longer, longer + b - a) == a
            )
            guesses = [
                ("fixed", fixed(x.text, y.text, a, b)),
                ("long", longer),
                ("reciprocal", longer if returns else None),
                ("mutual", mutual_snippet(x.text, y.text, a, b)),
                ("diff", diff(a, b)),
            ]
        else:
            guesses = [
                (key, None) for key in ("fixed", "long", "mutual", "diff", "reciprocal")
            ]
        for method, pred in guesses:
            tally(
                counts,
                method,
                None if pred is None else readable(y, pred, pred + b - a),
                correct,
            )
        options = [tuple(o["span"]) for o in row["options"]]
        picked = row["status"] == "ready"
        if picked:
            choices[row["id"]] = 0
        tally(counts, "studio", options[0] if picked else None, correct)
        if not picked and correct is not None:
            counts["why." + row["reason"]] += 1
            if not options or correct not in options:
                counts["review.absent"] += 1
            elif options[0] == correct:
                counts["review.first"] += 1
            else:
                counts["review.other"] += 1
    if choices:
        out = render_pdf(source, dest, rows, y, choices)
        with pdf.open(stream=out, filetype="pdf") as after:
            assert len(dest) == len(after)
        counts["verified_writes"] = len(choices)
    assert len(gold) == counts["probes"], (len(gold), counts)
    return counts


def evaluate(folder, pair):
    name, first, last = pair
    a, b = [folder / f"{name}v{v}.pdf" for v in (first, last)]
    results = {}
    with pdf.open(a) as old, pdf.open(b) as new:
        x, y = TextMap(old), TextMap(new)
        anchors = {}
        for l, r, ref in samples(x, y):
            p, rects = x.geometry(l, r)
            page = old[p]
            ann = page.add_highlight_annot([q.quad for q in rects])
            idx = y.glyphs[ref].page
            anchors[ann.xref] = (l, r, idx, ref - y.starts[idx])
        if not anchors:
            raise ValueError(name + " has no samples")
        print(name, len(anchors), "probes", file=sys.stderr, flush=True)
        pages = list(range(len(new)))
        with pdf.open(stream=old.tobytes(), filetype="pdf") as source:
            for kind, indices in [
                ("actual", pages),
                ("reversed", pages[::-1]),
                ("removed", pages[::2]),
                ("removed", pages[1::2]),
            ]:
                if not indices:
                    continue
                offsets = {}
                cur = 0
                for i in indices:
                    offsets[i] = cur
                    cur += y.starts[i + 1] - y.starts[i]
                gold = {
                    uid: (l, r, offsets[i] + j if i in offsets else None)
                    for uid, (l, r, i, j) in anchors.items()
                    if (i in offsets) == (kind != "removed")
                }
                if not gold:
                    continue
                with pdf.open(b) as dst:
                    if kind != "actual":
                        dst.select(indices)
                    result = run_variant(source, dst, x, gold)
                    results.setdefault(kind, Counter()).update(result)
    return {"inputs": {p.name: file_key(p) for p in (a, b)}, "counts": results}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument("--paper", choices=[pair[0] for pair in PAPERS])
    args = parser.parse_args()
    results = []
    for pair in PAPERS:
        if not args.paper or pair[0] == args.paper:
            results.append(evaluate(args.folder, pair))
    totals = {
        kind: sum((r["counts"][kind] for r in results), Counter())
        for kind in ("actual", "reversed", "removed")
    }
    print(json.dumps({"results": results, "totals": totals}, indent=2, sort_keys=True))
