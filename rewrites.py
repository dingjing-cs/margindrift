"""On-demand review suggestions for sentences whose wording has changed."""

from difflib import SequenceMatcher
from itertools import pairwise


def project_words(x, y):
    """Project a boundary through matched words, preferring words inside the mark."""
    if max(len(x.text), len(y.text)) > 250_000:
        return None

    def tokens(doc):
        starts = (
            [0]
            + [
                i
                for i, g in enumerate(doc.glyphs)
                if i and g.space and doc.glyphs[i - 1] is not g
            ]
            + [len(doc.text)]
        )
        return starts, [doc.text[a:b] for a, b in pairwise(starts)]

    u, left = tokens(x)
    v, right = tokens(y)
    if max(len(left), len(right)) > 20_000:
        return None
    begins, ends = {}, {}
    for a, b, size in SequenceMatcher(None, left, right).get_matching_blocks():
        for i in range(size):
            begins[u[a + i]] = v[b + i]
            ends[u[a + i + 1]] = v[b + i + 1]

    def span(a, b):
        start = begins.get(a, ends.get(a))
        stop = ends.get(b, begins.get(b))
        if start is not None and stop is not None and 0 < stop - start <= b - a + 100:
            return start, stop

    return span


def sentences(mapping):
    # Do not join across pages. Abbreviations and headings can blur boundaries.
    for left, right in pairwise(mapping.starts):
        a = left
        for i in range(left, right):
            if (
                i + 1 == right
                or mapping.text[i] in "。！？"
                or (mapping.text[i] in ".!?" and mapping.glyphs[i + 1].space)
            ):
                yield a, i + 1
                a = i + 1


def fuzzy(quote, y, segments):
    match = SequenceMatcher(None, "", quote.casefold(), autojunk=False)
    # Both upper bounds are safe for the 0.65 cutoff and the 0.05 lead.
    scores = []
    for a, b in segments:
        match.set_seq1(y.text[a:b].casefold())
        if match.real_quick_ratio() >= 0.60 and match.quick_ratio() >= 0.60:
            scores.append((match.ratio(), (a, b)))
    scores.sort(reverse=True)
    if (
        scores
        and scores[0][0] >= 0.65
        and (len(scores) < 2 or scores[0][0] - scores[1][0] >= 0.05)
    ):
        return scores[0][1]


class SentenceSearch:
    def __init__(self, old, new):
        self.old = old
        self.new = new
        self.segments = list(sentences(new))
        self.project = project_words(old, new)

    def candidates(self, a, b):
        """Return independent leads, keeping one entry when both agree."""
        if not 32 <= b - a <= 300:
            raise ValueError("Select 32 to 300 characters to search for a rewrite.")
        sentence = fuzzy(self.old.text[a:b], self.new, self.segments)
        projected = self.project(a, b) if self.project else None
        if sentence and sentence == projected:
            yield sentence, "both"
            return
        if sentence:
            yield sentence, "sentence"
        if projected:
            yield projected, "diff"
