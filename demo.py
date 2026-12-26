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


def discussion_example(page, parent, chinese=False):
    notes = (
        [
            ("小林", "我只收到了确认邮件。"),
            ("小周", "邮件末尾有取书码，可以出示给馆员。"),
            ("小许", "特藏阅览的要求不同，记得分开看。"),
        ]
        if chinese
        else [
            ("Alex", "We have one dry case left."),
            ("Sam", "Please reserve it for the north crew."),
            ("Robin", "The inlet station will bring its own."),
        ]
    )
    refs = [parent.xref]
    for i, (author, text) in enumerate(notes):
        note = page.add_text_annot((8, 90 + 24 * i), text)
        note.set_info(title=author)
        note.set_irt_xref(refs[1 if i == 1 else 0])
        note.update()
        refs.append(note.xref)


def library_guide(revised, discussion=False):
    """An original Chinese example with a deletion, a policy change and two page moves."""
    reading = [
        (
            "到馆取书",
            [
                "线上选书后，请等候馆员发送到馆通知。取书当天，先在",
                "入口处出示预约凭证，确认取书楼层和书架编号，再前往",
                "对应的取书区。离馆前请核对书名、册数和归还日期。",
            ],
            "预约凭证",
            "普通借阅可以直接出示手机上的二维码吗？",
        ),
        (
            "延长借期",
            [
                "普通图书到期前，读者可以在个人借阅页面申请一次续借。",
                "续借成功后，借期自动延长"
                + ("14" if revised else "7")
                + "天。如果已有其他读者预约",
                "该书，请按原定日期归还，以免影响后续读者的取书安排。",
            ],
            "7天",
            "日历提醒原来按一周设置，改版后要重新确认。",
        ),
        (
            "代还手续",
            [
                "委托他人代还成套资料前，请清点书册与随书附件。代还人",
                "到馆时需携带借阅卡"
                + ("" if revised else "和纸质回执")
                + "，交由值班馆员核实。",
                "办完手续后，原借阅人可以在个人页面查看归还记录。",
            ],
            "和纸质回执",
            "代还也要打印这张回执吗？",
        ),
    ]
    archive = [
        (
            "查阅特藏",
            [
                "申请查阅特藏资料时，请在预约表中注明研究用途和馆藏号。",
                "收到确认邮件后，请带上预约凭证和纸质回执，到特藏阅览室",
                "前台签到。工作人员会按照预约清单逐件取出所需资料。",
            ],
            "预约凭证",
            "特藏阅览室的预约单和普通取书码不同。",
        ),
        (
            "影像记录",
            [
                "阅览桌旁设有专用记录区。完成登记并向工作人员说明用途",
                "后，读者"
                + ("不" if revised else "")
                + "可以拍照留存。整理研究笔记时，请同时记下",
                "资料的馆藏号、册次和页码，方便下次到馆查阅原件。",
            ],
            "拍照留存",
            "原来可以拍照，出发前再核对一下。",
        ),
        (
            "离馆登记",
            [
                "本次查阅结束后，请按领取时的顺序整理资料。经工作人员",
                "逐项核对无误后，请到"
                + ("自助终端" if revised else "人工柜台")
                + "完成离馆登记。",
                "登记凭条将在当天闭馆前发送至读者的电子邮箱。",
            ],
            "人工柜台",
            "需要找馆员办理吗？",
        ),
    ]
    groups = [("普通借阅", reading), ("特藏阅览", archive)]
    with pdf.open() as doc:
        doc.set_metadata({"title": "林间图书馆 · 读者手册（虚构示例）"})
        for number, (title, sections) in enumerate(
            groups[::-1] if revised else groups, 1
        ):
            page = doc.new_page(width=510, height=660)
            ink = (0.10, 0.20, 0.24)
            pine = (0.05, 0.39, 0.36)
            page.draw_rect(pdf.Rect(0, 0, 510, 12), color=None, fill=pine)

            def line(y, text, size=13, color=ink, page=page):
                page.insert_text(
                    (42, y), text, fontname="china-s", fontsize=size, color=color
                )

            line(
                51,
                "林间图书馆　／　读者手册　　" + ("修订版" if revised else "初版"),
                12,
                pine,
            )
            line(103, title, 31)
            for index, (heading, body, quote, comment) in enumerate(sections):
                top = 158 + index * 150
                line(top, heading, 17, pine)
                for i, part in enumerate(body):
                    line(top + 31 + i * 23, part)
                if not revised:
                    quads = page.search_for(quote, quads=True)
                    if len(quads) != 1:
                        raise RuntimeError("Missing or ambiguous sample highlight")
                    mark = page.add_highlight_annot(quads)
                    mark.set_info(title="读者", content=comment)
                    mark.update()
                    if discussion and page.number == 0 and index == 0:
                        discussion_example(page, mark, chinese=True)
            page.draw_line((42, 590), (468, 590), color=pine, width=0.7)
            line(
                618,
                "虚构示例　　仅用于演示批注迁移　　　　　　　　　第"
                + str(number)
                + "页",
                11,
                pine,
            )
        return doc.tobytes(deflate=True, no_new_id=True)


