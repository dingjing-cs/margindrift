"""Follow ordinary same-page PDF text replies. Keep groups and review states separate."""

from collections import defaultdict, deque

import pymupdf as pdf


def reply_fields(ann):
    info = ann.info
    return {
        key: info.get(key, "")
        for key in ("title", "content", "subject", "creationDate", "modDate")
    }


def collect_reply(ann, doc, links):
    """Return a reason for the review queue if the entry stays on its own."""
    kind, relation = doc.xref_get_key(ann.xref, "RT")
    if kind != "null" and (kind, relation) != ("name", "/R"):
        return "Grouped or unsupported annotation relationship"
    if any(doc.xref_get_key(ann.xref, k)[0] != "null" for k in ("State", "StateModel")):
        return "Review state is not a text reply"
    if ann.type[1] != "Text" or ann.flags & (
        pdf.PDF_ANNOT_IS_HIDDEN | pdf.PDF_ANNOT_IS_INVISIBLE | pdf.PDF_ANNOT_IS_NO_VIEW
    ):
        return "Unsupported reply format or visibility"
    fields = reply_fields(ann)
    if not fields["content"].strip():
        return "Reply has no plain text"
    links[ann.irt_xref].append((ann.xref, fields))
    return "Reply has no supported parent on this page"


def index_page(page):
    links = defaultdict(list)
    doc = page.parent
    for ann in page.annots():
        if ann.irt_xref:
            collect_reply(ann, doc, links)
    return links


def descendants(links, root):
    """Parent 0 denotes the markup. Other numbers are one-based reply positions."""
    queue = deque([(root, 0)])
    seen = set()
    entries = []
    while queue:
        xref, parent = queue.popleft()
        for child, fields in links.get(xref, ()):
            if child in seen or child == root:
                continue
            seen.add(child)
            entries.append({"parent": parent, **fields})
            queue.append((child, len(entries)))
    return entries, seen


def with_revision(entries, text):
    """Append a direct reply, keeping breadth-first parent references intact."""
    split = sum(entry["parent"] == 0 for entry in entries)
    note = {
        "parent": 0,
        "title": "Revision note",
        "subject": "MarginDrift",
        "content": text,
        "creationDate": "",
        "modDate": "",
    }
    result = entries[:split] + [note]
    for entry in entries[split:]:
        parent = entry["parent"]
        if parent > split:
            entry = {**entry, "parent": parent + 1}
        result.append(entry)
    return result


def same_thread(expected, actual):
    if expected == actual:
        return True
    if len(actual) != len(expected) + 1:
        return False
    # Recognize our own extra reply only if the complete original thread survives.
    at = sum(entry["parent"] == 0 for entry in expected)
    return actual == with_revision(expected, actual[at]["content"])


def join_threads(items, by_page, revision, existing):
    """Collapse transferable replies into the markup row that controls the move."""
    absorbed = set()
    unmerged = set()
    cached = {}
    for row in items:
        if "span" not in row:
            continue
        links = by_page.get(row["page"])
        if not links or row["xref"] not in links:
            continue
        replies, children = descendants(links, row["xref"])
        if row["status"] == "existing":
            page_no, xrefs = existing[row["xref"]]
            if page_no not in cached:
                cached[page_no] = index_page(revision[page_no])
            if not any(
                same_thread(replies, descendants(cached[page_no], x)[0]) for x in xrefs
            ):
                unmerged.update(children)
                continue
        if row["status"] == "ready":
            row.update(
                status="review", reason="Review the replies before moving this note"
            )
        row["replies"] = replies
        absorbed.update(children)
    for row in items:
        if row["xref"] in unmerged:
            row["reason"] = "Parent already present. Replies not merged"
    return [row for row in items if row["xref"] not in absorbed]


class NotePositions:
    """Place note icons near the margin for viewers that paint replies separately."""

    def __init__(self, page):
        width, height = page.cropbox.width, page.cropbox.height
        used = [pdf.Rect(b[:4]) for b in page.get_text("blocks")]
        used.extend(ann.rect for ann in page.annots())
        self.edge = max(1, width - 24)
        self.bottom = max(1, height - 24)
        self.free = []
        step = max(22, int(height / 256))
        for top in range(4, int(self.bottom) + 1, step):
            for left in (self.edge, 4):
                box = pdf.Rect(left, top, left + 20, top + 20)
                if not any(box.intersects(other) for other in used):
                    self.free.append((left, top))

    def take(self, y):
        if self.free:
            slot = min(self.free, key=lambda point: abs(point[1] - y))
            self.free.remove(slot)
            return slot
        # On a crowded page keep replies together at the edge.
        return (self.edge, max(1, min(y, self.bottom)))


def copy_replies(page, mark, replies, positions):
    parents = [mark.xref]
    y = mark.rect.y0
    for reply in replies:
        note = page.add_text_annot(positions.take(y), reply["content"])
        note.set_info(**{k: v for k, v in reply.items() if k != "parent"})
        note.set_irt_xref(parents[reply["parent"]])
        note.set_flags(pdf.PDF_ANNOT_IS_NO_ROTATE | pdf.PDF_ANNOT_IS_NO_ZOOM)
        note.update()
        parents.append(note.xref)
