# What did the output PDFs actually highlight?

**For unchanged passages, the simple matching rule placed the most exact highlights.** We reopened outputs from three workflows on five pairs of [real paper revisions](REVISIONS.md#inputs-and-replication). The highlights and comment IDs are synthetic. This test measures where a mark landed. It cannot determine whether its comment is still relevant.

## Results

Each row accounts for every input highlight in its group. Only the original page order was used.

| Input | Workflow | Exact | Target plus extra text | Partial overlap | Elsewhere | Absent |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 859 repeated short spans | Simple rule | 841 | 0 | 0 | 0 | 18 |
| | MarginDrift, ready only | 766 | 0 | 0 | 0 | 93 |
| | pdf-annotations-transfer | 227 | 263 | 0 | 346 | 23 |
| 354 unique longer spans | Simple rule | 336 | 0 | 0 | 0 | 18 |
| | MarginDrift, ready only | 259 | 0 | 0 | 0 | 95 |
| | pdf-annotations-transfer | 116 | 198 | 1 | 1 | 38 |

- The **simple rule** accepts a unique normalized occurrence in each file. Otherwise it requires the [64-character two-way context match](REVISIONS.md#how-the-comparison-works). It shares our PDF extraction, coordinate checks and annotation writer. The small part is the matching policy. This baseline gets the ideal case for a unique lookup because the long probes were chosen for uniqueness.
- **MarginDrift** writes preselected matches only. It leaves other notes for review, including exact matches near a change in quantity. The extra holds are work for a reader. We did not time that work.
- [**pdf-annotations-transfer**](https://github.com/maforn/pdf-annotations-transfer/tree/e45f454b9ae01a200ecdb03abc631b3fc9f3d240) used its default exact and fuzzy settings. It covered the entire intended phrase in 314 of 354 longer probes, including 198 with extra text. Of these 198, 15 had just one or two extra characters. Of the 263 short probes with extra text, 110 covered separated ranges. Among the 346 short probes placed elsewhere, 345 landed on a different page. The tool adds information to fuzzy comments. We retained those marks in scoring. We did not compare its support for reply notes.

Read the [per-paper counts](comparison-results.json). One paper contributes 805 of 1,213 probes. The two groups were designed to exercise specific conditions and should not be pooled to predict everyday accuracy.

## Measurement

The short probes are the same 4–16 normalized letters as the [earlier experiment](REVISIONS.md). Two distant pieces of matching text locate the reference position. The longer ones have 40–72 normalized characters, at least six word starts and one occurrence in each version. We take at most one per 1,600-character bucket. There are 99 multiline short selections and 212 multiline long selections in the sources. Word ordering and hyphenation reflect PyMuPDF extraction.

The [generator and scorer](compare_outputs.py) attach a unique comment ID to each highlight. After reopening an output, we identify each mark by its ID and collect normalized non-space characters whose centers lie in any of its quadrilaterals. An exact result covers precisely the target set. Extra coverage contains the whole set plus other characters. Partial overlap misses some target characters. Elsewhere has no overlap. Absent means no mark was written for that ID. Missing or duplicate IDs on returned marks and changed pagination stop scoring. This test does not inspect appearance, colors or reading experience.

These are development fixtures. Source rectangles and reference positions use MarginDrift's text mapping, which favors tools sharing that representation. Geometry can be ambiguous, including stacked mathematics. More than one nearby occurrence can be meaningful to a real reader. The score does not extrapolate to rewritten passages, scans, non-English documents or different annotation software.

## Repeat the comparison

Use the [five input pairs](REVISIONS.md#inputs-and-replication) and the environment in [comparison-results.json](comparison-results.json). Run from the MarginDrift folder. The build step needs a new scratch folder. Keep it outside the repository.

```sh
python compare_outputs.py build /path/to/pdfs /path/to/scratch
python compare_outputs.py ready /path/to/pdfs /path/to/scratch
python compare_outputs.py simple /path/to/pdfs /path/to/scratch
```

The third-party tool is optional and is not bundled or run by MarginDrift. For the external row, review the pinned project first and prepare its dependencies in a separate environment. Run its CLI once per paper using the marked input, the original revised PDF and an unused output path. For example with the gravitational multipoles pair, use the following arguments.

```sh
python /path/to/pdf-annotations-transfer/main.py /path/to/scratch/marked/2210.05687.pdf /path/to/pdfs/2210.05687v2.pdf /path/to/scratch/external/2210.05687.pdf
```

Repeat for each paper ID with its corresponding revision. Then return to the MarginDrift environment.

```sh
python compare_outputs.py external /path/to/pdfs /path/to/scratch
```

Only scripts and summary counts are included here. Keep the papers, marked copies and transfer logs local.
