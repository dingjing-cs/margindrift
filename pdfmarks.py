"""Extract horizontal PDF markup and turn normalized offsets back into rectangles."""

import json
import re
import unicodedata
from bisect import bisect_left
from dataclasses import dataclass
from itertools import groupby

import pymupdf as pdf

SUPPORTED = {
    "Highlight": "add_highlight_annot",
    "Underline": "add_underline_annot",
    "Squiggly": "add_squiggly_annot",
    "StrikeOut": "add_strikeout_annot",
}

NON_MARKS = (pdf.PDF_ANNOT_LINK, pdf.PDF_ANNOT_POPUP, pdf.PDF_ANNOT_WIDGET)
HIDDEN = pdf.PDF_ANNOT_IS_HIDDEN | pdf.PDF_ANNOT_IS_INVISIBLE | pdf.PDF_ANNOT_IS_NO_VIEW

# Examples: A4b), 3.1.4, 第十二条. Bare line numbers are not enough.
LINE_LABEL = re.compile(
    r"^[-–•∗●◦○]?\s*("
    r"(?:[A-Z]\d|\d)[A-Za-z0-9]{0,9}\+{0,9}\)(?=\s|$)"
    # A single decimal point frequently belongs to a measurement in a table.
    r"|[1-9]\d{0,2}(?:\.\d{1,3}){2,5}(?=[:\s)]|$)"
    r"|第[〇零一二三四五六七八九十百千万\d]{1,8}[条款节])"
)


def mark_refs(doc, page_no):
    """Count the same kinds as Page.annots without loading inline entries by xref 0."""
    return (x for x, kind, *_ in doc.page_annot_xrefs(page_no) if kind not in NON_MARKS)


def index_inline_marks(doc):
    """Give inline dictionaries ordinary object numbers in this working copy.

    Some writers mix indirect references and dictionaries in /Annots.
    PyMuPDF can enumerate both but Page.load_annot(0) cannot address a
    direct dictionary. Keep original objects, order and nested references.
    """
    mu = pdf.mupdf
    for page_no in range(len(doc)):
        if 0 not in mark_refs(doc, page_no):
            continue
        native = mu.pdf_document_from_fz_document(doc.this)
        page = mu.pdf_lookup_page_obj(native, page_no)
        annots = mu.pdf_dict_gets(page, "Annots")
        for i in range(mu.pdf_array_len(annots)):
            item = mu.pdf_array_get(annots, i)
            if mu.pdf_is_indirect(item) or not mu.pdf_is_dict(item):
                continue
            subtype = mu.pdf_to_name(mu.pdf_dict_gets(item, "Subtype"))
            if subtype and subtype not in ("Link", "Widget", "Popup"):
                mu.pdf_array_put(annots, i, mu.pdf_add_object(native, item))
        if 0 in mark_refs(doc, page_no):
            raise ValueError(f"Cannot read an inline annotation on page {page_no + 1}.")


def east_asian(ch):
    return unicodedata.east_asian_width(ch) in ("W", "F")


@dataclass(frozen=True, slots=True)
class Glyph:
    page: int
    line: int
    text: str
    box: tuple
    horizontal: bool
    space: bool


