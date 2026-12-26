"""Optional interoperability check with an external checkout of Zotero's document worker."""

import argparse
import json
import subprocess
import tempfile
from pathlib import Path

import pymupdf as pdf

import margindrift as md

ROOT = Path(__file__).resolve().parent
NODE = r"""
import {readFileSync, writeFileSync} from 'node:fs';
import {join} from 'node:path';
import {importAnnotations, writeAnnotations} from './src/pdf/index.js';
const [task, dir] = process.argv.slice(2);
const assets = async name => new Uint8Array(readFileSync(
    join('pdf.js/external', name.replace(/^cmaps\//, 'bcmaps/'))));
const file = name => join(dir, name + '.pdf');
const load = async name => (await importAnnotations(
    readFileSync(file(name)), [], '', false, assets)).imported;
if (task === 'write') {
    const notes = await load('original');
    for (const [i,n] of notes.entries()) {
        n.id = 'EXAMPLE' + (i+2);
        n.authorName = i%2 ? 'Li (sample)' : '测试读者';
        n.tags = ['Review', '第' + (i+1) + '条', 'A / B'];
        n.dateModified = '2025-01-20T09:30:00.000Z';
    }
    const data = await writeAnnotations(readFileSync(file('clean')), notes, '', assets);
    writeFileSync(file('worker'), new Uint8Array(data), {flag:'wx'});
}
const rows = task === 'write' ? await load('worker') : {
    plain: await load('plain'),
    kept: await load('kept'),
};
writeFileSync(join(dir, task+'.json'), JSON.stringify(rows), {flag:'wx'});
"""


def worker(path, tmp, action):
    subprocess.run(
        [
            "node",
            "--import",
            "./scripts/pdfjs-setup.js",
            "--import",
            "tsx",
            "--input-type=module",
            "-",
            action,
            str(tmp),
        ],
        input=NODE.encode(),
        cwd=path,
        check=True,
    )
    return json.loads((tmp / f"{action}.json").read_text(encoding="utf8"))


# Index in the original worker export, expected physical page, revised text.
# Chinese entry #3 is deleted. Select the changed passages for this field test.
EXPECTED = {
    "": [(1, 3, "spare sensor"), (2, 3, "12 minutes"), (3, 2, "spare sensor")],
    "-zh": [
        (1, 2, "预约凭证"),
        (2, 2, "14天"),
        (4, 1, "预约凭证"),
        (5, 1, "拍照留存"),
        (6, 1, "自助终端"),
    ],
}


def check(condition, message):
    if not condition:
        raise ValueError(message)


def compare(path, tmp, suffix):
    original = ROOT / f"notes{suffix}.pdf"
    revision = ROOT / f"revision{suffix}.pdf"
    (tmp / "original.pdf").write_bytes(original.read_bytes())
    with pdf.open(original) as doc:
        for page in doc:
            for note in list(page.annots()):
                page.delete_annot(note)
        doc.save(tmp / "clean.pdf")
    created = worker(path, tmp, "write")
    expected = EXPECTED[suffix]
    check(len(created) == (6 if suffix else 3), "Unexpected worker input count")
    for i, row in enumerate(created):
        check(row.get("id") == "EXAMPLE" + str(i + 2), "No worker key on input")
        check(
            row["authorName"] == ("Li (sample)" if i % 2 else "测试读者"),
            "Missing input author",
        )
        check(row["tags"] == ["Review", f"第{i + 1}条", "A / B"], "Missing input tags")
    for mode in ("plain", "kept"):
        with pdf.open(tmp / "worker.pdf") as src, pdf.open(revision) as dst:
            items, mapping = md.analyze(src, dst, False)
            choices = {r["id"]: 0 for r in items if r["options"]}
            check(len(choices) == len(expected), "Unexpected selections")
            data = md.render_pdf(
                src, dst, items, mapping, choices, zotero=mode == "kept"
            )
        (tmp / f"{mode}.pdf").write_bytes(data)
    readback = worker(path, tmp, "read")
    for mode in ("plain", "kept"):
        rows = readback[mode]
        output = {r["comment"]: r for r in rows}
        check(
            len(output) == len(rows) == len(expected), "Missing or duplicate comments"
        )
        for i, page, text in expected:
            old = created[i - 1]
            new = output[old["comment"]]
            for field in ("type", "color", "dateModified"):
                check(new[field] == old[field], f"{mode} #{i} changed {field}")
            check(
                new["position"]["pageIndex"] + 1 == page and new["text"] == text,
                f"Wrong passage #{i}",
            )
            check(not new.get("id"), "Reused an input key")
            check(
                new["tags"] == (old["tags"] if mode == "kept" else []),
                f"Wrong tags #{i}",
            )
            check(
                new["authorName"] == (old["authorName"] if mode == "kept" else ""),
                f"Wrong author #{i}",
            )
        print(
            f"{original.name} / {mode} / {len(rows)} checked / {len(created) - len(rows)} omitted"
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("worker", type=Path)
    args = parser.parse_args()
    for lang in ("", "-zh"):
        with tempfile.TemporaryDirectory() as name:
            compare(args.worker.resolve(), Path(name), lang)
