"""Compare suggestions with token-diff boundaries on real revisions."""

import argparse
import json
import sys
from collections import Counter, defaultdict
from difflib import SequenceMatcher
from itertools import pairwise
from pathlib import Path

import pymupdf as pdf

from anchors import bracket
from benchmark import PAIRS
from compare_outputs import simple_match
from margindrift import analyze
from pdfmarks import TextMap
from revisions import PAPERS, readable


def words(mapping):
    starts = [
        i
        for i, g in enumerate(mapping.glyphs)
        if g.space and (not i or mapping.glyphs[i - 1] is not g)
    ] + [len(mapping.text)]
    return starts, [mapping.text[a:b] for a, b in pairwise(starts)]


def stable_context(x, y, a, b, j, k):
    left, right = x[a - 42 : a - 12], x[b + 12 : b + 42]
    return (
        y[j - 42 : j - 12] == left
        and y[k + 12 : k + 42] == right
        and all(text.count(part) == 1 for text in (x, y) for part in (left, right))
    )


def changes(x, y):
    a, left = words(x)
    b, right = words(y)
    ops = SequenceMatcher(None, left, right).get_opcodes()
    for n in range(1, len(ops) - 1):
        prev, change, following = ops[n - 1 : n + 2]
        tag, i, j, l, r = change
        if prev[0] != "equal" or following[0] != "equal":
            continue
        common = min(prev[2] - prev[1], following[2] - following[1])
        if common < 2 or max(j - i, r - l) > 14 or max(a[j] - a[i], b[r] - b[l]) > 90:
            continue
        if min(a[i], b[l], len(x.text) - a[j], len(y.text) - b[r]) < 50:
            continue
        if x.text[a[i] : a[j]] == y.text[b[l] : b[r]]:
            continue
        stable = common >= 6 and stable_context(x.text, y.text, a[i], a[j], b[l], b[r])
        group = "stable" if stable else "other"
        if tag in ("delete", "replace"):
            yield group, tag, a[i], a[j], b[l], b[r]
        if common >= 3:
            yield group, "wide_" + tag, a[i - 3], a[j + 3], b[l - 3], b[r + 3]


def fixed(x, y, a, b, width=42):
    left, right = x[a - width : a], x[b : b + width]
    if y.count(left) != 1 or y.count(right) != 1:
        return None
    start, end = y.index(left) + width, y.index(right)
    return (start, end) if 0 < end - start <= b - a + 100 else None


def adaptive(x, y, a, b):
    """Use the longest anchor pair that identifies a single bounded interval."""
    gap = bracket(x, y, a, b, cap=len(y))
    return gap if gap and gap[0] < gap[1] else None


def label(guess, expected):
    if guess is None:
        return "held"
    return "same" if guess == expected else "different"


def evaluate(folder, paper):
    name, first, last = paper
    counts = defaultdict(Counter)
    with (
        pdf.open(folder / f"{name}v{first}.pdf") as src,
        pdf.open(folder / f"{name}v{last}.pdf") as dst,
    ):
        x, y = TextMap(src), TextMap(dst)
        probes = {}
        for group, kind, a, b, j, k in changes(x, y):
            key = group + "." + kind
            if readable(x, a, b) is None or (j != k and readable(y, j, k) is None):
                counts[key]["excluded"] += 1
                continue
            p, boxes = x.geometry(a, b)
            page = src[p]
            mark = page.add_highlight_annot([box.quad for box in boxes])
            mark.set_info(content=f"EditProbe-{len(probes)}")
            probes[mark.xref] = (key, a, b, j, k)
        with pdf.open(stream=src.tobytes(), filetype="pdf") as annotated:
            rows, _ = analyze(annotated, dst, images=False)
        for row in rows:
            if row["xref"] not in probes:
                continue
            key, a, b, j, k = probes.pop(row["xref"])
            counter = counts[key]
            counter["eligible"] += 1
            expected = (j, k) if j < k else None
            assert row["span"] == [a, b]
            pos = simple_match(x.text, y.text, a, b)
            basic = (pos, pos + b - a) if pos is not None else None
            for method, guess in (
                ("simple", basic),
                ("fixed", fixed(x.text, y.text, a, b)),
                ("adaptive", adaptive(x.text, y.text, a, b)),
            ):
                actual = readable(y, *guess) if guess else None
                counter[method + "." + label(actual, expected)] += 1
            options = [tuple(o["span"]) for o in row["options"]]
            best = options[0] if options else None
            active = best if row["status"] == "ready" else None
            counter["first." + label(best, expected)] += 1
            counter["auto." + label(active, expected)] += 1
            if expected in options:
                counter["in_options"] += 1
            if row.get("gap"):
                counter["visible_gap"] += 1
        assert not probes
    return counts


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--paper", choices=[name for name, _, _ in PAPERS + PAIRS])
    args = parser.parse_args()
    totals = defaultdict(Counter)
    for pair in PAPERS + PAIRS:
        if args.paper and args.paper != pair[0]:
            continue
        print(pair[0], file=sys.stderr, flush=True)
        for group, measure in evaluate(args.folder, pair).items():
            totals[group].update(measure)
    print(json.dumps(totals, indent=2, sort_keys=True))
