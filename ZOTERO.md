# Do tags survive a PDF revision?

A PDF can show the correct author in one reader and an empty author field in another. In this experiment, regular PDF titles survived. Zotero’s [document worker](https://github.com/zotero/document-worker/blob/ce942b01a54c0dedc343799a0f1f1221f01cbb74/src/pdf/annotations/read.js) reads the author and tags from additional fields. MarginDrift 0.15 can carry those fields across when you ask.

## What was tested

We used [Zotero’s writer](https://github.com/zotero/document-worker/blob/ce942b01a54c0dedc343799a0f1f1221f01cbb74/src/pdf/annotations/write.js) to make two annotated PDFs from the fictional examples in this repository. Each supported input mark received an author, three tags, a modification time and a sample key. We reopened each input in the worker, moved the marks to their revised passages, and read both versions of the output in the worker again.

| Input | Written by worker | Moved | Worker reads author and all tags by default | With `--zotero` |
| --- | ---: | ---: | ---: | ---: |
| Field guide, English | 3 | 3 | 0 | 3 |
| Library, Chinese | 6 | 5 | 0 | 5 |

The removed receipt phrase has no destination. The test deliberately accepts proposed replacements such as “7天” → “14天” to exercise the writer. Each expected result has a fixed page and quote, including two places with identical wording. Both settings preserved the expected page, revised quote, type, comment, color and modification time on all eight moves. Neither output reused the worker's input keys. Both PyMuPDF 1.26.5 and 1.27.2.3 produced these results.

We also tried the local studio in Chrome with the worker's Chinese file. Searching for the tag “第2条” brought up the expired seven-day period. Selecting its new location and keeping the two initially selected notes produced three marks. The worker read three sets of tags and authors with the box checked and zero with it clear. The second export used a search with zero visible rows. The three selected notes stayed in the output.

## Reproduce

The regular app and tests do not need Zotero or Node packages. This optional check runs a separate trusted checkout with Node 22.17.0 and npm 10.9.2. Start from the MarginDrift repository with Python dependencies installed. Keep the worker outside this repository.

```sh
git clone --no-checkout https://github.com/zotero/document-worker.git ../document-worker
git -C ../document-worker checkout --detach ce942b01a54c0dedc343799a0f1f1221f01cbb74
git -C ../document-worker submodule update --init --depth 1
cd ../document-worker
npm ci --workspaces=false --ignore-scripts --no-audit --no-fund
node --import ./scripts/pdfjs-setup.js --import tsx --test test/pdf/annotations.test.js
cd ../margindrift
python verify_zotero.py ../document-worker
```

[The check](verify_zotero.py) uses temporary files. It passes only bundled example data to the worker. It runs without opening Zotero, connecting to a library or creating any records. The worker's own ten annotation tests passed in the test environment.

## Where the result stops

- The studio displays supported embedded fields locally. The opt-in setting controls PDF output. In the CLI the preview and PDF each have their own `--zotero` flag. The fields are read from the original PDF again on export. Saved decisions contain neither the tags nor the preference.
- On visible highlights and underlines, the writer accepts `/Zotero:AuthorName` only if it equals the PDF title on that annotation and fits in 256 characters. `/Zotero:Tags` must contain a JSON list of at most 64 nonblank strings, at most 128 characters each, within 8,192 characters of source JSON. Control characters and malformed fields are skipped. The CLI reports affected marks in `zotero_incomplete`. Valid fields are verified after reopening the PDF.
- On a split mark, only the first piece receives the additional fields. Existing annotations in the revision are left alone. No database edits, key reuse or reconciliation of different tag sets on existing marks.
- In a separate discussion example the worker exposed three replies as standalone notes. Its imported rows did not retain the parent relationship. A reader that understands PDF reply threads can still follow the links. Check the original before relying on another application's import.
- This exercises a specific revision of the public worker on generated samples. The desktop client, mobile apps, library synchronization and links in notes were outside the test. No real library data was used.