def page_break_sheet(revised, chinese):
    """The same marked sentence is now interrupted by a page number."""
    if chinese:
        heading, first, second, after = (
            "林间图书馆　／　归还借阅设备",
            "归还录音设备时，请把充电线和防风罩",
            "一起装回收纳袋，交给一楼服务台。",
            "工作人员会当面核对设备清单。",
        )
        author, comment = "小周", "存储卡也要装回袋子里吗？"
        reviewer, reply = "小林", "存储卡留在设备里就好。"
    else:
        heading, first, second, after = (
            "WOODLAND LIBRARY  /  Equipment returns",
            "When returning a recorder, pack the cable and windscreen",
            "in the same bag and take it to the ground floor desk.",
            "The librarian will check the contents with you.",
        )
        author, comment = "Robin", "Should the memory card also go in the bag?"
        reviewer, reply = "Sam", "Please leave it in the recorder."
    with pdf.open() as doc:

        def line(y, text, heading=False):
            page.insert_text(
                (46, y),
                text,
                fontname="china-s" if chinese else "helv",
                fontsize=13 if heading else 15,
                color=(0.10, 0.44, 0.38) if heading else (0.1, 0.2, 0.2),
            )

        page = doc.new_page(width=512, height=640)
        line(507 if revised else 70, heading, True)
        line(551 if revised else 114, first)
        if revised:
            page.insert_text((252, 610), "1", fontsize=12)
            page = doc.new_page(width=512, height=640)
        line(64 if revised else 140, second)
        line(90 if revised else 166, after)
        if not revised:
            boxes = [page.search_for(part, quads=True)[0] for part in (first, second)]
            mark = page.add_highlight_annot(boxes)
            mark.set_info(title=author, content=comment)
            mark.update()
            note = page.add_text_annot((12, 110), reply)
            note.set_info(title=reviewer)
            note.set_irt_xref(mark.xref)
            note.update()
        return doc.tobytes(deflate=True, no_new_id=True)


def create_demo(folder, chinese=False, discussion=False, page_break=False):
    folder = Path(folder)
    folder.mkdir(exist_ok=True, parents=True)
    suffix = "-zh" if chinese else ""
    old, new = folder / f"notes{suffix}.pdf", folder / f"revision{suffix}.pdf"
    if any(p.exists() for p in (old, new, folder / "review.html")):
        raise FileExistsError("Use a new demo directory.")
    if page_break:
        for target, revised in [(old, False), (new, True)]:
            with target.open("xb") as out:
                out.write(page_break_sheet(revised, chinese))
        return old, new
    if chinese:
        for target, revised in [(old, False), (new, True)]:
            with target.open("xb") as out:
                out.write(library_guide(revised, discussion))
        return old, new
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
            if discussion and p == 0 and quote == "spare sensor":
                discussion_example(page, ann)
        with old.open("xb") as out:
            out.write(doc.tobytes())
    with new.open("xb") as out:
        out.write(sheet(True))
    return old, new
