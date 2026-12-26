"""Text-only relocation. Offsets address normalized characters, never PDF points."""

import re
from dataclasses import dataclass
from difflib import SequenceMatcher

WINDOW = 66
NEAR = 18
MAX_OCCURRENCES = 250
MAX_PROPOSALS = 4
MIN_LEAD = 0.12


def weighted_score(left, right, similarity):
    return (left + right) * 0.36 + 0.28 * similarity


def weighted_context(full, near):
    return 0.6 * full + 0.4 * near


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
        return weighted_score(self.left, self.right, self.similarity)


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
    return weighted_context(likeness(a[:n], b[:n]), likeness(a[:NEAR], b[:NEAR])) * min(
        1, n / 16
    )


def unique_gap(text, left, right, limit, cap):
    """Only count neighbours in the right order and within the edit budget."""
    found = None
    for n, i in enumerate(occurrences(text, left, cap=cap + 1)):
        if n >= cap:
            return None
        start = i + len(left)
        window = text[start : start + limit + len(right)]
        for offset in occurrences(window, right, cap=2):
            if found is not None:
                return None
            found = (start, start + offset)
    return found


def bracket(old, new, a, b, *, reverse=False, cap=MAX_OCCURRENCES):
    """Try long anchors first. Shorten only when the pair cannot locate a gap."""
    for width in (42, 24, 16, 12, 9, 6):
        if min(a, len(old) - b) < width:
            continue
        left, right = old[a - width : a], old[b : b + width]
        gap = unique_gap(new, left, right, b - a + 100, cap)
        if gap is None:
            continue
        if reverse and unique_gap(old, left, right, b - a + 100, cap) != (a, b):
            return None
        return gap
    return None


def edit_bounds(old, new, a, b):
    """Locate a proposed rewrite or a closed gap, never an automatic transfer."""
    if not 0 < b - a <= 600 or min(a, len(old) - b) < 6:
        return None
    width = min(24, a, len(old) - b)
    if old[a - width : b + width] in new:
        return None
    gap = bracket(old, new, a, b, reverse=True)
    if gap:
        i, j = gap
        if j - i <= 600 and new[i:j] != old[a:b]:
            return gap
    return None


def match_at(old, new, a, b, start, end):
    """Score a proposal between known boundaries for manual review."""
    left = old[max(0, a - WINDOW) : a][::-1]
    right = old[b : b + WINDOW]
    return Match(
        start,
        end,
        old[a:b] == new[start:end],
        context(left, new[max(0, start - WINDOW) : start][::-1]),
        context(right, new[end : end + WINDOW]),
        likeness(old[a:b], new[start:end]),
    )


def context_bound(fixed):
    """Build an upper bound for context() against a fixed side of a quote.

    SequenceMatcher's nonoverlapping matching blocks form a common subsequence.
    Its matched length therefore cannot exceed the longest common subsequence
    (LCS). Use the same weights as context(), and fall back to 1 near edges.
    """
    masks = {}
    for i, char in enumerate(fixed):
        masks[char] = masks.get(char, 0) | (1 << i)

    def bound(text):
        if len(fixed) != WINDOW or len(text) != WINDOW or text == fixed:
            return 1.0
        # Bit i records an increase in the LCS length at column i. Each
        # subtraction moves increases to earlier matching columns when possible.
        row = 0
        for char in text[:NEAR]:
            matches = row | masks.get(char, 0)
            row = matches & ~(matches - ((row << 1) | 1))
        short = (row & ((1 << NEAR) - 1)).bit_count()
        for char in text[NEAR:]:
            matches = row | masks.get(char, 0)
            row = matches & ~(matches - ((row << 1) | 1))
        return weighted_context(row.bit_count() / WINDOW, short / NEAR)

    return bound


def ordered_spans(new, spans, left, right):
    """Put promising locations first when there are many repeated phrases."""
    if len(spans) <= 12:
        return [(1.0, i, j) for i, j in spans]
    before, after = context_bound(left[::-1]), context_bound(right)
    ranked = []
    for i, j in spans:
        l = before(new[max(0, i - WINDOW) : i][::-1])
        r = after(new[j : j + WINDOW])
        # A perfect quote is an upper bound even for an edited candidate.
        ranked.append((weighted_score(l, r, 1.0), i, j))
    return sorted(ranked, reverse=True)


def propose(old, new, a, b, *, decision_only=False):
    """Rank spans. The reverse check only needs a winner and any close rival."""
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
    for bound, start, end in ordered_spans(new, spans, left, right):
        # Later upper bounds cannot improve. Resolve ties with the original
        # ordering and retain a small guard for floating-point comparisons.
        if decision_only and hits and hits[0].score - bound > MIN_LEAD + 1e-12:
            break
        if len(hits) == MAX_PROPOSALS and hits[-1].score > bound + 1e-12:
            break
        same = new[start:end] == quote
        sim = 1.0 if same else likeness(quote, new[start:end])
        if not same and sim < 0.48 and len(quote) >= 8:
            continue
        l = context(left[::-1], new[max(0, start - WINDOW) : start][::-1])
        r = context(right, new[end : end + WINDOW])
        hits.append(Match(start, end, same, l, r, sim))
        hits.sort(key=lambda m: (-m.score, m.start, m.end))
        del hits[MAX_PROPOSALS:]
    if not hits:
        return [], "No supported destination"
    return hits, explain(quote, hits, left, right, new)


def explain(quote, hits, left, right, new):
    first = hits[0]
    if not first.exact:
        return "Selected text changed"
    if len(hits) > 1 and first.score - hits[1].score < MIN_LEAD:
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
