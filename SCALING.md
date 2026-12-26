# A 200-page stress test

What happens if the same phrase appears on every page? Run the two workloads from a checkout with the dependencies installed.

```sh
python scaling.py
python scaling.py --unique
```

The script generates both PDFs in a temporary directory, plans moves in text mode, exports the default choices and checks each exported page against its known origin. No corpus download is needed. To compare the previous engine, put a copy of `scaling.py` in a separate [0.11.0 checkout](https://github.com/dingjing-cs/margindrift/tree/51c13d29257ea0367ac13045508c67ab812db469) and use the same Python environment. Compare the JSON response and annotation geometry digests printed by the two runs. Full PDF bytes can vary with save-time document IDs.

## Local measurements

Medians of three runs per cell on one Windows machine, CPython 3.12.12 and PyMuPDF 1.26.5. Each cell shows **seconds / peak process working set in MiB**. Times cover the studio's processing function in a fresh interpreter per stage. Export includes rebuilding the plan and checking the saved copy. The clock excludes PDF generation, Python startup, HTTP transfer, browser layout and the benchmark's subsequent checks. Other processes shared this machine.

| Input | Operation | 0.11.0 | 0.12.0 |
| --- | --- | ---: | ---: |
| Repeated labels | Compare | 63.76 / 565.7 | 20.95 / 369.1 |
| Repeated labels | Export | 63.73 / 565.2 | 20.36 / 369.3 |
| Labels with unique IDs | Compare | 4.40 / 568.5 | 4.17 / 371.1 |
| Labels with unique IDs | Export | 5.11 / 568.8 | 5.23 / 370.7 |

The repeated-label case benefits most from skipping comparisons. With unique IDs, elapsed time varied in both directions, including a slightly slower median export. Neither example estimates the speed or accuracy on real revisions.

## Inputs and checks

Each page contains five text blocks built from a fixed word list and seeded random draws. One label is inserted per block. The source marks every second block, giving 500 highlights. The revision moves the first 66 pages to the end and updates the page numbers. In one run the same five labels recur on each page. In the other each label has its own block ID. Incidental matches are possible. The generated lines include partial words.

Both versions produced byte-identical text plans for the same inputs. All 500 repeated-label highlights and 499 of the distinct ones were preselected. One distinct item was held for review. The compared exports agreed on page, comment and vertices for every written annotation. The test does not cover OCR, image-heavy scans, page rendering costs, thousands of annotations or semantic changes. For tests using real revisions, read [the evidence study](EVIDENCE.md).

## What a long review feels like

In a separate loopback test we sent the repeated-label PDFs over local HTTP with each request. These timings include process startup and transfer, excluding the browser. We requested two page crops for each of notes 371, 1 and 500. The median response time was 0.93 seconds. For each note we also searched the revised page for its label twice, once using a full plan rebuild and once focusing on that source annotation. Median latency was 19.77 and 4.20 seconds respectively. The returned locations, quotes and manual choices agreed for each pair.

The focused search runs when page excerpts are enabled for a queue over 60 annotations. Both documents are still read. Only the selected note is scored, so this search cannot decide which other notes to include. Restoring a manual location and exporting the entire queue both rerun the full analysis. In one run they took 23.28 and 21.20 seconds. Replacing the last suggestion with a manual selection of the same words yielded the same 500 annotation placements as the text-mode export.

## Why it helps

Each possible match compares nearby text in both directions. The matching blocks returned by Python's `SequenceMatcher` form a common subsequence. Its length cannot exceed the longest common subsequence of the same strings. For many candidates we compute that bound with integer bit operations, keeping the original near and far weights. If a passage cannot enter the top four even under this optimistic score, we can skip the full comparison. Short page-edge contexts use a conservative upper bound. Ties still go through normal scoring. The reverse check only needs to establish a winner and whether any rival could prevent approval.

Per-character records also use slots, and the vertical position index now keeps at most 16 pages per document. Both full text maps still live in memory. The browser can request page excerpts separately for long queues. That path reads the supplied PDF pair again and extracts just the requested pages. It never supplies geometry to the export path.
