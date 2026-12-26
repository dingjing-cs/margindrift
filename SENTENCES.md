# When the highlighted sentence itself changes

A short script gets most of the way. On the first set, the two scripts together contained the right answer for **72 of 103** changed sentences. Adding the regular review options brought that to **76**. On a second, smaller set both totals were **21 of 26**. Choosing the right answer among alternatives still takes work. We did not measure readers or time saved.

The studio makes these scripts available as **Find a rewritten sentence**. It does not preselect their answers. Try **Rewritten sentence** on the start screen. In the fictional ferry notice, a good location match carries an obsolete travel reminder to the new pier. Check the wording before accepting.

## What did each method do?

Each cell gives **exact range / partial overlap / elsewhere / no suggestion**, in that order. A longer passage containing the whole reference still counts as partial. A subjectively reasonable alternative can fail this strict location test.

| One answer per mark | First set (test) | Second set (dev) |
| --- | --- | --- |
| Unique unchanged selection | 0 / 0 / 0 / 103 | 0 / 0 / 0 / 26 |
| Gap between two unchanged, unique 42-character flanks | 5 / 3 / 0 / 95 | 2 / 0 / 0 / 24 |
| Full-document word alignment | 33 / 5 / 1 / 64 | 13 / 0 / 0 / 13 |
| Similar sentence | 59 / 8 / 2 / 34 | 17 / 3 / 0 / 6 |
| Regular first option, even if unchecked | 19 / 5 / 0 / 79 | 5 / 0 / 0 / 21 |
| Regular preselection | 0 / 0 / 0 / 103 | 0 / 0 / 0 / 26 |
| Word alignment first, sentence if missing¹ | 68 / 8 / 3 / 24 | 21 / 1 / 0 / 4 |
| Sentence first, alignment if missing¹ | 67 / 10 / 2 / 24 | 19 / 3 / 0 / 4 |

¹ These two orderings are retrospective diagnostics. Neither has been selected on a separate trial. The sample deliberately excludes sentences with unchanged text. For those, see the [five-paper comparison](COMPARISON.md).

| If a reader inspects all available choices | Test | Dev |
| --- | ---: | ---: |
| Correct location among the regular options | 19 | 5 |
| Correct location among the two scripts alone | 72 | 21 |
| Correct location among regular and additional options | 76 | 21 |
| Only wrong options available after both searches | 5 | 1 |
| No options after both searches | 22 | 4 |

On test, 65 marks gained 71 distinct extra options. Of these options, 57 were exact, 11 overlapped and 3 were elsewhere. On dev, 17 marks gained 19 options, 16 exact and 3 overlapping. Duplicates of regular ranges are excluded from these counts. **An additional option is not always a better option.** Even if you could always spot the correct answer, 27 of 103 and 5 of 26 still needed another approach.

## Sources and selection

