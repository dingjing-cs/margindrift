"""Compare revised full sentences against the manual arXivEdits alignment subset."""

import argparse
import json
import re
import sys
import unicodedata
from collections import Counter
from hashlib import sha256
from pathlib import Path

import pymupdf as pdf

from margindrift import (
    analyze,
    existing_marks,
    find_rewrites,
    render_pdf,
    validate_choices,
)
from pdfmarks import TextMap
from rewrites import SentenceSearch, fuzzy
from rulebook import Reader, add_marks, safe

DEV_SHA = "2252147b738a52133f7617b352c7e77639b0efe951adeacb3e371a4cd6dbfadf"
TEST_SHA = "995f042d44e87c2d891429e2d30bf22c9f97a4dd9c3799854944325b31a18eb0"


def plain(text):
    return "".join(unicodedata.normalize("NFKC", text).split())


def selected(p):
    left, right = map(Counter, zip(*p["alignment"]))
    manual = sorted(
        {
            tuple(pair)
            for field in (
                "manual_alignment_paragraph_alignment",
                "manual_alignment_top_k",
            )
            for pair in p[field]
        }
    )
    for a, b in manual:
        if (
            [a, b] not in p["alignment"]
            or a not in p["1"]
            or b not in p["2"]
            or left[a] != 1
            or right[b] != 1
        ):
            continue
        x, y = p["1"][a], p["2"][b]
        if any("[" in s or not 32 <= len(plain(s)) <= 330 for s in (x, y)):
            continue
        if plain(x) != plain(y):
            yield a, b


def sample(data):
    ranked = [
        (len(list(selected(p))), key)
        for key, p in data.items()
        if re.fullmatch(r"\d{4}\.\d{4,5}", key) and set(p["license"]) == {"1", "2"}
    ]
    return sorted(ranked, key=lambda x: (-x[0], x[1]))[:10]


def printed(mapping):
    # Include the discretionary line-end hyphens ignored by TextMap.
    chars = []
    positions = []
    for i, ch in enumerate(mapping.text):
        if i in mapping._hyphens:
            chars.append(mapping._hyphens[i][0])
            positions.append(i)
        chars.append(ch)
        positions.append(i)
    return "".join(chars), positions


def unique(text, query):
    a = text.find(query)
    if a >= 0 and text.find(query, a + 1) < 0:
        return a, a + len(query)


def locate(mapping, query, raw):
    text, index = raw
    span = unique(text, query)
    if span:
        a, b = span
        hit = (index[a], index[b - 1] + 1)
        if safe(mapping, hit):
            return hit, "printed"
    hit = unique(mapping.text, query)
    if not hit:
        return None, "not_unique_or_absent"
    if not safe(mapping, hit):
        return None, "geometry"
    return hit, "joined"


def bookends(old, new, a, b):
    if a < 42 or b + 42 > len(old):
        return None
    left, right = unique(new, old[a - 42 : a]), unique(new, old[b : b + 42])
    if left and right and 0 < right[0] - left[1] <= b - a + 100:
        return left[1], right[0]


def grade(span, ref):
    if not span:
        return "held"
    if tuple(span) == ref:
        return "same"
    if span[1] > ref[0] and span[0] < ref[1]:
        return "overlap"
    return "elsewhere"


