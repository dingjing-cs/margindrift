# What can a short script already do?

This is a locator stress test on four pairs of real paper versions. The highlighted words, surrounding edits and removals are simulated. The labels come from a deterministic alignment heuristic and have not been adjudicated by human readers. It is deliberately focused on repeated words. It cannot estimate how often real readers highlight them.

## Results

Each cell is **correct / wrong / held** out of the same 141 probes per scenario. For the deletion scenario the desired behavior is to hold every probe. There is no correct destination. Only the first scenario uses the unmodified revisions.

| Locator | Stable passage | Nearby edits | Original paragraph removed |
| --- | ---: | ---: | ---: |
| Same text nearest the original relative position | 84 / 57 / 0 | 85 / 56 / 0 | 0 / 134 / 7 |
| Require unique exact text with 12 characters each side | 103 / 0 / 38 | 0 / 4 / 137 | 0 / 4 / 137 |
| Best 22-character flanks with a minimum similarity of 0.80 | 137 / 4 / 0 | 17 / 28 / 96 | 0 / 24 / 117 |
| MarginDrift text ranker | 103 / 0 / 38 | 42 / 0 / 99 | 0 / 0 / 141 |

A short fixed-context script tied the ranker on stable text. The broader similarity baseline recovered more stable cases at the cost of four wrong automatic assignments. With edits on both sides of a word, the ranker chose fewer incorrect locations on these examples. Held cases still cost review time.

The PDF path separately embedded a highlight at each original span, serialized and reopened the source, extracted the markup, and checked each suggested automatic destination on the **unmodified revision**. This includes geometry and word-boundary checks absent from the text experiment. The result was **102 correct, 0 wrong, 39 held**. It is a plan-level check. The unit suite exercises writing the destination PDF and verifying resulting marks on generated fixtures.

| Paper and local PDF filenames | Probes | Correct automatic suggestions | Held |
| --- | ---: | ---: | ---: |
| [Attention Is All You Need](https://arxiv.org/abs/1706.03762) · [1706.03762v1.pdf](https://arxiv.org/pdf/1706.03762v1) and [1706.03762v7.pdf](https://arxiv.org/pdf/1706.03762v7) | 39 | 30 | 9 |
| [Retrieval-Augmented Generation](https://arxiv.org/abs/2005.11401) · [2005.11401v1.pdf](https://arxiv.org/pdf/2005.11401v1) and [2005.11401v4.pdf](https://arxiv.org/pdf/2005.11401v4) | 53 | 33 | 20 |
| [Lost in the Middle](https://arxiv.org/abs/2307.03172) · [2307.03172v1.pdf](https://arxiv.org/pdf/2307.03172v1) and [2307.03172v3.pdf](https://arxiv.org/pdf/2307.03172v3) | 18 | 14 | 4 |
| [LoRA](https://arxiv.org/abs/2106.09685) · [2106.09685v1.pdf](https://arxiv.org/pdf/2106.09685v1) and [2106.09685v2.pdf](https://arxiv.org/pdf/2106.09685v2) | 31 | 25 | 6 |

## Reproduce

Save the eight PDFs under the filenames above in a local directory. They are not redistributed. Run from the project root in the environment described in the README.

```sh
python benchmark.py /path/to/pdfs
```

Tested with Python 3.12.12 and PyMuPDF 1.26.5. Compare input digests and counts with [benchmark-results.json](benchmark-results.json). Text extraction can vary by library release. Missing counters mean zero.

## Sampling and controls

- Use normalized character offsets. Take at most one eligible 4–16 letter ASCII word per 460-character source bucket, with 2–60 occurrences as a substring in the destination and valid single-page geometry.
- Require two unique 26-character flanks at distances 80–106 characters from the selected text. The two flanks must retain the same separation, and the same selection must occur at the expected offset in the revision. That offset serves as a proxy label. The ranker looks at at most 66 adjacent characters per side. It does not use the distant flanks.
- For nearby edits replace the eight characters on either side with a fixed eight-character marker. For deletion remove the selected span plus 110 characters on either side. These two string perturbations isolate behavior. They do not simulate PDF rendering or all editorial changes.
- The text ranker uses a weighted combination of short- and long-range sequence similarity and candidate text agreement. An exact hit with weak or competing context is withheld. The PDF path can reject additional cases when geometry, whitespace or negation changes.
- These papers also informed early exploration. They are development examples, not an independent test set. Filtering for stable flanks favors unchanged content, even where the word is repeated. Nearby edits are deliberately hard for exact-context rules. Zero observed errors does not guarantee zero errors on a new document. Review uncertain placements and retain the original PDF.
