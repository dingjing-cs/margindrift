# MarginDrift

**Carry your highlights to a revised PDF without silently attaching a note to the wrong passage.** Compare the old and new excerpts side by side, choose which marks to move, then write a separate PDF.

[中文指南](GUIDE.zh-CN.md) · [Reproducible evaluation](BENCHMARK.md) · [Download the standalone review example](https://github.com/dingjing-cs/margindrift/raw/refs/heads/main/example.html)

## Try it before installing

Open the downloaded `example.html` in a browser. It is an offline file, generated from [the annotated handbook](notes.pdf) and [its revision](revision.pdf). If GitHub shows the HTML source, use **Download raw file** and open the saved file locally.

| What happened in the revision | What the review shows |
| --- | --- |
| Two stations mention the same “spare sensor”. One section moved from page 1 to page 3. | Each note follows the surrounding passage. Compare both proposed locations before accepting. |
| The waiting period changed from 8 to 12 minutes. | The old comment is visible beside the new value. The move starts unchecked. |
| The paragraph about a sampling basket disappeared. | The note stays unresolved. Nothing is written for it. |

Select the waiting period, choose **Use this location**, then **Save decisions**. The example now has four selected marks. To produce a PDF, apply the downloaded decisions to the two bundled PDFs using the command below.

## Install and run

Use Python 3.10–3.13 in a virtual environment. The only runtime library for your own PDFs is PyMuPDF. ReportLab generates the example.

```sh
git clone https://github.com/dingjing-cs/margindrift.git
cd margindrift
python -m pip install -r requirements.txt
python margindrift.py plan notes.pdf revision.pdf -o review-local.html
```

Open `review-local.html`. The review contains your comments, quoted text and small crops of the PDFs. Keep it private. Select **Save decisions**, then place the downloaded file in this directory or give its full path.

```sh
python margindrift.py apply notes.pdf revision.pdf --decisions decisions.json -o reviewed.pdf
```

For your own documents replace both input paths and generate a fresh plan. **Existing output files are never overwritten.** The two PDFs, app version and offered locations must match the saved plan. You can choose a different output name each time.

Other useful modes:

```sh
python margindrift.py plan old.pdf new.pdf -o small.html --text-only
python margindrift.py apply old.pdf new.pdf --ready-only -o conservative.pdf
python margindrift.py demo sample-folder
```

The last command creates a fresh pair and review. Use that review for that pair. If there are no approved moves, the CLI leaves the destination untouched and exits with an explanatory message.

### Using Zotero

Zotero stores its own marks in its database. First [export a copy with embedded annotations](https://www.zotero.org/support/kb/annotations_in_database), then use that PDF as the old input. Keep the original library attachment until you have verified the new copy. MarginDrift does not edit a Zotero database, synchronize tags or transfer notebook links.

## What gets copied

- **Ready** requires exact normalized text, sufficiently strong context on both sides, and a clear lead over competing occurrences. Ready items are preselected. Context percentages are similarity scores, not probabilities.
- **Check** includes competing matches, changed wording and some changes to nearby quantities or negation. A changed selection may be proposed when both flanks survive. You choose whether to carry the note over.
- **Unresolved** covers unsupported annotations, no viable match and unsupported geometry. **Already present** covers an existing mark with the same location, type and comment. Both are excluded.
- The output preserves highlights, underlines, strikeouts and squiggly underlines with basic color, opacity, author, subject and comment metadata. Existing markings in the revision are retained. Before writing, the program reopens the result in memory and checks the text span covered by each added mark.

This is a text-based tool for horizontal, selectable PDF text. It cannot reconstruct missing text from scans, transfer drawings or sticky notes, preserve reply threads, or infer the intended meaning of a rewritten passage. Non-contiguous selections and destinations crossing a page break require manual work. Unusual reading order, extraction errors, line-end hyphens and repeated tables can cause missed or incorrect matches. Signed or password-protected files should be exported as ordinary working copies first.

## Why compare context?

A page number can change between a preprint and publication. A short quotation may appear many times in the same paper. [Zotero readers have reported this problem](https://forums.zotero.org/discussion/125669/transfering-my-annotations-from-old-pdf-to-new-pdf). [pdf-annotations-transfer](https://github.com/maforn/pdf-annotations-transfer) is a useful alternative with exact and fuzzy search. MarginDrift emphasizes side-by-side evidence, explicit decisions and withholding uncertain matches.

In a [small diagnostic](BENCHMARK.md) with 141 simulated highlights on four real paper revisions, 102 were automatically located at the expected span and 39 were held. Fixed context matching performed similarly on stable passages. The harder tests inserted nearby edits or removed text. These results are not a user study or an estimate for arbitrary documents.

## Development

```sh
python -m unittest -v
```

[anchors.py](anchors.py) ranks spans. [pdfmarks.py](pdfmarks.py) maps glyphs to text and back. [margindrift.py](margindrift.py) validates decisions and creates the output. [review.html](review.html) is the template. [example.html](example.html) is a working sample.

For a useful bug report, include a small synthetic example, the app version, your expected location and the observed status. Please keep private PDFs and review files off public issues. Contributions are especially welcome for column reading order, multilingual line wrapping and accessibility.

Licensed under [AGPL-3.0-only](LICENSE). Independent of Zotero and arXiv.