def compare(folder, key, p):
    old, new = [folder / f"{key}v{i}.pdf" for i in (1, 2)]
    with pdf.open(old) as src, pdf.open(new) as dst:
        x, y = TextMap(src), TextMap(dst)
    print_x, print_y = printed(x), printed(y)
    inputs, expected, details = {}, {}, {}
    stats = Counter()
    for a, b in selected(p):
        stats["total"] += 1
        source, left = locate(x, plain(p["1"][a]), print_x)
        ref, right = locate(y, plain(p["2"][b]), print_y)
        stats["old." + left] += 1
        stats["new." + right] += 1
        if not source or not ref:
            continue
        if x.text[slice(*source)] == y.text[slice(*ref)]:
            stats["indistinguishable"] += 1
        stats["eligible"] += 1
        if left == right == "printed":
            stats["both_printed"] += 1
        inputs[a], expected[a] = source, ref
        details[a] = {
            "new_id": b,
            "source": source,
            "ref": ref,
            "old": left,
            "new": right,
        }
    if not inputs:
        return {"counts": stats, "details": details}

    engine = SentenceSearch(x, y)
    project = engine.project
    segments = engine.segments
    locations = {
        name: {} for name in ("exact", "flanks", "diff", "fuzzy", "ready", "first")
    }
    for a, (u, v) in inputs.items():
        quote = x.text[u:v]
        candidates = {
            "exact": unique(y.text, quote),
            "flanks": bookends(x.text, y.text, u, v),
            "diff": project(u, v) if project else None,
            "fuzzy": fuzzy(quote, y, segments),
        }
        for mode, span in candidates.items():
            if span and safe(y, span):
                locations[mode][a] = span

    marked = add_marks(old, x, inputs)
    actual = {}
    batches = [{}, {}]
    with pdf.open(stream=marked, filetype="pdf") as src, pdf.open(new) as dst:
        rows, mapping = analyze(src, dst, False)
        approved = {}
        occupied = existing_marks(dst, mapping)
        seen = set()
        for r in rows:
            name = r["comment"]
            if name not in inputs:
                continue
            if tuple(r.get("span", [])) != inputs[name]:
                raise ValueError(f"Source round-trip failed for {name}")
            seen.add(name)
            regular = {tuple(o["span"]) for o in r["options"]}
            extra = {}
            if 32 <= r["span"][1] - r["span"][0] <= 300:
                hits = find_rewrites(r, "lab", engine, dst, existing=occupied)["hits"]
                extra = {
                    tuple(item["span"]): item["method"]
                    for item in hits
                    if tuple(item["span"]) not in regular
                }
                for batch, item in zip(batches, hits):
                    if tuple(item["span"]) in extra:
                        batch[r["id"]] = item["manual"]
            for span, method in extra.items():
                stats["added." + grade(span, expected[name])] += 1
                if method == "both":
                    stats["agreement." + grade(span, expected[name])] += 1
            union = regular | set(extra)
            if expected[name] in union:
                stats["combined.same"] += 1
            elif union:
                stats["combined.no_correct"] += 1
            else:
                stats["combined.empty"] += 1
            details[name].update(
                status=r["status"],
                reason=r["reason"],
                extra=[(s, m) for s, m in extra.items()],
            )
            if not r["options"]:
                continue
            span = tuple(r["options"][0]["span"])
            locations["first"][name] = span
            approved[r["id"]] = 0
            if r["status"] == "ready":
                locations["ready"][name] = span
            if expected[name] in [tuple(o["span"]) for o in r["options"]]:
                stats["any.same"] += 1
        if seen != set(inputs):
            raise ValueError("Missing source mark")
        if approved:
            actual["first"] = render_pdf(src, dst, rows, mapping, approved)

    reader = Reader(new.read_bytes())
    truth = reader.read(add_marks(new, y, expected))
    # Actually accept each additional preview once, including bad suggestions.
    # Use separate copies so a second alternative cannot inherit the first mark.
    for batch in batches:
        if not batch:
            continue
        with pdf.open(stream=marked, filetype="pdf") as src, pdf.open(new) as dst:
            choices, _ = validate_choices(
                {"plan": "lab", "choices": batch}, "lab", rows, mapping, dst
            )
            output = render_pdf(src, dst, rows, mapping, choices)
        targets = {
            r["comment"]: choices[r["id"]]["span"] for r in rows if r["id"] in choices
        }
        reference = reader.read(add_marks(new, y, targets))
        exported = reader.read(output)
        for name in targets:
            if name not in exported or exported[name] != reference[name]:
                raise ValueError(f"Manual export mismatch {name}")
            stats["added.exported"] += 1
            if exported[name] == truth[name]:
                stats["added.verified"] += 1
    for mode, targets in locations.items():
        blob = actual.get(mode)
        if not blob and targets:
            blob = add_marks(new, y, targets)
        read = reader.read(blob) if blob else {}
        for name, ref in expected.items():
            span = targets.get(name)
            score = grade(span, ref)
            stats[mode + "." + score] += 1
            details[name][mode] = span
            if name not in truth or name not in read and span:
                raise ValueError(f"Missing annotation {name}")
            if span and read[name] == truth[name]:
                stats[mode + ".verified"] += 1
            if score == "same" and read[name] != truth[name]:
                raise ValueError(f"Geometry mismatch {name}")
    return {"counts": stats, "details": details}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--split", choices=("test", "dev"), default="test")
    args = parser.parse_args()
    split = args.split
    raw = (args.folder / f"arxiv-edits-{split}.json").read_bytes()
    if sha256(raw).hexdigest() != (TEST_SHA if split == "test" else DEV_SHA):
        parser.error(f"Expected the documented sentence alignment {split} set.")
    data = json.loads(raw)
    total = Counter()
    results = {}
    for n, key in sample(data):
        results[key] = compare(args.folder / "manual-revision", key, data[key])
        counts = results[key]["counts"]
        if counts["total"] != n:
            raise ValueError(f"Unexpected population for {key}")
        total.update(counts)
        print(key, counts["total"], counts["eligible"], flush=True, file=sys.stderr)
    print(json.dumps({"counts": total, "papers": results}, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