class TextMap:
    def __init__(self, document):
        self.starts = []
        self._centers = {}
        self._hyphens = {}
        self.glyphs = []
        self.text = ""
        chars = []
        line_id = 0
        for page in document:
            self.starts.append(len(chars))
            flags = pdf.TEXTFLAGS_RAWDICT & ~pdf.TEXT_PRESERVE_IMAGES
            for block in page.get_text("rawdict", flags=flags)["blocks"]:
                lines = block.get("lines", [])
                for line_no, line in enumerate(lines):
                    line_id += 1
                    horizontal = (
                        abs(line["dir"][0] - 1) < 0.002 and abs(line["dir"][1]) < 0.01
                    )
                    raw = [c for s in line["spans"] for c in s.get("chars", [])]
                    space = True
                    for n, c in enumerate(raw):
                        ch = c["c"]
                        if ch.isspace():
                            space = True
                            continue
                        if ch in ("\u00ad", "\u200b", "\ufeff"):
                            continue
                        if (
                            n == len(raw) - 1
                            and line_no + 1 < len(lines)
                            and ch in ("-", "\u2010")
                        ):
                            # Treat only a lowercase word continuation as discretionary.
                            next_line = lines[line_no + 1]
                            following = next(
                                (
                                    c2["c"]
                                    for s in next_line["spans"]
                                    for c2 in s["chars"]
                                    if not c2["c"].isspace()
                                ),
                                "",
                            )
                            if n and raw[n - 1]["c"].isalpha() and following.islower():
                                # Matching ignores this glyph. Keep its ink when
                                # a selection actually continues onto the next line.
                                self._hyphens[len(chars)] = (ch, tuple(c["bbox"]))
                                continue
                        normalized = unicodedata.normalize("NFKC", ch)
                        glyph = Glyph(
                            page.number,
                            line_id,
                            ch,
                            tuple(c["bbox"]),
                            horizontal,
                            space,
                        )
                        for unit in normalized:
                            if not unit.isspace():
                                chars.append(unit)
                                self.glyphs.append(glyph)
                        space = False
        self.text = "".join(chars)
        self.starts.append(len(chars))

    def read(self, a, b):
        parts = []
        last = None
        start = max(a, 0)
        for i, g in enumerate(self.glyphs[start:b], start):
            if g is last:
                continue
            if parts and i in self._hyphens:
                # Preserve the printed hyphen so a possible change of meaning
                # (e.g. re-sign vs resign) remains visible for review.
                parts.append(self._hyphens[i][0])
            # A physical line break between CJK glyphs is not a word boundary.
            elif (
                g.space
                and parts
                and not (
                    g.line != last.line
                    and east_asian(g.text[0])
                    and east_asian(last.text[-1])
                )
            ):
                parts.append(" ")
            parts.append(g.text)
            last = g
        return "".join(parts)

    def geometry(self, start, end):
        if not (0 <= start < end <= len(self.text)):
            raise ValueError("Invalid text range")
        glyphs = self.glyphs[start:end]
        page = glyphs[0].page
        if glyphs[-1].page != page:
            raise ValueError("Selection crosses a page break")
        if not all(g.horizontal for g in glyphs):
            raise ValueError("Non-horizontal text")
        if any("\ufffd" in g.text for g in glyphs):
            raise ValueError("Unmapped character in PDF")
        if (start and self.glyphs[start - 1] is glyphs[0]) or (
            end < len(self.text) and self.glyphs[end] is glyphs[-1]
        ):
            raise ValueError("Selection splits a ligature")
        rects = []
        pos = start
        for _, line in groupby(glyphs, key=lambda g: g.line):
            box = pdf.Rect()
            for g in line:
                box |= pdf.Rect(g.box)
                pos += 1
            if pos < end and pos in self._hyphens:
                box |= pdf.Rect(self._hyphens[pos][1])
            if box.is_empty or box.is_infinite:
                raise ValueError("Empty text geometry")
            rects.append(box)
        return page, rects

    def destination_ranges(self, doc, start, end, source):
        """Allow a single page break when both pieces recover the old text.

        The only removable material is a separate physical page number in
        the bottom margin. This is a proposal for review, never a default.
        """
        page = self.glyphs[start].page
        last = self.glyphs[end - 1].page
        if last == page:
            return [[start, end]]
        stop = self.starts[page + 1]
        cut = stop
        error = "Selection crosses a page break"
        if last != page + 1:
            raise ValueError(error)
        if self.text[start:end] != source:
            label = str(page + 1)
            cut -= len(label)
            if (
                cut <= start
                or self.text[cut:stop] != label
                or self.glyphs[cut - 1].line == self.glyphs[cut].line
                or self.glyphs[cut].line != self.glyphs[stop - 1].line
                or self.glyphs[cut].box[1] < 0.90 * doc[page].cropbox.height
                or self.text[start:cut] + self.text[stop:end] != source
            ):
                raise ValueError(error)
        if min(cut - start, end - stop) < 3:
            raise ValueError(error)
        return [[start, cut], [stop, end]]

    def locate(self, page_no, vertices):
        if not vertices or len(vertices) % 4:
            raise ValueError("Missing markup quads")
        boxes = []
        for i in range(0, len(vertices), 4):
            quad = pdf.Quad(vertices[i : i + 4])
            bounds = quad.rect
            if bounds.is_empty or bounds.is_infinite or not quad.is_convex:
                raise ValueError("Skewed annotation")
            if quad == bounds.quad:
                boxes.append(bounds)
                continue
            # Search highlights spanning different font runs may have slightly
            # sloping edges. Do not count glyphs in the empty corners.
            top, bottom = (quad.ul, quad.ur), (quad.ll, quad.lr)
            if any(
                l.x >= r.x or abs(l.y - r.y) > bounds.height / 2
                for l, r in (top, bottom)
            ) or any(u.y >= v.y for u, v in zip(top, bottom)):
                raise ValueError("Skewed annotation")
            boxes.append(quad)
        return self.coverage(page_no, boxes)

    def coverage(self, page_no, boxes):
        # Keep a small working set of y-sorted indexes. The same document
        # may have marks on every page, but most reads are in page order.
        # PDF rectangles include top/left and exclude bottom/right edges.
        if page_no not in self._centers:
            if len(self._centers) >= 16:
                del self._centers[next(iter(self._centers))]
            lo, hi = self.starts[page_no : page_no + 2]
            centers = []
            for k in range(lo, hi):
                x0, y0, x1, y1 = self.glyphs[k].box
                centers.append(((y0 + y1) / 2, (x0 + x1) / 2, k))
            centers.sort()
            self._centers[page_no] = centers
        centers = self._centers[page_no]
        indices = set()
        for shape in boxes:
            tilted = isinstance(shape, pdf.Quad)
            rect = shape.rect if tilted else shape
            first = bisect_left(centers, (rect.y0,))
            last = bisect_left(centers, (rect.y1,))
            line = None
            for y, x, k in centers[first:last]:
                if rect.x0 <= x < rect.x1:
                    if tilted and pdf.Point(x, y) not in shape:
                        continue
                    if line is not None and self.glyphs[k].line != line:
                        raise ValueError(
                            "One markup rectangle overlaps multiple text lines"
                        )
                    line = self.glyphs[k].line
                    indices.add(k)
            if line is None:
                raise ValueError("No selectable text under the markup")
        positions = sorted(indices)
        if not positions:
            raise ValueError("No selectable text under the markup")
        if positions[-1] - positions[0] + 1 != len(positions):
            raise ValueError("Discontinuous selection")
        start, end = positions[0], positions[-1] + 1
        self.geometry(start, end)
        return start, end

    def line_label(self, pos):
        """Nearest printed label in the preceding 96 characters on this page."""
        page = self.glyphs[pos].page
        end = pos
        for i in range(pos - 1, max(self.starts[page], pos - 96) - 1, -1):
            if i and self.glyphs[i - 1].line == self.glyphs[i].line:
                continue
            prefix = self.read(i, min(i + 28, end))
            match = LINE_LABEL.match(prefix)
            # A selection can start mid-token, e.g. inside 1.2.3kg.
            if match and not (
                match.end() == len(prefix)
                and end == pos
                and self.glyphs[pos].line == self.glyphs[i].line
                and not self.glyphs[pos].space
                and not match[1].startswith("第")
            ):
                return match[1]
            end = i
        return None

    def snippet(self, a, b):
        page = self.glyphs[a].page
        lo, hi = self.starts[page : page + 2]
        left, right = max(lo, a - 54), min(hi, b + 54)

        def inside_word(i):
            before, after = self.glyphs[i - 1], self.glyphs[i]
            return (
                not after.space
                and before.text[-1].isalnum()
                and after.text[0].isalnum()
                and not east_asian(before.text[-1])
                and not east_asian(after.text[0])
            )

        # Finish partial words at the edges without pulling in a long URL.
        while left > max(lo, a - 72) and inside_word(left):
            left -= 1
        while right < min(hi, b + 72) and inside_word(right):
            right += 1
        return [self.read(left, a), self.read(a, b), self.read(b, right)]


