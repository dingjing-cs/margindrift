"""MarginDrift. Review PDF text-markup moves before writing a separate copy."""

import argparse
import base64
import hashlib
import json
import re
import sys
import unicodedata
from collections import Counter, defaultdict
from contextlib import ExitStack
from pathlib import Path

import pymupdf as pdf

if __package__:
    from . import anchors, pdfmarks, replies, rewrites
else:
    import anchors
    import pdfmarks
    import replies
    import rewrites

VERSION = "0.16.0"
PLAN_VERSION = "0.1.0"  # Bump only when plans become incompatible.
AUTO = "Exact text and distinct context"


def digest(blob):
    return hashlib.sha256(blob).hexdigest()


def file_key(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for part in iter(lambda: f.read(1024 * 1024), b""):
            h.update(part)
    return h.hexdigest()


def preview(page, boxes):
    """Render just the local context. The document is never modified to make a preview."""
    area = pdf.Rect()
    for box in boxes:
        area |= box
    if page.rotation:
        return None
    # Very wide or tall selections are better read as text.
    if area.is_empty or area.width > 1200 or area.height > 370:
        return None
    width = min(page.rect.width, max(480, area.width + 64))
    x = max(page.rect.x0, min(page.rect.x1 - width, (area.x0 + area.x1 - width) / 2))
    area = pdf.Rect(x, area.y0 - 36, x + width, area.y1 + 36) & page.rect
    if area.is_empty:
        return None
    zoom = min(1.65, 860 / area.width)
    image = page.get_pixmap(
        matrix=pdf.Matrix(zoom, zoom), clip=area, annots=False, alpha=False
    )
    if not image.width or not image.height:
        return None
    rects = []
    for box in boxes:
        rects.append(
            [
                round((box.x0 * zoom - image.x) * 100 / image.width, 3),
                round((box.y0 * zoom - image.y) * 100 / image.height, 3),
                round(box.width * zoom * 100 / image.width, 3),
                round(box.height * zoom * 100 / image.height, 3),
            ]
        )
    return {
        "png": base64.b64encode(image.tobytes("png")).decode("ascii"),
        "boxes": rects,
    }


def open_pdf(path, stack):
    doc = stack.enter_context(
        pdf.open(stream=path, filetype="pdf")
        if isinstance(path, bytes)
        else pdf.open(path)
    )
    if not doc.is_pdf or doc.needs_pass or doc.is_encrypted or not doc.page_count:
        raise ValueError("Use a readable, unencrypted PDF with at least one page.")
    if doc.get_sigflags() > 0:
        raise ValueError(
            "Use an unsigned working copy. Signed documents are not supported."
        )
    return doc


def negatives(text):
    return re.findall(
        r"\b(?:no|not|never|without|cannot|neither|none)\b|n't\b|[不无未非否勿]",
        text.casefold(),
    )


def nearby_numbers(text, before):
    """Keep whole tokens when only one end of a number lies inside the window."""
    values = []
    for match in re.finditer(r"[+−-]?\d+(?:[.,]\d+)*%?", text):
        between = text[match.end() :] if before else text[: match.start()]
        if len("".join(between.split())) < 16:
            values.append(match.group())
    return values


MODAL = (
    r"\b(?:must|shall|should|may)(?:\s+not)?\b|必须|应当|应该|可以|不得|不应|禁止|允许"
)
EDGES = {
    0: re.compile(r"(?:" + MODAL + r")$", re.IGNORECASE),
    2: re.compile(r"^(?:" + MODAL + r")", re.IGNORECASE),
}


def modal_edits(before, after):
    """Spot literal replacements touching the selection. Never infer intent."""
    for i, pattern in EDGES.items():
        if before[i] == after[i]:
            continue
        left = pattern.search(before[i].strip())
        right = pattern.search(after[i].strip())
        if left and right and left[0].casefold() != right[0].casefold():
            side = "before" if i == 0 else "after"
            yield ["modal-" + side, left[0], right[0]]


def contrast(before, after):
    """Describe literal edits next to a proposed destination."""
    differences = []
    if before[1] != after[1] and max(len(before[1]), len(after[1])) <= 100:
        differences.append(["selection", before[1], after[1]])
    for i, side in ((0, "before"), (2, "after")):
        left, right = before[i], after[i]
        if left == right:
            continue
        for kind, old, new in (
            ("numbers", nearby_numbers(left, i == 0), nearby_numbers(right, i == 0)),
            ("negation", negatives(left), negatives(right)),
        ):
            if old != new:
                differences.append(
                    [kind + "-" + side, " · ".join(old), " · ".join(new)]
                )
    differences.extend(modal_edits(before, after))
    return differences


def wording_check(before, after):
    """A space or polarity change can invert a claim even with a stable quote."""

    def inside(text):
        return " ".join(unicodedata.normalize("NFKC", text).split())

    if inside(before[1]) != inside(after[1]):
        return "Word boundaries changed"

    if any(negatives(before[i]) != negatives(after[i]) for i in (0, 2)):
        return "Nearby negation changed"
    if any(
        nearby_numbers(before[i], i == 0) != nearby_numbers(after[i], i == 0)
        for i in (0, 2)
    ):
        return "Nearby number changed"
    if any(modal_edits(before, after)):
        return "Adjacent modal wording changed"
    return AUTO


def edit_candidates(old, new, a, b, bounds, others):
    """Keep an intact word range when extra words were inserted beside it."""
    start, end = bounds
    quote = old.text[a:b]
    n = len(quote)
    positions = []
    if end - start > n:
        if new.text.startswith(quote, start) and new.glyphs[start + n].space:
            positions.append((start, start + n))
        if new.text.endswith(quote, start, end) and new.glyphs[end - n].space:
            positions.append((end - n, end))
    if len(positions) != 1:
        positions = []
    reason = "Extra text beside the selection" if positions else "Selected text changed"
    positions.append(bounds)
    matches = [anchors.match_at(old.text, new.text, a, b, i, j) for i, j in positions]
    matches.extend(m for m in others if (m.start, m.end) not in positions)
    # A short anchor pair can enclose an unrelated edit. Keep a stronger
    # unchanged passage first, but require review of both interpretations.
    if not matches[0].exact and others and others[0].exact:
        exact, edited = others[0], matches[0]
        if (
            (exact.end <= start or exact.start >= end)
            and max(exact.left, exact.right) >= 0.9
            and exact.left + exact.right > edited.left + edited.right + 0.2
        ):
            matches.remove(exact)
            matches.insert(0, exact)
            reason = "Competing exact and revised passages"
    return matches[: anchors.MAX_PROPOSALS], reason


def existing_marks(new_doc, new):
    existing = defaultdict(list)
    for page in new_doc:
        for ann in page.annots():
            if ann.type[1] not in pdfmarks.SUPPORTED:
                continue
            try:
                a, b = new.locate(page.number, ann.vertices)
            except ValueError:
                continue
            existing[a, b, ann.type[1], ann.info.get("content", "")].append(ann.xref)
    return existing


def destination(doc, mapping, match, source, row, existing, images):
    """Prepare one choice, including both page-specific quads for a split."""
    ranges = mapping.destination_ranges(doc, match.start, match.end, source)
    found, pieces = [], []
    for i, (start, end) in enumerate(ranges):
        p, rects = mapping.geometry(start, end)
        if mapping.coverage(p, rects) != (start, end):
            raise ValueError("A new mark would also cover adjacent text")
        key = start, end, row["kind"], "" if i else row["comment"]
        found.append(existing.get(key))
        piece = {
            "page": p + 1,
            "span": [start, end],
            "quote": mapping.snippet(start, end),
        }
        if images and not any(found):
            piece["image"] = preview(doc[p], rects)
        pieces.append(piece)
    if any(found) and not all(found):
        raise ValueError("Part of this two-page mark is already present")
    item = pieces[0]
    if len(pieces) > 1:
        first, second = pieces
        left, right = first["quote"], second["quote"]
        left[2] = right[0] = ""
        separator = (
            ""
            if pdfmarks.east_asian(left[1][-1]) and pdfmarks.east_asian(right[1][0])
            else " "
        )
        item = {
            "page": first["page"],
            "span": [match.start, match.end],
            "parts": pieces,
            "footer": mapping.text[ranges[0][1] : ranges[1][0]],
            "quote": [left[0], left[1] + separator + right[1], right[2]],
        }
    item.update(
        exact=match.exact, left=round(match.left, 3), right=round(match.right, 3)
    )
    differences = contrast(row["quote"], item["quote"])
    if differences:
        item["changes"] = differences
    return item, found[0]


def clip_ref(mapping, page, start, end):
    """A 1-based page and offsets within its normalized text, never PDF coordinates."""
    offset = mapping.starts[page - 1]
    return [page, start - offset, end - offset]


def deferred_clips(mapping, option):
    for part in option.get("parts", [option]):
        part["clip"] = clip_ref(mapping, part["page"], *part["span"])


def show_labels(row, old, new):
    """Numbered lines are clues for the reader, not evidence for auto-approval."""
    if len(row["options"]) < 2:
        return
    label = old.line_label(row["span"][0])
    if not label:
        return
    options = [(o, new.line_label(o["span"][0])) for o in row["options"]]
    labels = {value for _, value in options if value}
    if label not in labels or len(labels) < 2:
        return
    row["label"] = label
    for option, value in options:
        if value:
            option["label"] = value


def analyze(
    old_doc,
    new_doc,
    images=True,
    *,
    deferred=False,
    focus=None,
    zotero=False,
    source_map=None,
):
    """Only manual search can use a focused row. It omits cross-row checks."""
    pdfmarks.index_inline_marks(old_doc)
    pdfmarks.index_inline_marks(new_doc)
    old = source_map if source_map is not None else pdfmarks.TextMap(old_doc)
    new = pdfmarks.TextMap(new_doc)
    if not new.text:
        raise ValueError("The destination has no selectable text. Run OCR first.")
    items = []
    claims = defaultdict(list)
    links = defaultdict(lambda: defaultdict(list))
    matched = {}
    existing = existing_marks(new_doc, new)
    ordinal = 0
    for page in old_doc:
        for ann in page.annots():
            ordinal += 1
            if focus is not None and str(ordinal) != focus:
                continue
            kind = ann.type[1]
            row = {
                "id": str(ordinal),
                "page": page.number + 1,
                "xref": ann.xref,
                "kind": kind,
                "comment": ann.info.get("content", ""),
                "author": ann.info.get("title", ""),
                "quote": ["", "", ""],
                "options": [],
                "status": "unresolved",
                "reason": "Unsupported annotation type",
            }
            items.append(row)
            if ann.flags & pdfmarks.HIDDEN:
                row.update(
                    author="",
                    comment="",
                    reason="Hidden annotation left in the original",
                )
                continue
            if ann.irt_xref:
                row["reason"] = replies.collect_reply(ann, old_doc, links[row["page"]])
                continue
            if kind not in pdfmarks.SUPPORTED:
                continue
            try:
                a, b = old.locate(page.number, ann.vertices)
            except ValueError as err:
                row["reason"] = str(err)
                continue
            row["span"] = [a, b]
            row["quote"] = old.snippet(a, b)
            if zotero and (metadata := pdfmarks.zotero_metadata(old_doc, ann)):
                row["zotero"] = metadata
            if images:
                row["image"] = preview(page, old.geometry(a, b)[1])
            elif deferred:
                row["clip"] = clip_ref(old, row["page"], a, b)
            bounds = anchors.edit_bounds(old.text, new.text, a, b)
            if bounds and bounds[0] == bounds[1]:
                row["reason"] = "Surrounding phrases now meet without the selection"
                pos = bounds[0]
                before, after = new.glyphs[pos - 1 : pos + 1]
                if before.page == after.page:
                    gap = {
                        "page": after.page + 1,
                        "quote": new.snippet(pos, pos),
                        "gap": True,
                    }
                    if images:
                        crop = preview(
                            new_doc[after.page],
                            [pdf.Rect(before.box), pdf.Rect(after.box)],
                        )
                        if crop:
                            crop["boxes"] = []
                            gap["image"] = crop
                    elif deferred:
                        gap["clip"] = clip_ref(new, gap["page"], pos, pos)
                    row["gap"] = gap
                continue
            candidates, reason = anchors.propose(old.text, new.text, a, b)
            if bounds:
                candidates, reason = edit_candidates(old, new, a, b, bounds, candidates)
            row["reason"] = reason
            for index, c in enumerate(candidates):
                try:
                    item, already = destination(
                        new_doc, new, c, old.text[a:b], row, existing, images
                    )
                except ValueError as err:
                    if index == 0:
                        row["reason"] = str(err)
                    continue
                if already:
                    if index == 0:
                        row["reason"] = "Matching annotation already present"
                        row["status"] = "existing"
                        matched[ann.xref] = (item["page"] - 1, already)
                        break
                    continue
                if deferred:
                    deferred_clips(new, item)
                row["options"].append(item)
            if not row["options"]:
                continue
            show_labels(row, old, new)
            top = row["options"][0]
            row["status"] = "review"
            if "parts" in top:
                row["reason"] = "Check both pages before splitting this mark"
            if row["reason"] == AUTO:
                row["reason"] = wording_check(row["quote"], top["quote"])
            # A copied paragraph can win in both directions even after changing
            # sections. Withhold when the same text also occurs by the old number.
            if (
                row["reason"] == AUTO
                and top.get("label")
                and top["label"] != row["label"]
                and any(
                    o["exact"] and o.get("label") == row["label"]
                    for o in row["options"][1:]
                )
            ):
                row["reason"] = "Another exact match is near the original label"
            if row["reason"] == AUTO:
                # If the original passage was deleted, its surviving twin may
                # look unique in the revision. Ask which source it came from.
                reverse, why = anchors.propose(
                    new.text, old.text, *top["span"], decision_only=True
                )
                if why != AUTO or (reverse[0].start, reverse[0].end) != (a, b):
                    row["reason"] = "Reverse match cannot confirm the original passage"
            if row["reason"] == AUTO and top["exact"]:
                row["status"] = "ready"
                claims[tuple(top["span"])].append(row)
    for rows in claims.values():
        if len({tuple(r["span"]) for r in rows}) > 1:
            for r in rows:
                r.update(status="review", reason="Several selections converge here")
    if links:
        items = replies.join_threads(items, links, new_doc, matched)
    return items, new


def plan_key(old_hash, new_hash, items):
    def ranges(option):
        if "parts" in option:
            return [part["span"] for part in option["parts"]]
        return option["span"]

    manifest = [
        PLAN_VERSION,
        old_hash,
        new_hash,
        [[r["xref"], r["status"], [ranges(m) for m in r["options"]]] for r in items],
    ]
    return digest(json.dumps(manifest, separators=(",", ":")).encode())


def exclusive(path, content):
    path = Path(path)
    path.parent.mkdir(exist_ok=True, parents=True)
    with path.open("xb") as out:
        out.write(content)


def manual_option(row, key, mapping, doc, existing, start, end, images):
    """Rebuild a reader-selected range from the PDF. Never accept browser rectangles."""
    if (
        "span" not in row
        or row["kind"] not in pdfmarks.SUPPORTED
        or row["status"] == "existing"
        or not 0 < end - start <= 300
        or (start, end, row["kind"], row["comment"]) in existing
    ):
        raise ValueError("Unsupported manual location.")
    page, boxes = mapping.geometry(start, end)
    if mapping.coverage(page, boxes) != (start, end):
        raise ValueError("A new mark would also cover adjacent text")
    quote = mapping.snippet(start, end)
    # A consistency check for old saves and accidental changes, not authorization.
    source = [key, row["id"], page, start, end, quote]
    stamp = digest(json.dumps(source, separators=(",", ":")).encode())[:24]
    option = {
        "manual": f"{start}.{end}.{stamp}",
        "page": page + 1,
        "span": [start, end],
        "quote": quote,
        "changes": contrast(row["quote"], quote),
    }
    if images:
        option["image"] = preview(doc[page], boxes)
    return option


def find_rewrites(
    row, key, engine: rewrites.SentenceSearch, doc, images=False, *, existing=None
):
    """Return manual previews only. A reader must select a verified range."""
    if "span" not in row or row["status"] == "existing":
        raise ValueError("Unsupported manual location.")
    mapping = engine.new
    if existing is None:
        existing = existing_marks(doc, mapping)
    hits = []
    skipped = 0
    for (a, b), method in engine.candidates(*row["span"]):
        try:
            item = manual_option(row, key, mapping, doc, existing, a, b, images)
        except ValueError:
            skipped += 1
            continue
        hits.append({**item, "method": method})
    return {"hits": hits, "skipped": skipped, "sentenceOnly": engine.project is None}


def find_targets(row, key, mapping, doc, query, page=None, images=False):
    """Find literal text in the revision, including overlapping occurrences."""
    if not isinstance(query, str) or len(query) > 1000:
        raise ValueError("Enter 1 to 300 characters from the revision.")
    query = "".join(
        ch
        for raw in query
        if raw not in "\u00ad\u200b\ufeff"
        for ch in unicodedata.normalize("NFKC", raw)
        if not ch.isspace()
    )
    if not 0 < len(query) <= 300 or any(0xD800 <= ord(ch) <= 0xDFFF for ch in query):
        raise ValueError("Enter 1 to 300 characters from the revision.")
    if page is not None and (type(page) is not int or not 1 <= page <= len(doc)):
        raise ValueError("Choose a valid revision page.")
    if "span" not in row or row["status"] == "existing":
        raise ValueError("Unsupported manual location.")
    start, limit = (
        mapping.starts[page - 1 : page + 1] if page else (0, len(mapping.text))
    )
    existing = existing_marks(doc, mapping)
    hits = []
    skipped = 0
    while (pos := mapping.text.find(query, start, limit)) >= 0:
        if len(hits) == 8 or skipped >= 100:
            return {"hits": hits, "more": True, "skipped": skipped}
        try:
            hits.append(
                manual_option(
                    row, key, mapping, doc, existing, pos, pos + len(query), images
                )
            )
        except ValueError:
            skipped += 1
        start = pos + 1
    return {"hits": hits, "more": False, "skipped": skipped}


def checked_choices(path, key, items, mapping=None, doc=None):
    if path is None:
        return {r["id"]: 0 for r in items if r["status"] == "ready"}, {}
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_choices(data, key, items, mapping, doc)


def check_note(text):
    # Match the browser's character counter (UTF-16 code units).
    if (
        not isinstance(text, str)
        or len(text) > 280
        or not text.replace("\ufeff", "").strip()
        or re.search(r"[\x00-\x08\x0b-\x1f\x7f-\x9f\ud800-\udfff]", text)
        or len(text.encode("utf-16-le")) > 560
    ):
        raise ValueError("Invalid revision note. Check the text and length.")


def validate_choices(data, key, items, mapping=None, doc=None, images=False):
    if not isinstance(data, dict) or data.get("plan") != key:
        raise ValueError(
            "These decisions belong to different inputs or a different plan."
        )
    choices = data.get("choices")
    valid = {r["id"]: r for r in items}
    if not isinstance(choices, dict) or not choices.keys() <= valid.keys():
        raise ValueError("Invalid selection in the decisions file.")
    resolved = {}
    notes = {}
    existing = None
    for identity, index in choices.items():
        row = valid[identity]
        if isinstance(index, dict):
            if set(index) != {"location", "note"}:
                raise ValueError("Invalid selection in the decisions file.")
            check_note(index["note"])
            notes[identity] = index["note"]
            index = index["location"]
        if type(index) is int and 0 <= index < len(row["options"]):
            resolved[identity] = index
            continue
        if not (
            mapping is not None
            and doc is not None
            and isinstance(index, str)
            and re.fullmatch(r"[0-9]{1,10}\.[0-9]{1,10}\.[a-f0-9]{24}", index)
        ):
            raise ValueError("Invalid selection in the decisions file.")
        if existing is None:
            existing = existing_marks(doc, mapping)
        a, b, _ = index.split(".")
        option = manual_option(row, key, mapping, doc, existing, int(a), int(b), images)
        if option["manual"] != index:
            raise ValueError("Manual location no longer matches the revision.")
        resolved[identity] = option
    return resolved, notes


def report(old_name, new_name, key, items):
    data = json.dumps(
        {"old": old_name, "new": new_name, "plan": key, "items": items},
        ensure_ascii=True,
    )
    data = data.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    template = Path(__file__).with_name("review.html").read_text(encoding="utf8")
    return template.replace("/*DATA*/null", data, 1).encode("utf8")


def render_pdf(old_doc, new_doc, items, mapping, choices, notes=None, *, zotero=False):
    if not choices:
        raise ValueError("No approved moves. Review the report and save decisions.")
    added = []
    notes = notes or {}
    if not notes.keys() <= choices.keys():
        raise ValueError("Revision notes require a selected location.")
    positions = {}
    threads = []
    for row in items:
        if row["id"] not in choices:
            continue
        choice = choices[row["id"]]
        dest = row["options"][choice] if type(choice) is int else choice
        source_page = old_doc[row["page"] - 1]
        source = source_page.load_annot(row["xref"])
        thread = row.get("replies", [])
        if row["id"] in notes:
            text = notes[row["id"]]
            check_note(text)
            thread = replies.with_revision(thread, text)
        for i, part in enumerate(dest.get("parts", [dest])):
            p, rects = mapping.geometry(*part["span"])
            target_page = new_doc[p]
            result = pdfmarks.copy_mark(
                target_page, source, rects, continuation=bool(i)
            )
            comment = "" if i else row["comment"]
            fields = {}
            if zotero and not i:
                fields = pdfmarks.zotero_metadata(old_doc, source)
                fields.pop("skipped", None)
                pdfmarks.write_zotero_metadata(new_doc, result.xref, fields)
            added.append((p, result.xref, row["kind"], part["span"], comment, fields))
            if not i and thread:
                if p not in positions:
                    positions[p] = replies.NotePositions(target_page)
                replies.copy_replies(target_page, result, thread, positions[p])
                threads.append((p, result.xref, thread))
    content = new_doc.tobytes(deflate=True)
    with pdf.open(stream=content, filetype="pdf") as check:
        for page_idx, xref, kind, span, comment, fields in added:
            pg = check[page_idx]
            a = pg.load_annot(xref)
            if a.type[1] != kind or list(mapping.locate(page_idx, a.vertices)) != span:
                raise ValueError(
                    "Output geometry could not be verified. No file written."
                )
            if a.info.get("content", "") != comment:
                raise ValueError("Output comment changed. No file written.")
            if fields and pdfmarks.zotero_metadata(check, a) != fields:
                raise ValueError("Could not verify Zotero fields. No file written.")
        by_page = {}
        for page_idx, xref, expected_replies in threads:
            if page_idx not in by_page:
                by_page[page_idx] = replies.index_page(check[page_idx])
            if replies.descendants(by_page[page_idx], xref)[0] != expected_replies:
                raise ValueError("Could not verify the reply thread. No file written.")
    return content


def run(
    old_path, new_path, out, *, apply=False, decisions=None, images=True, zotero=False
):
    old_path, new_path, out = map(Path, (old_path, new_path, out))
    if out.exists():
        raise FileExistsError(f"Choose a new output path. Already exists: {out}")
    if out.suffix.lower() != (".pdf" if apply else ".html"):
        raise ValueError("Use a .pdf output for apply and a .html output for plan.")
    old_hash, new_hash = file_key(old_path), file_key(new_path)
    with ExitStack() as stack:
        old_doc = open_pdf(old_path, stack)
        new_doc = open_pdf(new_path, stack)
        items, mapping = analyze(old_doc, new_doc, images and not apply, zotero=zotero)
        if not items:
            raise ValueError(
                "No embedded annotations found. Export the PDF with annotations first."
            )
        key = plan_key(old_hash, new_hash, items)
        counts = Counter(row["status"] for row in items)
        if not apply:
            content = report(old_path.name, new_path.name, key, items)
        else:
            choices, notes = checked_choices(decisions, key, items, mapping, new_doc)
            content = render_pdf(
                old_doc, new_doc, items, mapping, choices, notes, zotero=zotero
            )
            if zotero:
                fields = [
                    r["zotero"] for r in items if r["id"] in choices and "zotero" in r
                ]
                counts["zotero_copied"] = sum(
                    "author" in f or "tags" in f for f in fields
                )
                counts["zotero_incomplete"] = sum("skipped" in f for f in fields)
            if notes:
                counts["revision_notes"] = len(notes)
            counts["written"] = len(choices)
            continuations = sum(
                "parts" in r["options"][choices[r["id"]]]
                for r in items
                if type(choices.get(r["id"])) is int
            )
            if continuations:
                counts["continuations"] = continuations
            reply_count = sum(
                len(row.get("replies", [])) for row in items if row["id"] in choices
            )
            if reply_count:
                counts["replies"] = reply_count
        if file_key(old_path) != old_hash or file_key(new_path) != new_hash:
            raise ValueError("An input changed during the run. Retry.")
        exclusive(out, content)
    return dict(counts)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", action="version", version=VERSION)
    sub = parser.add_subparsers(dest="action", required=True)
    sp = sub.add_parser("studio", help="Start the local browser studio")
    sp.add_argument(
        "--no-browser", action="store_true", help="Print the private link only"
    )
    for action in ("plan", "apply"):
        sp = sub.add_parser(action)
        sp.add_argument("old", type=Path, help="Annotated PDF")
        sp.add_argument("new", type=Path, help="Revised PDF")
        sp.add_argument("-o", "--out", required=True, type=Path, help="New output file")
        sp.add_argument(
            "--zotero",
            action="store_true",
            help="Include supported embedded Zotero tags and author names in this output",
        )
        if action == "plan":
            sp.add_argument(
                "--text-only", action="store_true", help="Omit embedded page crops"
            )
        else:
            pick = sp.add_mutually_exclusive_group(required=True)
            pick.add_argument(
                "--decisions", type=Path, help="Reviewed choices exported from HTML"
            )
            pick.add_argument(
                "--ready-only",
                action="store_true",
                help="Only exact, unambiguous suggestions",
            )
    sp = sub.add_parser("demo", help="Generate sample inputs and an offline review")
    sp.add_argument("folder", type=Path)
    sp.add_argument(
        "--zh", action="store_true", help="Use the Chinese version of the sample"
    )
    sample = sp.add_mutually_exclusive_group()
    sample.add_argument(
        "--ferry",
        action="store_true",
        help="Find a rewritten sentence in the local studio",
    )
    sample.add_argument(
        "--exhibition",
        action="store_true",
        help="Review a copied paragraph and an updated instruction",
    )
    sample.add_argument(
        "--birdwalk",
        action="store_true",
        help="Check four comments whose highlighted words stayed the same",
    )
    sample.add_argument(
        "--discussion",
        action="store_true",
        help="Include three linked replies in the sample",
    )
    sample.add_argument(
        "--page-break",
        action="store_true",
        help="Review a sentence split over two pages",
    )
    args = parser.parse_args()
    try:
        if args.action == "studio":
            if __package__:
                from .studio import launch
            else:
                from studio import launch
            return launch(args.no_browser)
        if args.action == "demo":
            if __package__:
                from .demo import create_demo
            else:
                from demo import create_demo

            old, new = create_demo(
                args.folder,
                chinese=args.zh,
                discussion=args.discussion,
                page_break=args.page_break,
                birdwalk=args.birdwalk,
                exhibition=args.exhibition,
                ferry=args.ferry,
            )
            args.out = args.folder / "review.html"
            counts = run(old, new, args.out)
        else:
            counts = run(
                args.old,
                args.new,
                args.out,
                apply=args.action == "apply",
                decisions=getattr(args, "decisions", None),
                images=not getattr(args, "text_only", False),
                zotero=args.zotero,
            )
        print(json.dumps(counts, sort_keys=True))
        print(args.out.resolve())
    except (ValueError, OSError, RuntimeError, pdf.FileDataError) as exc:
        print(f"MarginDrift: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
