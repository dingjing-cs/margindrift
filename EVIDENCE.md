# A sentence interrupted by a page number

A sentence on page 7 of [1905.07562v1](https://arxiv.org/pdf/1905.07562v1) continues onto page 8 of [v2](https://arxiv.org/pdf/1905.07562v2). The text extracted from page 7 ends in a standalone **7**. A search for the original 142 normalized characters misses the sentence.

MarginDrift 0.9 proposes 116 characters on the first page and 26 on the second. It shows both page excerpts and explicitly names the skipped digit. After approval, two PDF annotations cover the text. Only the first carries a comment. To see a similar case without downloading a paper, run `python margindrift.py demo --page-break page-turn` and open the new `page-turn/review.html`.

For inspection, the zero-based half-open offsets in [TextMap](pdfmarks.py) with PyMuPDF 1.26.5 were `[17977,18119)` in v1 and `[18440,18556)`, `[18557,18583)` in v2. The omitted character is at 18556. A reader still needs to check the sentence. A number at the bottom of a page could be meaningful.

## Where did the selection come from?

[QASPER](https://arxiv.org/abs/2105.03011) by Dasigi et al. (2021) contains evidence that people identified while answering questions about papers. We used the test split's `highlighted_evidence` field and **generated** the original PDF markup. The selections are human, the rectangles and comments are synthetic. No one was asked to judge an annotation transfer. The [dataset card](https://huggingface.co/datasets/allenai/qasper) lists [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). No dataset or paper content is bundled.

We screened papers with many distinct passages and chose five available revision pairs. This convenience sample favors long quotations, and most were unchanged between versions. The cross-page case above informed the implementation, so this is a regression check.

| Paper | Compared versions | Distinct candidate strings | Located once in v1 |
| --- | --- | ---: | ---: |
| [1610.03807](https://arxiv.org/abs/1610.03807) | 1 → 2 | 14 | 0 |
| [1803.08419](https://arxiv.org/abs/1803.08419) | 1 → 2 | 16 | 12 |
| [1810.02268](https://arxiv.org/abs/1810.02268) | 1 → 3 | 15 | 12 |
| [1905.07562](https://arxiv.org/abs/1905.07562) | 1 → 2 | 16 | 8 |
| [2003.07459](https://arxiv.org/abs/2003.07459) | 1 → 2 | 15 | 14 |
| **Total** | | **76** | **46** |

Normalize Unicode with NFKC, remove whitespace, deduplicate within each paper and filter short strings and common placeholders as specified in [evidence.py](evidence.py). Of the 30 candidates we could not anchor in v1, seven appeared in the revision, six contained other placeholders, six matched only after dropping punctuation or digits, and eleven remained unaccounted for. We made no source marks for these 30. Of the 46 usable marks, 41 spanned multiple lines.

## What did a simple script do?

[The baseline](compare_outputs.py) shares extraction and geometry checks. It uses a unique exact hit or a reciprocal context match among exact hits. It cannot place one mark on two pages. [Independent readers](verify_marks.py) reopened each output, read the annotation coordinates with pypdf and reconstructed the covered characters with PDFium. We compared normalized text and page number against unique matches in the revised text. For the split, we checked both pages, the boundary and a digest of the reassembled text.

| Forward run | Logical notes written | Same text on expected page | Two-page reconstruction |
| --- | ---: | ---: | ---: |
| Simple script | 45 | 45 | 0 |
| MarginDrift preselected | 42 | 42 | 0 |
| MarginDrift selecting every first proposal for testing | 46 | 45 | 1 |

The other three holds were two word-boundary warnings and one nearby number change. The last run wrote 47 highlight objects. It deliberately bypassed human judgment to exercise output geometry. Never interpret this as a recommendation to accept every proposal.

Running backwards gave 52 usable source marks, 45 unique exact destinations, 42 preselected, seven awaiting review and three unresolved. Four of the 49 first proposals had changed text, so the exact-text check cannot tell if they are appropriate. These data show how rarely a simple match failed here. They cannot establish a general advantage, reader acceptance or time saved.

## Reproduce locally

1. Save the [QASPER v0.3 test archive](https://qasper-dataset.s3.us-west-2.amazonaws.com/qasper-test-and-evaluator-v0.3.tgz) as `qasper-test.tgz` in a separate directory. The script checks the archive hash and reads a single JSON member in memory.
2. Save the ten PDFs listed above in that directory with versioned names such as `1905.07562v1.pdf` and `1905.07562v2.pdf`. Use the versioned arXiv PDF links, including the version number. Keep the inputs local.
3. From the project directory with Python 3.12, run

```sh
python -m pip install PyMuPDF==1.26.5 pypdf==7.4.2 pypdfium2==5.16.1
python evidence.py /path/to/inputs
```

The script prints only counts and identifiers. We got the same counts with PyMuPDF 1.27.2.3. The two additional readers are only needed for the experiment.
