"""Generate two tiny original field notes for offline practice."""

from io import BytesIO
from pathlib import Path

import pymupdf as pdf
from reportlab.lib.colors import HexColor
from reportlab.lib.utils import simpleSplit
from reportlab.pdfgen.canvas import Canvas

NORTH = "At North Pier, the morning crew logs the surface temperature before the tide turns. The spare sensor stays in the dry case until the team finishes the return trip."
SOUTH = "The Southern Inlet station uses the spare sensor to check salt drift after each storm. Inspect the red seal and record the instrument number on the return sheet."
TIME = "To reduce drift during a cold start, leave the instrument below the water line for 8 minutes before taking a reading. Repeat the procedure after replacing the battery."
NOTE = "If the outer dock is closed, move the sampling basket to the service ramp and mark the site as provisional in the shore log."
MOVE = "For evening visits, ask the harbor office for the amber signal key before departure. Leave it in the lockbox once both crews have returned."
EXTRA = "Seawater can leave a thin film on the optical window. Use a clean cloth and fresh water. Log scratches before powering up the logger."
START = "Both teams use the same equipment checklist. Read the station note before unpacking a sensor. Keep the serial number visible while taking a reference photograph."


def sheet(revised):
    sections = (
        [
            ("Before launch", [("Shared checklist", START), ("Optics", EXTRA)]),
            ("Southern Inlet", [("Salinity check", SOUTH), ("Evening visits", MOVE)]),
            (
                "North Pier",
                [
                    ("Morning visits", NORTH),
                    ("Cold starts", TIME.replace("8 minutes", "12 minutes")),
                ],
            ),
        ]
        if revised
        else [
            (
                "North Pier",
                [("Morning visits", NORTH), ("Cold starts", TIME), ("Access", NOTE)],
            ),
            ("Southern Inlet", [("Salinity check", SOUTH), ("Evening visits", MOVE)]),
        ]
    )
    buf = BytesIO()
    canvas = Canvas(buf, pagesize=(510, 660), invariant=1)
    canvas.setTitle("Station handbook")
    for n, (title, items) in enumerate(sections, 1):
        canvas.setFillColor(HexColor("#124e4d"))
        canvas.rect(0, 644, 510, 16, fill=True, stroke=False)
        canvas.setFont("Helvetica-Bold", 11)
        canvas.drawString(44, 600, "North Channel   /   Station handbook")
        canvas.drawRightString(466, 600, "Field edition " + ("2" if revised else "1"))
        canvas.setFont("Times-Bold", 34)
        canvas.drawString(44, 534, title)
        canvas.setStrokeColor(HexColor("#97b4b0"))
        canvas.line(44, 509, 466, 509)
        y = 466
        for heading, body in items:
            canvas.setFillColor(HexColor("#124e4d"))
            canvas.setFont("Helvetica-Bold", 14)
            canvas.drawString(44, y, heading)
            canvas.setFillColor(HexColor("#23333a"))
            canvas.setFont("Times-Roman", 13)
            y -= 24
            for line in simpleSplit(body, "Times-Roman", 13, 414):
                canvas.drawString(44, y, line)
                y -= 18
            y -= 37
        canvas.setFont("Helvetica", 10)
        canvas.drawString(44, 36, "Operations notebook")
        canvas.drawRightString(466, 36, str(n))
        canvas.showPage()
    canvas.save()
    return buf.getvalue()


def create_demo(folder):
    folder = Path(folder)
    folder.mkdir(exist_ok=True, parents=True)
    old, new = folder / "notes.pdf", folder / "revision.pdf"
    if any(p.exists() for p in (old, new, folder / "review.html")):
        raise FileExistsError("Use a new demo directory.")
    with pdf.open(stream=sheet(False), filetype="pdf") as doc:
        for p, quote, kind, note in [
            (0, "spare sensor", "highlight", "Pack a dry case for this unit."),
            (
                0,
                "8 minutes",
                "underline",
                "Check the waiting period against the latest revision.",
            ),
            (
                0,
                "sampling basket",
                "strikeout",
                "Ask the shore team whether this is still needed.",
            ),
            (
                1,
                "spare sensor",
                "highlight",
                "Different station. Confirm salt calibration here.",
            ),
            (
                1,
                "amber signal key",
                "squiggly",
                "Collect this before the evening shift.",
            ),
        ]:
            page = doc[p]
            boxes = page.search_for(quote, quads=True)
            if not boxes:
                raise RuntimeError("Demo text missing")
            ann = getattr(page, f"add_{kind}_annot")(boxes)
            ann.set_info(title="Field team", content=note)
            ann.update()
        with old.open("xb") as out:
            out.write(doc.tobytes())
    with new.open("xb") as out:
        out.write(sheet(True))
    return old, new
