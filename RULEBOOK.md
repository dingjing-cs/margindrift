# When a repeated word moves to another page

A [reader working with technical specifications](https://forums.zotero.org/discussion/103439/migration-of-annotations-to-new-pdf-file-version) described the problem of keeping annotations across revisions. A useful challenge is a very short highlight inside a numbered clause. Can you find the right occurrence? Is the old comment still useful?

For a single family of documents with reliable numbering, **try a script that finds a unique match inside the same numbered clause first**. In one of these tests it recovered 253 of 254 short actions. MarginDrift preselected 229. Matching the right words still leaves the second question open.

## What a reader can catch

- **The location is right and the surrounding instruction changed.** In the 2022 to 2023 comparison, 2k6 on page 3 changed from *must not* to *should not*. The three words right after it stayed put. Version 0.12 preselected that highlight. Version 0.13 holds it for review and shows the wording change. In the three comparisons, six such changes occurred, counting repeats. Three were already held for other reasons. All six now start unchecked.
- **The highest ranked location is wrong.** For the word *must* in B2c in the same comparison, the first candidate points to A4b1 on page 12. The second points to B2c on page 14. Neither is preselected. Look at the nearby printed numbers, then check the text. Across the five incorrect first proposals in the tables below, the reference location was second or third.
- **The number itself can mislead.** In the 2024 to 2025 comparison, an expanded selection for E2c4 starts close enough to the number to show it. The correct one-word selection starts farther away and has no label. A rule that blindly accepted the only candidate carrying that number would include extra words. Numbers on screen never promote or approve a location.

These are historical PDFs from the [World Cube Association archive](https://www.worldcubeassociation.org/regulations/history). They serve as layout and editing examples. The project has no affiliation with the publisher.

## Results for 0.13

Each cell counts **equal / different / held**. Equal means the saved annotation covers the same non-space character centers on the same physical PDF page as the reference. Different means a mark was written elsewhere or covered different text. Held means no mark was written. The last column deliberately accepts every first proposal, even if marked for review.

**Highlight the three words after the modal expression**

| Editions | Cases | Reciprocal | Word diff | Within clause | Preselected | Force first |
| --- | ---: | --- | --- | --- | --- | --- |
| 2024 → 2025 | 254 | 238 / 0 / 16 | 177 / 0 / 77 | 253 / 0 / 1 | 229 / 0 / 25 | 254 / 0 / 0 |
| 2022 → 2023 | 240 | 229 / 0 / 11 | 240 / 0 / 0 | 238 / 0 / 2 | 226 / 0 / 14 | 240 / 0 / 0 |
| 2017 → 2025 | 152 | 135 / 0 / 17 | 151 / 0 / 1 | 152 / 0 / 0 | 118 / 0 / 34 | 149 / 3 / 0 |

**Highlight the modal expression itself, including an optional negation**

| Editions | Cases | Reciprocal | Word diff | Within clause | Preselected | Force first |
| --- | ---: | --- | --- | --- | --- | --- |
| 2024 → 2025 | 254 | 221 / 0 / 33 | 176 / 1 / 77 | 219 / 0 / 35 | 226 / 0 / 28 | 254 / 0 / 0 |
| 2022 → 2023 | 240 | 218 / 0 / 22 | 239 / 0 / 1 | 213 / 0 / 27 | 225 / 0 / 15 | 239 / 1 / 0 |
| 2017 → 2025 | 152 | 113 / 0 / 39 | 148 / 0 / 4 | 129 / 0 / 23 | 120 / 0 / 32 | 151 / 1 / 0 |

The whole-document diff works particularly well on the 2022 to 2023 pair. In 2024 to 2025 it sometimes loses the sequence entirely. For example, it placed the modal for A2d1+ on page 13 instead of page 25.

## Sample and limits

| Editions | Source labels with eligible wording | No corresponding wording | Different three words | Paired | Different page | Changed modal |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 2024 → 2025 | 279 | 17 | 8 | 254 | 247 | 2 |
| 2022 → 2023 | 252 | 4 | 8 | 240 | 129 | 1 |
| 2017 → 2025 | 223 | 44 | 27 | 152 | 148 | 3 |

1. Take unique clause and guideline identifiers at line starts. Use only the part on the starting page, with fixed page margins for these editions. Find the first lowercase *must*, *may* or *should* optionally followed by *not*, then three alphabetic tokens. Whitespace separates tokens. Punctuation attached to a token can exclude it.
2. Require the same label and three following tokens in both editions. Check that all four selections survive a round trip between text and coordinates. Generate separate source highlights for the action and the modal. Use the corresponding span in the revision as a mechanical reference, even if the modal changed.
3. Compare a unique exact match with a two-way context fallback ([simple_match](compare_outputs.py)), a single [token diff](revisions.py) and a unique exact match confined to the corresponding clause. The third method gets the same clause boundaries used to define the reference, an advantage on this sample. All methods share the PDF text layer and placement checks.
4. Write each set of decisions to a PDF in memory. Read annotation quadrilaterals using pypdf. Compare covered character indices using PDFium centers cached from the unannotated destination. Only the mark readback is independent of the writer. Source generation and reference placement share its coordinate conversion.

These are **simulated selections**. Stable labels and unchanged nearby words are part of the selection rule. Renumbered, missing and extensively rewritten material is underrepresented. The comparisons share wording, and two use the same revision. The review cues were developed after inspecting examples here. These results cannot estimate correctness on other documents, reader intent or time saved. See also [the paper experiment](EVIDENCE.md).

## Reproduce from a checkout

Download the original English combined rules and guidelines to a local directory. Save them as [2017-06-19.pdf](https://www.worldcubeassociation.org/regulations/history/official/2017-06-19/wca-regulations-and-guidelines.pdf), [2022-06-01.pdf](https://www.worldcubeassociation.org/regulations/history/official/2022-06-01/wca-regulations-and-guidelines.pdf), [2023-08-01.pdf](https://www.worldcubeassociation.org/regulations/history/official/2023-08-01/wca-regulations-and-guidelines.pdf), [2024-01-01.pdf](https://www.worldcubeassociation.org/regulations/history/official/2024-01-01/wca-regulations-and-guidelines.pdf) and [2025-01-01.pdf](https://www.worldcubeassociation.org/regulations/history/official/2025-01-01/wca-regulations-and-guidelines.pdf). The [script](rulebook.py) checks SHA-256 values. Each command needs only its two files.

```sh
python -m pip install -r requirements.txt PyMuPDF==1.26.5 pypdf==7.4.2 pypdfium2==5.16.1
python rulebook.py ./editions 0
python rulebook.py ./editions 1 --details > comparison.json
python rulebook.py ./editions 2
```

Indices 0, 1 and 2 follow table order. Standard output contains JSON. With `--details`, the second element holds each label, the candidate and reference spans in normalized text, page numbers, review status and readback results. Look at `modal.B2c` and `action.2k6` in the second comparison. No PDF is modified or uploaded.