We used the sentence alignment data from [Jiang et al., arXivEdits](https://arxiv.org/abs/2210.15067) and historical v1 and v2 PDFs from arXiv. The corpus supplies aligned sentences. We created the highlights. No reader comments or judgments of whether a note should survive were collected. The corpus labels need not match the PDF text or a reader's preferred range.

We first compared scripts with the [0.15.0 review engine](https://github.com/dingjing-cs/margindrift/commit/97b884599fe9c1bc5d890ed52fc63e40fd10f9a5) on the corpus test split. We then put both scripts behind the manual search button and repeated the check on a different group from the dev split, keeping the rules fixed. This is an exploratory study. The splits are named after the source files. We selected documents with many changes, so neither is a random sample of research papers.

1. Keep modern numeric IDs with exactly versions 1 and 2 in the license map. Take the union of the two manual alignment lists. Require a one-to-one pair in the alignment table. Keep different strings with 32–330 NFKC characters excluding whitespace, and no left square bracket on either side.
2. Rank papers by descending candidate count, then by ID. Use ten per split, with no substitutions. Test had 136 candidates, dev 41.
3. Locate each side uniquely in its PDF. Check printed spelling, then try joining line-end hyphenations. Require single-page rectangles that recover precisely the same range. Both printed spellings worked in 75 and 20 cases. Allowing joins gave 103 and 26. On test, 25 source sides and 22 destination sides had no unique match. On dev, 11 and 13 respectively. Exclusions overlap. This favors clean selectable text. All retained source ranges fit the 32–300 character studio limit.
4. Insert the source marks and recover them through the application. The matching methods see the source selection and PDF text. Only the evaluator sees target offsets. All methods share the same extracted text and geometry checks.
5. Compare normalized character offsets in the revised document. Also read PDF highlight quadrilaterals with pypdf and compare the PDFium character centers they cover with a separately marked reference. Script destinations use the study writer. For the regular first option and **all 71 and 19 additional options** use the application's actual exporter, including mistaken locations. Every extra exported mark covered its preview range. Only 57 and 16 matched the reference. This independent readback checks serialization. Reference placement still shares the application's text mapping.

## How the short scripts work

See [rewrites.py](rewrites.py). One script splits at sentence punctuation and page ends. It case-folds the normalized characters, compares them with Python's SequenceMatcher and requires a score of at least 0.65 and a lead of at least 0.05. Headers, decimals, abbreviations and equations can distort these boundaries.

The other script aligns tokens separated by inferred spaces, then projects each highlight boundary through a matching block. It prefers a matched token inside the highlight. Projected ranges may grow by at most 100 characters. For long documents the studio skips this alignment above 250,000 normalized characters or 20,000 tokens per document. It still tries sentence similarity. Neither script assesses meaning.

## Reproduce from a checkout

Save the raw [test](https://github.com/chaojiang06/arXivEdits/blob/main/data/sentence_alignment/test.json) and [dev](https://github.com/chaojiang06/arXivEdits/blob/main/data/sentence_alignment/dev.json) JSON files as `evidence/arxiv-edits-test.json` and `evidence/arxiv-edits-dev.json`. The script checks their SHA-256 digests. Under `evidence/manual-revision/`, put each paper's two PDFs, named like [1905.10709v1.pdf](https://arxiv.org/pdf/1905.10709v1) and [1905.10709v2.pdf](https://arxiv.org/pdf/1905.10709v2). Use version-specific copies from the original source and observe its access terms. No dataset or papers are bundled. The script makes no network requests.

| Split | IDs in rank order (eligible marks in parentheses) |
| --- | --- |
| test | 1905.10709 (31), 1204.5014 (17), 1512.04769 (10), 0806.0232 (9), 1810.12813 (9), 0812.2456 (8), 1709.00081 (4), 0712.0384 (7), 1206.2567 (4), 1301.2079 (4) |
| dev | 1305.3884 (3), 1606.06490 (8), 1803.01639 (6), 1211.1680 (2), 0911.3954 (2), 1512.03064 (2), 1106.0179 (1), 1106.4223 (1), 1310.5834 (1), 1403.5466 (0) |

```sh
python -m pip install -r requirements.txt PyMuPDF==1.26.5 pypdf==7.4.2 pypdfium2==5.16.1
python alignment_study.py evidence --split test > test-results.json
python alignment_study.py evidence --split dev > dev-results.json
```

The [study script](alignment_study.py) outputs counts plus sentence IDs and offsets. A missing count means zero. With Python on Windows, PyMuPDF 1.26.5 and 1.27.2.3 gave the same per-mark results. To calculate the two-script union and both fallback orders from either file, run the following in Python.

```python
import json
from collections import Counter
from alignment_study import grade

with open("test-results.json", encoding="utf-8-sig") as f:
    papers = json.load(f)["papers"]
rows = [r for paper in papers.values() for r in paper["details"].values()]
print(sum(r["ref"] in (r["diff"], r["fuzzy"]) for r in rows))
for first, second in [("diff", "fuzzy"), ("fuzzy", "diff")]:
    print(first, Counter(grade(r[first] or r[second], tuple(r["ref"])) for r in rows))
```
