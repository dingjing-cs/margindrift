"""Reproducible stress test over local pairs of versioned, text-based PDFs.

The sampling rule uses evidence outside the ranker's context window. This is a
silver-label locator diagnostic. It cannot establish accuracy on user highlights.
"""

import argparse
from collections import Counter
from difflib import SequenceMatcher
import json
from pathlib import Path
import re
import pymupdf as pdf

from anchors import occurrences, propose
from margindrift import AUTO, file_key, analyze
from pdfmarks import TextMap

PAIRS = [
    ("1706.03762", 1, 7),
    ("2005.11401", 1, 4),
    ("2307.03172", 1, 3),
    ("2106.09685", 1, 2),
]


def samples(x, y):
    """One repeated complete word per 460-character bucket, distant flanks uniquely paired."""
    seen = set()
    for a, g in enumerate(x.glyphs):
        if not g.space or a < 110 or a // 460 in seen or not g.horizontal:
            continue
        m = re.match("[A-Za-z]{4,16}", x.text[a : a + 17])
        if not m:
            continue
        b = a + len(m[0])
        if b + 110 >= len(x.text) or not x.glyphs[b].space:
            continue
        q = x.text[a:b]
        if not 2 <= y.text.count(q) <= 60:
            continue
        left = x.text[a - 106 : a - 80]
        right = x.text[b + 80 : b + 106]
        if any(t.count(s) != 1 for t in (x.text, y.text) for s in (left, right)):
            continue
        j = y.text.index(left) + 106
        if j + len(q) + 80 != y.text.index(right) or y.text[j : j + len(q)] != q:
            continue
        try:
            x.geometry(a, b)
            y.geometry(j, j + len(q))
        except ValueError:
            continue
        seen.add(a // 460)
        yield a, b, j


def score(x, y, a, b):
    q = x[a:b]
    hits = list(occurrences(y, q))
    yield (
        "position",
        min(hits, key=lambda s: abs(s / len(y) - a / len(x)), default=None),
    )
    near = list(occurrences(y, x[a - 12 : b + 12]))
    yield "fixed_context", near[0] + 12 if len(near) == 1 else None
    # A cheap but stronger baseline. Always take the best nearby 44-character context.
    ranks = sorted(
        (
            (
                SequenceMatcher(
                    None,
                    x[a - 22 : b + 22],
                    y[max(0, k - 22) : k + len(q) + 22],
                    autojunk=False,
                ).ratio(),
                k,
            )
            for k in hits
        ),
        reverse=True,
    )
    yield "best_context", ranks[0][1] if ranks and ranks[0][0] >= 0.80 else None
    options, reason = propose(x, y, a, b)
    yield "margindrift", options[0].start if reason == AUTO else None


def evaluate(folder, pair):
    name, first, last = pair
    paths = [folder / (name + "v" + str(v) + ".pdf") for v in (first, last)]
    counts = Counter()
    with pdf.open(paths[0]) as source, pdf.open(paths[1]) as target:
        x, y = TextMap(source), TextMap(target)
        refs = {}
        for a, b, j in samples(x, y):
            page, rects = x.geometry(a, b)
            p = source[page]
            ann = p.add_highlight_annot([r.quad for r in rects])
            refs[ann.xref] = [j, j + b - a]
            counts["probes"] += 1
            missing = y.text[: j - 110] + y.text[j + b - a + 110 :]
            edited = (
                y.text[: j - 8]
                + "(change)"
                + y.text[j : j + b - a]
                + "(change)"
                + y.text[j + b - a + 8 :]
            )
            for case, text, gold in [
                ("stable", y.text, j),
                ("removed", missing, None),
                ("near_edit", edited, j),
            ]:
                for method, pred in score(x.text, text, a, b):
                    label = (
                        "held"
                        if pred is None
                        else "correct"
                        if pred == gold
                        else "wrong"
                    )
                    counts[f"{case}.{method}.{label}"] += 1
        # Round-trip source markup and score the actual extractor, not just string matching.
        with pdf.open(stream=source.tobytes(), filetype="pdf") as annotated:
            rows, _ = analyze(annotated, target, images=False)
            for row in rows:
                if row["xref"] not in refs:
                    continue
                label = (
                    "held"
                    if row["status"] != "ready"
                    else (
                        "correct"
                        if row["options"][0]["span"] == refs[row["xref"]]
                        else "wrong"
                    )
                )
                counts["embedded." + label] += 1
        assert sum(v for k, v in counts.items() if k.startswith("embedded.")) == len(
            refs
        )
    return dict(
        inputs={p.name: file_key(p) for p in paths}, counts=dict(sorted(counts.items()))
    )


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument(
        "directory", type=Path, help="Local arXiv PDFs named as listed in BENCHMARK.md"
    )
    args = cli.parse_args()
    results = [evaluate(args.directory, pair) for pair in PAIRS]
    total = sum((Counter(row["counts"]) for row in results), Counter())
    print(
        json.dumps({"results": results, "total": dict(total)}, indent=2, sort_keys=True)
    )
