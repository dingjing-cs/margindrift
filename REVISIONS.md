# When is a short script enough?

For **unchanged, repeated text**, a short two-way context matcher did very well. It found 841 of 859 locations in five revision pairs and held all 859 when the corresponding pages were removed. MarginDrift preselected 766 locations and exposed another 87 as the first suggestion for review. This experiment supports using a simple script when you only need offsets in similar documents. It does not establish an advantage for the app's ranking formula.

The practical difference is what happens before a comment is carried over. Even with unchanged highlighted words, a nearby quantity can change. The review shows the two versions, allows a choice and writes checked annotations to a separate PDF.

## Automatic decisions

Each cell gives **correct / wrong / held** across the same 859 synthetic highlights. A held case produces no automatic transfer. For a deleted page the desired result is always to hold. Only the first column uses the original revision order.

| Method | Real revision | Reversed page order | Destination page removed |
| --- | ---: | ---: | ---: |
| Whole-document token diff | 755 / 0 / 104 | 15 / 4 / 840 | 0 / 1 / 858 |
| Unique exact 12-character flanks in revision | 770 / 0 / 89 | 770 / 0 / 89 | 0 / 8 / 851 |
| Variable exact flanks unique in both documents | 799 / 0 / 60 | 799 / 0 / 60 | 0 / 1 / 858 |
| Best 64-character context with a lead | 841 / 0 / 18 | 840 / 0 / 19 | 0 / 8 / 851 |
| Same 64-character rule in both directions | 841 / 0 / 18 | 840 / 0 / 19 | 0 / 0 / 859 |
| MarginDrift PDF workflow | 766 / 0 / 93 | 766 / 0 / 93 | 0 / 0 / 859 |

In the real revisions, MarginDrift held 66 for nearby numeric differences, 15 for similar passages, five for word boundaries, one for a reverse lookup and six for overlapping lines. In 87 of those cases the expected location appeared first in the review. The six remaining selections had ambiguous source geometry. Some of these holds may waste a reader's time. The evaluation checks locations only. It cannot tell whether a comment still applies.

## How the comparison works

- The same [sampling code](benchmark.py) as the [four-pair diagnostic](BENCHMARK.md) looks for repeated ASCII spans of 4–16 normalized letters. Two distant unique anchors with preserved separation label a target offset. These are proxy labels. The sample favors stable passages and excludes most large rewrites. No human highlights were collected.
- We embed each highlight in the source, then serialize and reopen it. All methods receive the same extracted span and must pass the same target rectangle checks. A proposed span must match both expected endpoints. All methods hold when the source cannot be extracted.
- The token diff uses standard-library `SequenceMatcher` over whitespace-delimited tokens with its default popular-token rule. Only spans inside an unchanged block qualify. The variable snippet tries 64, 32, 16, 8 and 4 exact characters per side, longest first, requiring uniqueness on both sides.
- The long-context rule ranks occurrences of the exact selected text by sequence similarity of the selection plus up to 64 characters on either side. It requires a score of at least 0.80 and a lead of at least 0.10. Its two-way variant accepts a match only when the same rule returns to its exact source. The script is in [revisions.py](revisions.py).
- For the order test, reverse the pages of the revision and adjust each expected offset by its original page. For deletion, keep even pages in one copy and odd pages in the other. Score a probe only on the copy missing its expected page. Reversing every page and removing half a paper are stress tests.
- For the app, write the automatic transfers in memory, reopen the resulting PDF and check each glyph span. These are checks on actual PDF annotations. The baseline scripts stop at proposed coordinates. No source papers, excerpts or annotated copies are included in this repository.

## Inputs and replication

| Paper | Local PDF filenames | Probes | Correct automatic writes |
| --- | --- | ---: | ---: |
| [Planck 2018, cosmological parameters](https://arxiv.org/abs/1807.06209) | [1807.06209v1.pdf](https://arxiv.org/pdf/1807.06209v1) / [1807.06209v4.pdf](https://arxiv.org/pdf/1807.06209v4) | 590 | 549 |
| [Gravitational multipoles](https://arxiv.org/abs/2210.05687) | [2210.05687v1.pdf](https://arxiv.org/pdf/2210.05687v1) / [2210.05687v2.pdf](https://arxiv.org/pdf/2210.05687v2) | 73 | 53 |
| [Microservice autoscaling](https://arxiv.org/abs/2202.00057) | [2202.00057v1.pdf](https://arxiv.org/pdf/2202.00057v1) / [2202.00057v2.pdf](https://arxiv.org/pdf/2202.00057v2) | 29 | 24 |
| [Static potentials and area minimizing hypersurfaces](https://arxiv.org/abs/1706.03734) | [1706.03734v1.pdf](https://arxiv.org/pdf/1706.03734v1) / [1706.03734v2.pdf](https://arxiv.org/pdf/1706.03734v2) | 30 | 23 |
| [CMS boson observation](https://arxiv.org/abs/1207.7235) | [1207.7235v1.pdf](https://arxiv.org/pdf/1207.7235v1) / [1207.7235v2.pdf](https://arxiv.org/pdf/1207.7235v2) | 137 | 117 |

Use Python 3.12.12 and PyMuPDF 1.26.5 for the recorded results. Save the PDFs locally using the filenames above, then run from the repository root.

```sh
python revisions.py /path/to/pdfs --paper 1706.03734
python revisions.py /path/to/pdfs
```

The CLI prints JSON with file hashes, per-paper counts and totals. Missing counters mean zero. Compare with [revision-results.json](revision-results.json). An extraction library change can alter the counts.

**Limitations.** One paper supplies nearly 69% of the probes. We inspected failures and added a reverse check and stricter geometry rules using these papers. Treat these as regression cases. The baseline scripts also benefit from the app's PDF mapping. The sample cannot establish behavior on unseen documents, amended highlights or user notes. The zero observed misplacements in some rows are not a safety guarantee.
