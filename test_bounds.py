"""A pruned search must give the same decisions as exhaustive scoring."""

import random
import unittest
from unittest.mock import patch

import pymupdf as pdf

import anchors
from pdfmarks import TextMap


def lcs(a, b):
    # Straightforward reference for the two short windows. No bit operations.
    prev = [0] * (len(b) + 1)
    for ch in a:
        curr = [0]
        for j, c in enumerate(b):
            curr.append(prev[j] + 1 if ch == c else max(prev[j + 1], curr[j]))
        prev = curr
    return prev[-1]


def all_spans(new, spans, left, right):
    return [(1.0, i, j) for i, j in spans]


class RepeatedPhrases(unittest.TestCase):
    def test_evicted_page_can_be_checked_again(self):
        with pdf.open() as book:
            for i in range(20):
                book.new_page().insert_text((28, 50), f"original section {i}")
            mapping = TextMap(book)
            for page in [*range(20), 0, 18, 1]:
                start, end = mapping.starts[page : page + 2]
                p, boxes = mapping.geometry(start, end)
                self.assertEqual(mapping.coverage(p, boxes), (start, end))
                self.assertLessEqual(len(mapping._centers), 16)

    def test_context_ceiling(self):
        rng = random.Random(1170)
        n = anchors.WINDOW
        for alphabet in ("abcd", "1", "abc日六🌲", "0123456789abcdef"):
            for _ in range(10):
                a, b = ("".join(rng.choices(alphabet, k=n)) for _ in range(2))
                ceiling = anchors.context_bound(a)(b)
                expected = 0.6 * lcs(a, b) / n + 0.4 * lcs(a[:18], b[:18]) / 18
                self.assertAlmostEqual(expected, ceiling)
                self.assertLessEqual(anchors.context(a, b), ceiling + 1e-12)
                self.assertEqual(anchors.context_bound(a)(b[:12]), 1.0)
                self.assertEqual(anchors.context_bound(a[:12])(b), 1.0)

    def test_order_scores_and_decision(self):
        rng = random.Random(619)
        phrase = "riverbank"
        n = anchors.WINDOW
        for repeat in (1, 12, 13, 25):
            contexts = [
                "".join(rng.choices("abv d海界", k=2 * n)) for _ in range(repeat)
            ]
            blocks = [s[:n] + phrase + s[n:] for s in contexts]
            old = blocks[0]
            cases = [
                list(reversed(blocks)),
                blocks + [old],
                [old.replace(phrase, "riverbend")] + blocks[1:],
                [phrase] + blocks + [phrase],
                blocks[1:] + [old.replace(phrase, "")],
            ]
            for new in cases:
                args = (old, "".join(new), n, n + len(phrase))
                with patch.object(anchors, "ordered_spans", all_spans):
                    exhaustive, reason = anchors.propose(*args)
                self.assertEqual(anchors.propose(*args), (exhaustive, reason))
                short, decision = anchors.propose(*args, decision_only=True)
                self.assertEqual(short[:1], exhaustive[:1])
                self.assertEqual(reason, decision)

    def test_distinct_context_skips_distant_rivals(self):
        n = anchors.WINDOW
        old = "a" * n + "highlight" + "b" * n
        new = ("x" * n + "highlight" + "y" * n) * 30 + old
        with patch.object(anchors, "context", wraps=anchors.context) as calculate:
            hits, reason = anchors.propose(old, new, n, n + 9, decision_only=True)
        self.assertEqual(hits[0].start, len(new) - n - 9)
        self.assertEqual(reason, "Exact text and distinct context")
        self.assertEqual(calculate.call_count, 2)