def zotero_metadata(doc, mark):
    """Only the two text fields used by the Zotero reader. Never clone IDs."""
    if mark.type[1] not in ("Highlight", "Underline") or mark.flags & HIDDEN:
        return {}

    def plain(value, limit):
        return (
            isinstance(value, str)
            and 0 < len(value) <= limit
            and bool(value.strip())
            and not re.search(r"[\x00-\x1f\x7f-\x9f\ud800-\udfff]", value)
        )

    result = {}
    kind, author = doc.xref_get_key(mark.xref, "Zotero:AuthorName")
    if kind == "string" and author == "":
        pass
    elif kind == "string" and plain(author, 256) and author == mark.info.get("title"):
        result["author"] = author
    elif kind != "null":
        result["skipped"] = True
    kind, raw = doc.xref_get_key(mark.xref, "Zotero:Tags")
    if kind != "null":
        tags = None
        if kind == "string" and len(raw) <= 8192:
            try:
                tags = json.loads(raw)
            except (ValueError, RecursionError):
                pass
        if (
            isinstance(tags, list)
            and len(tags) <= 64
            and all(plain(t, 128) for t in tags)
        ):
            if tags:
                result["tags"] = tags
        else:
            result["skipped"] = True
    return result


def write_zotero_metadata(doc, xref, fields):
    """Write fresh PDF strings. No raw PDF syntax comes from the source."""

    def put(name, text):
        value = "<FEFF" + text.encode("utf-16-be").hex() + ">"
        doc.xref_set_key(xref, name, value)

    if "author" in fields:
        put("Zotero:AuthorName", fields["author"])
    if "tags" in fields:
        put(
            "Zotero:Tags",
            json.dumps(fields["tags"], ensure_ascii=False, separators=(",", ":")),
        )


def copy_mark(page, source, rectangles, *, continuation=False):
    method = getattr(page, SUPPORTED[source.type[1]])
    result = method(quads=[r.quad for r in rectangles])
    info = source.info
    result.set_info(
        content="" if continuation else info.get("content", ""),
        title=info.get("title", ""),
        subject=info.get("subject", ""),
        creationDate=info.get("creationDate", ""),
        modDate=info.get("modDate", ""),
    )
    color = source.colors.get("stroke")
    if color:
        result.set_colors(stroke=color)
    if 0 <= source.opacity <= 1:
        result.set_opacity(source.opacity)
    result.update()
    return result
