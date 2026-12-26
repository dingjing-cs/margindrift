# Can another reader find the same characters?

If the only edit is adding a cover, add it to a copy of the marked PDF. We did that with one PyMuPDF page insertion. It kept **31 of 31** text marks in the eight files below. No matching was necessary.

MarginDrift takes a harder route when you only have a separately supplied revision. To check its input and output handling, we took PDFs containing existing annotations, removed all annotations from the destination pages and prefixed a blank page. All page content stayed in place. This gives each original mark a known destination one page later.

## Result

The test script selects the first proposal for every mark with a proposal, including those awaiting review. This is a diagnostic. A person should check those decisions in the actual app.

| Fixture | Source marks | Ready | Check | No proposal | Same coverage after writing |
| --- | ---: | ---: | ---: | ---: | ---: |
| caret | 4 | 2 | 1 | 1 | 3 |
| hotos17 | 9 | 8 | 0 | 1 | 8 |
| issue13 | 1 | 0 | 1 | 0 | 1 |
| issue132 | 2 | 0 | 2 | 0 | 2 |
| issue46 | 2 | 2 | 0 | 0 | 2 |
| issue9 | 1 | 0 | 1 | 0 | 1 |
| pr24 | 3 | 1 | 2 | 0 | 3 |
| word2column | 9 | 8 | 1 | 0 | 9 |
| **Total** | **31** | **21** | **8** | **2** | **29** |

The holds without a proposal were a grouped annotation and a one-character mark with too many occurrences. All written marks had the expected type, page, author and plain comment. These are [software test fixtures](https://github.com/0xabu/pdfannots/tree/0c555d801b4ad43b28eb6c212a9b162d6231350a/tests), including examples from bug reports. We used all eight of the seventeen PDFs containing at least one highlight, underline, strikeout or squiggly underline.

Two failures informed the implementation.

- [Issue 132](https://github.com/0xabu/pdfannots/issues/132) contains one referenced and one inline highlight. Iterating over annotations raised an error in our original reader. The inline dictionary now receives its own object number in memory. No input is saved in place.
- Three highlights in hotos17 lost the printed hyphen at a line break. PDFium reported a missing character at the end of each line. The text index now retains that rectangle separately. It is included only when the selection crosses the join.

## How the check works

[verify_marks.py](verify_marks.py) reads annotation dictionaries with pypdf and obtains character boxes with PDFium. For every quad it collects page-local character indices and character codes whose box centers fall within the quad's axis-aligned bounds. Whitespace and characters without a code are left out. The original and output sets must be equal and nonempty. Marks are paired in page order, which the writer preserves on these fixtures.

This check can catch a bug shared by the app's own reader and writer. The documents were examined during development. The check assumes identical page contents and unchanged character order, and uses a bounding box approximation for tilted quads. It does not measure visual fidelity, handling of changed wording, the accuracy of a real reader's decisions or the prevalence of particular errors. See [revision tests](REVISIONS.md) and [edited passages](EDITS.md) for different questions.

## Reproduce offline

Download [the pinned source ZIP](https://github.com/0xabu/pdfannots/archive/0c555d801b4ad43b28eb6c212a9b162d6231350a.zip) and unpack it outside this project. Only the eight fixture PDFs are read. The script verifies their checksums and does not run any third-party repository code. Keep the PDFs local.

In a disposable Python 3.12 environment, install the project requirements, then add two optional readers. Run from the MarginDrift folder.

```sh
python -m pip install pypdf==7.4.2 pypdfium2==5.16.1
python verify_marks.py /path/to/pdfannots/tests
```

We obtained these totals with both PyMuPDF 1.26.5 and 1.27.2.3. No network is needed after setup. Only file names and counts are printed.
