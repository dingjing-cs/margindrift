# MarginDrift

**Move highlights and comments to a revised PDF.** Compare the old and new passages side by side, check changed wording, then save a separate copy. Works offline after installation. English and Chinese interfaces are included.

[中文指南](GUIDE.zh-CN.md) · [Output comparison](COMPARISON.md) · [Changed text](EDITS.md) · [Download the standalone review example](https://github.com/dingjing-cs/margindrift/raw/refs/heads/main/example.html)

![An evening screening note belongs with B2, even though A7 repeats the original sentence.](gallery.svg)

The old sentence now describes a different room. Which copy should get Sam’s note? [Try this example](#when-a-paragraph-is-copied) or [download the Chinese review](https://github.com/dingjing-cs/margindrift/raw/refs/heads/main/example-zh.html).

## Try it before installing

Open the downloaded `example.html` in a browser. It is an offline file, generated from [the annotated handbook](notes.pdf) and [its revision](revision.pdf). If GitHub shows the HTML source, use **Download raw file** and open the saved file locally.

| What happened in the revision | What the review shows |
| --- | --- |
| Two stations mention the same “spare sensor”. One section moved from page 1 to page 3. | Each note follows the surrounding passage. Compare both proposed locations before accepting. |
| The waiting period changed from 8 to 12 minutes. | The old comment is visible beside the new value. The move starts unchecked. |
| The paragraph about a sampling basket disappeared. | The note stays unresolved. Nothing is written for it. |

Select the waiting period and choose **Use this location**. You now have four selected marks. **Save decisions** downloads a JSON file for the CLI. To write a PDF directly from your browser, use the local studio.

## Local studio

With [uv](https://docs.astral.sh/uv/guides/tools/), run the studio directly from the public GitHub archive in an isolated environment. The first run needs internet access to download the program and dependencies.

```sh
uvx --python 3.12 --from https://github.com/dingjing-cs/margindrift/archive/refs/heads/main.zip margindrift studio
```

For an installation you can keep offline, use an active Python 3.10–3.14 virtual environment. This command installs from the same GitHub archive.

```sh
python -m pip install https://github.com/dingjing-cs/margindrift/archive/refs/heads/main.zip
margindrift studio
```

Both URLs track the current main branch. For a fixed revision, download the ZIP for a commit you trust and use its local path instead. The installed command supports `studio`, `demo`, `plan` and `apply`. In the examples below, substitute `margindrift` for `python margindrift.py`. Use `python -m margindrift` if the command is outside your PATH.

If you prefer working from a checkout, run these commands in a virtual environment. PyMuPDF handles the PDFs and ReportLab generates the example.

```sh
git clone https://github.com/dingjing-cs/margindrift.git
cd margindrift
python -m pip install -r requirements.txt
python studio.py
```

1. The studio opens a private loopback URL in your browser. Click **Try the example** or **Chinese library guide**, or choose the old and revised PDFs and click **Compare PDFs**.
2. Select a note in the queue. If there are several possible locations, preview each one. **Use this location** confirms a choice. **Leave out** removes it from the export. Switching languages preserves your choices.
3. Check the selection count, then **Save new PDF**. Open the downloaded `*-reviewed.pdf` to confirm the annotations. Keep both originals. If your browser asks where to save, choose a new filename.

The **Chinese library guide** sample has six notes. Two reservations move with their sections. The loan extension changes from seven to fourteen days. A photo rule gains a negation. One desk becomes a self-service terminal. A paper receipt requirement disappears from one section but still appears in another. The review shows the point where the surrounding phrases meet, keeping the deleted note out of the export. You can also generate this sample with `python margindrift.py demo --zh library-sample`.

### Find a rewritten sentence

Click **Rewritten sentence** in the studio. Your old note says to take the southbound bus and arrive 15 minutes early. The highlighted sentence and both of its neighbors have changed. The regular comparison leaves it unresolved.

1. Click **Find a rewritten sentence**, then open the result. Compare the old and new pier and boarding time.
2. Check the entire highlighted range. Click **Use this location** and add a revision note about the north pier and the new 30-minute requirement. The old note stays intact.
3. Save a new PDF. If the suggestion had been wrong, you could have typed the exact revised words or left the mark out.

For other documents, expand **Find another location in the revision** on a 32–300 character selection (excluding spaces). This optional search tries sentence similarity and full-document word alignment. It can miss abbreviations, give a partial match or land in the wrong section. The location is always your choice. In [a small check on revised papers](SENTENCES.md), the simple similarity script alone found 59 of 103 reference spans. The regular options plus both searches included 76. These counts measure available choices, not reader decisions.

To keep the sample PDFs, run `margindrift demo --ferry crossing`. Load the two PDFs into the studio for manual search. The standalone HTML only shows the initial plan.

### Same highlight, different instructions

A comment says to meet on Saturday. The highlighted words “guided walk” survive, but the next line now says Sunday. A location match alone cannot tell you if that comment is still useful.

Run `margindrift demo --birdwalk walk` and open `walk/review.html`. Check the day and the meeting gate. Both locations are preselected even though the old notes are stale. The binocular limit also changed, but a two-person group's plan still works. Try excluding the first two notes and confirming the third. Two notes should remain selected.

The review underlines some differences in and near the selection. Check **Ready with edits** in the filter to inspect preselected notes with such changes at their first proposed location. This subset stays the same as you edit choices. It appears only when there are matches. Leave out a stale note or keep it if it still applies. Filtering never changes the PDF export.

This is a short text comparison. It can flag line wrapping and new citation numbers. It skips split locations, long comparisons and unmatched snippet edges, and can miss important edits. Check the passages before saving even if you see no underlines.

### When a paragraph is copied

Run `margindrift demo --exhibition gallery` and open `gallery/review.html`. To save a PDF directly, choose the same `notes.pdf` and `revision.pdf` in the studio. The two annotations in this fictional exhibition guide start unchecked.

1. **Registration.** The highlight still says “register in advance”. A nearby *may* became *must*. Choose **Use this location** and expand **Add a revision note**. Type “Register before leaving home.” The original comment stays intact.
2. **Inventory sheet.** The note is for the evening screening. The old paragraph now appears verbatim in A7, the main gallery. Compare it with option 2 in B2, which describes the new digital handover. Choose the second option, then **Use this location**.
3. Save the result. Expect two highlights, one per page, and a new text reply on the first. The first comment and your correction have separate authors.

Version 0.13 preselected the main gallery. The passage matched even on the way back. Since 0.14 an exact match under a different printed label needs review when another exact match is near the old label. This guard leaves the ranking alone. It can miss unnumbered sections and clues beyond the search window.

### Adding a revision note

One optional reply per selected annotation, up to 280 UTF-16 units. A supplementary character such as 🧭 counts as two. Clear the field to remove the reply. Previewing another location keeps the note with the selected location. Replacing the selection or leaving it out asks before removing a note. On a split highlight the reply goes on the first part.

The new reply is labeled **Revision note** with subject **MarginDrift**. No personal name or date is filled in. A PDF reader may display the reply in the comments panel or as a margin icon. CLI output counts new replies in `revision_notes` and copied replies in `replies`.

**Keep decisions private.** Both the output PDF and saved decisions include the new text in plain form. Choices with a note use `{"location": 0, "note": "Register before leaving home."}` in place of the usual zero-based option index or manual location string. Open these files in 0.14 or later. Older versions reject the new entries. Keep the two source PDFs with your saved decisions.

### Checking a rule or specification

If *must not* changes to *should not* immediately before an unchanged highlight, the review can show both expressions and leave the move unchecked. This is a small vocabulary of literal English and Chinese replacements. It can miss a deletion or a paraphrase.

Sometimes several proposed locations sit near numbered lines. Compare the labels next to the page numbers before you choose. A label describes a nearby line, and may belong to a different paragraph. Labels never affect the ranking. The [historical rulebook comparison](RULEBOOK.md) shows a wrong first choice, a misleading number and a case where a short script gets all 240 actions right.

### Local processing

Use `python studio.py --no-browser` to print the private URL without opening a tab. Keep the URL private and stop the server with Ctrl+C when done. No account or cloud service is required. Use trusted PDFs on a single-user computer.

Both PDFs go to the Python process on **127.0.0.1** for each comparison, manual search, manual location restore and export. The studio uses in-memory workers and never takes file paths from the browser. Its random access key lives in the current tab's session storage. A new session creates a new key. Reloading discards the active review. Downloads are saved by your browser.

Studio accepts up to 32 MiB and 200 pages per PDF, 500 source annotations and two minutes per operation. For 61–500 annotations, choose **Show page excerpts** on a note to see its layout. Studio sends the pair back to the local process for that request, renders only the relevant pages and keeps up to 12 crops in the tab. Text-only mode skips all crops. For larger inputs, use the CLI. Use a recent desktop browser.

See [the 200-page stress test](SCALING.md) for time and peak memory with repeated and distinct phrases.

## When the suggested passage is wrong

In the local studio, expand **Find another location in the revision**. Paste the words you want to highlight and optionally enter a page number. Click a result to compare its context with the old comment. **Use this location** replaces the selection. A preview alone leaves the export unchanged. To try it, choose the old **8 minutes** note and search for **12 minutes before taking a reading** on page 3.

Search matches up to 300 normalized characters, ignores spacing and preserves case. Results include up to eight supported matches in document order. Narrow a common phrase by page or add more words. Search requires readable source markup and a target range on one page. It skips existing copies and ranges with ambiguous geometry. A matching word elsewhere can have an entirely different meaning.

Saved manual choices contain target offsets and a consistency check tied to this plan, annotation and passage. Use the studio to restore them, or use the CLI to apply them. Both reconstruct the target from the PDFs. A standalone HTML has only excerpts and cannot search or restore these choices. Only load decisions you trust.

## Resume a long review

Search the queue by the original selection, comment, author, text reply or Zotero tag. For example, type **dry case** in the bundled English example to find one of two “spare sensor” notes. The search works together with the status filter. It ignores case and repeated whitespace. **Saving still includes selected items outside the current view.** The search is local and the query stays out of the saved file.

Open **Progress and omitted notes** and choose **Save progress**. In the standalone HTML, use **Save decisions** in the header. Both download `decisions.json`. It stores a plan identifier, choices, new revision notes, reviewed items, current annotation and filter. There is no autosave.

Reopen the same review, or compare the same two files again. Choose **Load saved choices** and select that JSON (up to 2 MiB). The page checks the plan and every option before replacing your selection. Older decisions also work when the plan matches. **Next unchecked** jumps to a **Check** item where you haven't explicitly chosen a location or **Leave out**.

**Download omitted notes** saves a text file with comments, available excerpts and reasons for exclusions across all filters. Marks already present in the revision are skipped. This file contains private text. Keep it with your originals.

## CLI and portable reviews

After installing the dependencies, generate a standalone review for the included example.

```sh
python margindrift.py plan notes.pdf revision.pdf -o review-local.html
```

Open `review-local.html`. The review contains your comments, quoted text and small crops of the PDFs. Keep it private. Select **Save decisions**, then place the downloaded file in this directory or give its full path.

```sh
python margindrift.py apply notes.pdf revision.pdf --decisions decisions.json -o reviewed.pdf
```

For your own documents replace both input paths and generate a fresh plan. **The CLI refuses to overwrite files.** The two PDFs, plan format and offered locations must match the saved plan. You can choose a different output name each time.

Other useful modes:

```sh
python margindrift.py plan old.pdf new.pdf -o small.html --text-only
python margindrift.py apply old.pdf new.pdf --ready-only -o conservative.pdf
python margindrift.py demo sample-folder
```

The last command creates a fresh pair and review. Use that review for that pair. If there are no approved moves, the CLI leaves the destination untouched and exits with an explanatory message.

### Using Zotero

Zotero stores its own marks in its database. First [export a copy with embedded annotations](https://www.zotero.org/support/kb/annotations_in_database), then use that PDF as the old input. Keep the original library attachment until you have verified the new copy.

If the studio detects embedded Zotero fields, inspect them below each comment. To include the supported fields in a new PDF, select **Keep Zotero tags and authors**. It starts off and resets when you load saved choices. Standard PDF author names still travel with selected marks. A tag can disclose a project name or a personal category. Check the output before sharing.

With the CLI, add `--zotero` to **plan** to put those extra fields into the review HTML. Separately, add `--zotero` to **apply** to copy them into the PDF. The decisions file cannot turn this on.

In a [round trip through Zotero’s open-source document worker](ZOTERO.md), eight moved highlights and underlines retained their tags and authors with this option. The test uses two fictional handbooks. No library records, annotation keys or notebook links are transferred. PDF replies may appear as separate notes in Zotero.

## Preserve a discussion

A highlighted question can have its own replies. Open the discussion above the excerpts to see who replied to whom. You can collapse it to compare passages. Selecting the parent copies the displayed replies, including their author names. These threads always start unchecked. The header counts selected notes and replies separately.

```sh
python margindrift.py demo --discussion discussion-sample
```

Open the generated `review.html` or load its two PDFs in the studio. The first highlight moves to page 3. Two people replied to the note, and a third replied to the first reply. Leave the note out to see the discussion in the omitted-notes download.

[replies.py](replies.py) follows [PDF reply references](https://pymupdf.readthedocs.io/en/latest/classes/annot.html#Annot.set_irt_xref) on the same page. It recreates ordinary visible text replies with plain text, author, subject, dates and parent links. Before export, the program reopens the output and checks the links and fields. Readers that draw replies as separate notes may display icons at the page edges. Crowded pages can have overlapping icons. The exact comment panel presentation depends on the reader.

Group relationships, review states, hidden replies, rich formatting and detached replies are outside this feature. If the same parent is already in the revision, the tool does not merge different discussions. Unmatched replies stay in the queue. Keep both originals and the review files private, including the omitted-notes list.

## When a sentence moves onto two pages

Try `python margindrift.py demo --page-break page-turn`. The first edition has one highlight and a reply. The new page number falls in the middle of that sentence. The review shows both passages and the skipped number. Check the two excerpts before selecting the location.

MarginDrift can propose two adjacent pages if each part has at least three normalized characters and the pieces together recover the original text. It can skip one isolated physical page number on the last extracted line in the bottom tenth of the first page. The match still depends on finding a candidate in the first place. A split always requires approval. One decision writes two marks with the comment and replies attached only to the first. The CLI counts the decision in `written` and the second mark in `continuations`. If only one half is already present, inspect the original files before adding anything manually.

See the [worked example from two paper versions](EVIDENCE.md) and a comparison using passages chosen by people answering questions about papers.

## What gets copied

- **Ready** requires exact normalized text, sufficiently strong context on both sides, and a clear lead over competing occurrences. Matching backwards must also identify the original passage. Ready items are preselected. The percentages measure text similarity.
- **Check** includes competing matches, changed wording and some changes to nearby quantities or negation. A changed selection may be proposed when both flanks survive. For short edits the review shows the old and new text, numbers or negation side by side. Check whether the old note still makes sense.
- When a unique pair of nearby phrases identifies a rewrite, the review can show replacement text even when the original words also occur elsewhere. If the two phrases now meet, the old selection may have moved or disappeared. This is evidence about one location. Look elsewhere in the document if you suspect a move.
- **Unresolved** covers unsupported annotations, no viable match and unsupported geometry. These items stay out of the export unless you find and confirm a valid destination. **Already present** covers an existing mark with the same location, type and comment. It is never added again.
- The output preserves highlights, underlines, strikeouts and squiggly underlines with basic color, opacity, author, subject and comment metadata. Existing markings in the revision are retained. Before writing, the program reopens the result in memory and checks the text span covered by each added mark.
- The reader handles both inline and referenced annotations. Source marks flagged hidden, invisible or no-view are left out, including their author and comment text in the review. A revised PDF keeps its own contents. This is not a redaction tool.

If all you need is a cover page, adding it to a copy of the marked original can preserve more annotations. In our [independent reader check](MARKUP.md), that worked for all 31 marks. Reconstructing them on a separate, clean copy produced 21 preselected moves and eight proposals requiring review. Two marks had no proposal.

This is a text-based tool for horizontal, selectable PDF text. It cannot reconstruct missing text from scans, transfer drawings or standalone sticky notes, or infer the intended meaning of a rewritten passage. Non-contiguous source selections, longer page spans and arbitrary running headers require manual work. Unusual reading order, extraction errors, line-end hyphens and repeated tables can cause missed or incorrect matches. Signed or password-protected files should be exported as ordinary working copies first.

## Why compare context?

A page number can change between a preprint and publication. A short quotation may appear many times in the same paper. [Zotero readers have reported this problem](https://forums.zotero.org/discussion/125669/transfering-my-annotations-from-old-pdf-to-new-pdf). [pdf-annotations-transfer](https://github.com/maforn/pdf-annotations-transfer) is a useful alternative with exact and fuzzy search. MarginDrift emphasizes side-by-side evidence, explicit decisions and withholding uncertain matches.

In [five real paper revisions](REVISIONS.md) a simple two-way context script correctly located 841 of 859 simulated highlights. MarginDrift preselected fewer, flagging cases such as nearby numbers that changed. See the [reopened output PDFs comparison](COMPARISON.md) for precise coverage and the [edit diagnostics](EDITS.md) for what happens when highlighted words change. The [earlier four-pair experiment](BENCHMARK.md) also tests synthetic nearby edits. None measure real reader acceptance.

We also [tested passages selected by people answering research questions](EVIDENCE.md). See how a page number can interrupt an otherwise exact match, and how often a unique text search is enough.

## Development

```sh
python -m unittest -v
node --test test_review.cjs
```

Node 20+ is only needed for the optional review-script tests.

To check packaging, install the checkout with `python -m pip install .` in a fresh virtual environment, then run `python -I check_install.py` from the checkout. The isolated interpreter imports the installed package. The test creates a temporary Chinese sample, uses the installed CLI to export a two-page selection, and tests both bundled pairs through a loopback studio. It starts no browser and processes no user PDFs.

[anchors.py](anchors.py) ranks spans. [pdfmarks.py](pdfmarks.py) maps glyphs to text and back. [margindrift.py](margindrift.py) validates decisions and creates the output. [review.html](review.html) is the shared template. [studio.py](studio.py) adds the [file picker](studio.html) and runs the same checks as the CLI. [example.html](example.html) is a working sample.

For a useful bug report, include a small synthetic example, the app version, your expected location and the observed status. Please keep private PDFs and review files off public issues. Contributions are especially welcome for column reading order, multilingual line wrapping and accessibility.

Licensed under [AGPL-3.0-only](LICENSE). Independent of Zotero and arXiv.
