"""Text-only relocation. Offsets address normalized characters, never PDF points."""

from dataclasses import dataclass
from difflib import SequenceMatcher
import re

WINDOW = 66
MAX_OCCURRENCES = 250
MAX_PROPOSALS = 4


@dataclass(frozen=True)
class Match:
    start: int
    end: int
    exact: bool
    left: float
    right: float
    similarity: float

    @property
    def score(self):
        return (self.left + self.right) * 0.36 + 0.28 * self.similarity


def occurrences(text, needle, cap=MAX_OCCURRENCES + 1):
    if not needle:
        return
    pos = 0
    for _ in range(cap):
        pos = text.find(needle, pos)
        if pos == -1:
            break
        yield pos
        pos += 1


def likeness(a, b):
    if a == b:
        return 1.0 if a else 0.0
    if not a or not b:
        return 0.0
    return SequenceMatcher(None, a, b, autojunk=False).ratio()


def context(a, b):
    # Strings start at the selection and run outward. An empty side is not evidence.
    n = min(len(a), len(b), WINDOW)
    if not n:
        return 0.0
    return (0.6 * likeness(a[:n], b[:n]) + 0.4 * likeness(a[:18], b[:18])) * min(
        1, n / 16
    )


def propose(old, new, a, b):
    """Rank exact spans and bounded revisions between two nearby anchors."""
    quote = old[a:b]
    if not quote or len(quote) > 2400:
        return [], "Unsupported selection length"
    left, right = old[max(0, a - WINDOW) : a], old[b : b + WINDOW]
    exact = list(occurrences(new, quote))
    if len(exact) > MAX_OCCURRENCES:
        return [], "Too many identical occurrences"
    spans = {(i, i + len(quote)) for i in exact}
    # A nearby edit may leave the old phrase verbatim somewhere else.
    # Retain a candidate between matching flanks even when exact hits exist.
    if len(quote) <= 600:
        for width in (16, 9):
            if min(len(left), len(right)) < width:
                continue
            for i in occurrences(new, left[-width:], cap=24):
                start = i + width
                stop = start + len(quote) + min(65, max(10, len(quote) // 2)) + width
                pos = new.find(right[:width], start, stop)
                if start < pos and abs((pos - start) - len(quote)) <= max(
                    10, len(quote) * 0.55
                ):
                    spans.add((start, pos))
    hits = []
    for start, end in spans:
        same = new[start:end] == quote
        sim = 1.0 if same else likeness(quote, new[start:end])
        if not same and sim < 0.48 and len(quote) >= 8:
            continue
        l = context(left[::-1], new[max(0, start - WINDOW) : start][::-1])
        r = context(right, new[end : end + WINDOW])
        hits.append(Match(start, end, same, l, r, sim))
    hits.sort(key=lambda m: (-m.score, m.start, m.end))
    if not hits:
        return [], "No supported destination"
    return hits[:MAX_PROPOSALS], explain(quote, hits, left, right, new)


def explain(quote, hits, left, right, new):
    first = hits[0]
    if not first.exact:
        return "Selected text changed"
    if len(hits) > 1 and first.score - hits[1].score < 0.12:
        return "Similar passages compete"
    if len(quote) < 3:
        return "Selection is very short"
    if first.score < 0.83 or min(first.left, first.right) < 0.54:
        return "Surrounding text changed"

    # Changes to local quantities next to a stable term deserve an extra look.
    def numbers(x):
        return re.findall(r"\d+(?:\.\d+)?", x)

    for before, after in (
        (left[-16:], new[max(0, first.start - 16) : first.start]),
        (right[:16], new[first.end : first.end + 16]),
    ):
        if numbers(before) != numbers(after):
            return "Nearby number changed"
    return "Exact text and distinct context"
