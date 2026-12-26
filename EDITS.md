# When the highlighted words change

**Matching the old quote can put a note on a different sentence.** Try the library example in the local studio. A receipt requirement vanished, but the word for receipt survives on another page. A note about the old requirement needs a decision from its reader.

We compared proposed locations with a word diff of nine pairs of real paper revisions. The highlights are simulated. Each number below describes agreement with the diff, which can itself be wrong.

## Results

Each cell is **same boundaries / different boundaries / no location**. For deletion, the diff has no destination and the desired result is usually no location. “First” includes suggestions that must be approved. “Preselected” includes only marks that would transfer by default.

| Change | Probes | Simple lookup | Fixed sides | Adaptive sides | First suggestion | Preselected |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Replace, stable context | 774 | 0 / 97 / 677 | 774 / 0 / 0 | 774 / 0 / 0 | 773 / 1 / 0 | 0 / 0 / 774 |
| Replace, other | 1,077 | 0 / 71 / 1,006 | 134 / 0 / 943 | 988 / 3 / 86 | 1,001 / 26 / 50 | 0 / 1 / 1,076 |
| Delete, stable context | 47 | 0 / 10 / 37 | 0 / 0 / 47 | 0 / 0 / 47 | 0 / 0 / 47 | 0 / 0 / 47 |
| Delete, other | 102 | 0 / 6 / 96 | 0 / 0 / 102 | 0 / 0 / 102 | 0 / 8 / 94 | 0 / 0 / 102 |
| Replace with three additional words on each side, stable context | 738 | 0 / 1 / 737 | 600 / 0 / 138 | 736 / 0 / 2 | 737 / 1 / 0 | 0 / 0 / 738 |
| Replace with three additional words on each side, other | 747 | 0 / 2 / 745 | 101 / 2 / 644 | 461 / 14 / 272 | 484 / 14 / 249 | 0 / 0 / 747 |

A short rule looking at both sides already goes a long way. Even in the second row, adding review suggestions to what adaptive sides alone can do comes with a tradeoff. The first suggestion agrees 13 more times and disagrees 23 more times. Approving everything would defeat the purpose of review.

For 134 of the 149 deletion probes, the studio can show where the surrounding text now meets. The other cases include eight with a candidate elsewhere. All 149 begin unselected. The [full counts](edit-results.json) include exclusions, wider probes across insertions and deletions, and how often any candidate matched.

### An imperfect reference

The single preselected disagreement in the second row illustrates a limitation. In [2202.00057 v1](https://arxiv.org/pdf/2202.00057v1), the source covers normalized offsets `[30159,30231)` on page 7. The word diff pairs it with `[32602,32621)` on page 7 of [v2](https://arxiv.org/pdf/2202.00057v2). The original passage survives verbatim at `[36519,36591)` on page 8 after algorithm text was added. MarginDrift chose page 8. We left the disagreement in the table. A reader would have to judge whether the note still belongs there.

## How to repeat it

Use Python 3.12 and PyMuPDF 1.26.5. Put the [five revision pairs](REVISIONS.md) and the [four earlier pairs](BENCHMARK.md) in one directory, named like `2202.00057v1.pdf`. Run from the project directory.

```sh
python edits.py /path/to/pdfs --paper 2202.00057
python edits.py /path/to/pdfs
```

1. [edits.py](edits.py) tokenizes the normalized extracted text at word starts and uses Python's `difflib.SequenceMatcher` with default settings. Keep changes of at most 14 words and 90 normalized characters on either side of the diff, with two unchanged words before and after, at least 50 characters from document ends. Skip equivalent normalized strings.
2. The stable subset requires at least six unchanged words on each side. Both outer slices, 12 to 42 characters from the change, must be identical and unique in each document. This strongly favors the fixed rule. The other subset includes shorter runs and repeated context. The wide probes add three words at each end where available and retain the original classification.
3. Skip unreadable source or nonempty target spans. Write highlights to an in-memory copy of the old PDF, reopen it and check that the extracted span matches the intended probe. Run the normal review planner. Compare its proposed normalized ranges to the token boundaries. For the separate [output PDF experiment](COMPARISON.md) we also inspect the written marks.
4. **Simple** uses a unique exact occurrence or a two-way 64-character context check, as in the output experiment. **Fixed** requires each adjacent 42-character slice to occur once in the revision. **Adaptive** uses the project's paired search at widths 42, 24, 16, 12, 9 and 6, with no reverse check or occurrence cutoff. Both side-based rules require a nonempty interval at most 100 characters longer than the old selection. Each baseline also checks PDF geometry.

We inspected failures while building this feature. Wide probes overlap other probes, and changes from the same paper are correlated. Token boundaries depend on extraction order, especially in equations and tables. A comment about a word could apply to a longer replacement or to nothing at all. These counts cannot tell us how often real readers would approve a move, catch a mistake, or save time.
