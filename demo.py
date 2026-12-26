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


TEAL = (0.04, 0.33, 0.32)
INK = (0.10, 0.19, 0.21)
GREY = (0.32, 0.42, 0.44)
LEMON = (0.99, 0.87, 0.47)
PALE = (0.86, 0.93, 0.89)

WALK_ZH = [
    (
        "集合",
        "观鸟活动",
        "本月的观鸟活动定在周六上午，遇到大雨顺延一周。",
        "周六",
        "周日",
        "周六带上望远镜。",
    ),
    (
        "路线",
        "水鸟调查",
        "参加水鸟调查的同伴，请在东门集合再沿河道前往观察点。",
        "东门",
        "北门",
        "从东门地铁站出来就到集合点。",
    ),
    (
        "器材",
        "借用登记",
        "请提前办理借用登记，每组最多可以领取2副望远镜。",
        "2副",
        "3副",
        "我们两个人可以各借一副。",
    ),
    (
        "记录",
        "观察卡",
        "本次活动结束前，请把观察卡交回服务台，保留现场照片。",
        "",
        "",
        "现场交纸质卡片。",
    ),
]
WALK_EN = [
    (
        "Arrival",
        "guided walk",
        "The guided walk starts on Saturday at the main visitor centre.",
        "Saturday",
        "Sunday",
        "Bring binoculars on Saturday.",
    ),
    (
        "Route",
        "shorebird count",
        "For the shorebird count, meet by the east gate beside the river path.",
        "east",
        "north",
        "Take the exit for the east gate.",
    ),
    (
        "Gear",
        "equipment desk",
        "At the equipment desk, groups may take 2 pairs of binoculars.",
        "2 pairs",
        "3 pairs",
        "Both of us can borrow a pair.",
    ),
    (
        "Notes",
        "record cards",
        "Leave your record cards at reception. Keep photos for the group.",
        "",
        "",
        "Return paper cards on site.",
    ),
]


def birdwalk_sheet(new, zh):
    """Illustrate why a location match cannot guarantee a current comment."""
    rows = WALK_ZH if zh else WALK_EN
    with pdf.open() as doc:
        p = doc.new_page(width=548, height=730)

        def label(x, y, value, size=13, color=INK, bold=False):
            latin = value.isascii()
            font = ("hebo" if bold else "helv") if latin else "china-s"
            p.insert_text((x, y), value, fontname=font, fontsize=size, color=color)

        p.draw_rect(pdf.Rect(0, 0, 548, 132), fill=TEAL, color=None)
        p.draw_circle((486, 75), 28, color=None, fill=LEMON)
        for x, y, w in [(442, 64, 16), (465, 83, 11), (498, 47, 7)]:
            for sign in [1, -1]:
                p.draw_bezier(
                    (x, y),
                    (x + sign * 2, y - w * 0.4),
                    (x + sign * w * 0.72, y - w * 0.6),
                    (x + sign * w, y - w * 0.5),
                    color=(1, 1, 1),
                    width=1.8,
                )
        label(34, 36, "RIVERBEND     /     FIELD NOTES     +     04", 10, LEMON, True)
        label(
            32,
            81,
            "河湾观鸟活动手册" if zh else "Birding at Riverbend",
            28,
            (1, 1, 1),
            True,
        )
        label(
            34,
            111,
            (("修订版" if new else "原版") + "    /    志愿者须知")
            if zh
            else ("Revision" if new else "Original") + "    /    Volunteer guide",
            12,
            (0.9, 1, 0.97),
        )
        for i, (section, quote, sentence, old, after, note) in enumerate(rows):
            y = 172 + i * 123
            p.draw_circle((46, y - 3), 13, fill=PALE, color=None)
            label(40, y, "0" + str(i + 1), 10, TEAL, True)
            label(73, y + 3, section, 16, TEAL, True)
            text = sentence.replace(old, after) if new and old else sentence
            label(34, y + 43, text, 15 if zh else 14)
            p.draw_line(
                (33, y + 83), (515, y + 83), color=(0.79, 0.84, 0.82), width=0.7
            )
            if not new:
                locs = [q for q in p.search_for(quote, quads=True) if q.rect.y0 > y + 8]
                (box,) = locs
                annot = p.add_highlight_annot([box])
                annot.set_info(content=note, title="备忘" if zh else "Note")
                annot.update()
        label(
            34,
            684,
            "虚构示例  ·  仅供练习" if zh else "Fictional passage for offline practice",
            11,
            GREY,
        )
        label(469, 684, "01  /  01", 11, TEAL, True)
        return doc.tobytes(no_new_id=True, deflate=True)


def exhibition_sheet(new, zh):
    """An old clause is copied elsewhere while the original is rewritten."""
    navy, paper, blue = (0.115, 0.153, 0.25), (1, 0.98, 0.94), (0.17, 0.25, 0.62)
    white, light = (1, 1, 1), (0.78, 0.79, 0.82)
    if zh:
        title = "折光摄影展交件手册"
        rooms = ("主展厅", "夜场放映")
        version = "修订版" if new else "第一版"
        tags = ("第六条", "第七条", "第十一条", "第十二条")
        headings = ("作品登记", "主展厅交件", "放映测试", "夜场交件")
        verb = "必须" if new else "可以"
        register = [
            "报名确认后，主展厅会向参展人寄送作品卡。",
            "如有多件作品，请为每一件填写独立的作品卡。",
            f"借用展架的团队，{verb}提前登记展架的数量和规格。",
            "请把借用信息和展位编号填在同一张表上。",
            "如需临时增加展架，请先联系现场器材组。",
        ]
        paper_list = [
            "交件时先核对作品编号，再检查外包装。检查完毕后，",
            "请把现场签收的作品清单放入档案袋，保留到撤展结束。",
            "返还时请带上档案袋，便于志愿者查找对应的展柜。",
        ]
        walk_in = [
            "交件时请先出示参展凭证，之后联系保管组。",
            "网站上可以查询作品交接的最终时间。",
            "如有问题，请联系主展厅现场工作人员。",
        ]
        screen = [
            "夜场放映的作品，请在开幕前一天到展厅试播。",
            "同一系列的照片按照文件名排序，片尾显示作者姓名。",
            "试播结束后，请取回自己的存储卡。",
        ]
        digital = [
            "夜场仅接收电子文件，请在当天核对放映顺序。",
            "离场前，把电子版作品清单发到夜场工作组，便于交班。",
            "值班人员按作品编号核对，撤展后统一归档。",
        ]
        marks = (
            ("提前登记", "到了现场再登记也来得及。"),
            ("作品清单", "夜场这一份交给小程保管。"),
        )
    else:
        title = "Refraction photo exhibition"
        rooms = ("Main gallery", "Evening screening")
        version = "Revised" if new else "Original"
        tags = ("A6)", "A7)", "B1)", "B2)")
        headings = ("Registration", "Gallery delivery", "Rehearsal", "Evening delivery")
        verb = "must" if new else "may"
        register = [
            "We will send you a display card when we accept your photographs.",
            "Complete a separate card for each print. If you need easels for",
            f"your installation, you {verb} register in advance to reserve the sizes",
            "and quantities you need. Please include your booth number.",
            "Ask the team about extra easels on arrival.",
        ]
        paper_list = [
            "Before leaving the venue, check the labels on the packages.",
            "Place your signed inventory sheet in the folder with your receipt.",
            "Bring the folder when you come back to collect the prints.",
        ]
        walk_in = [
            "Show your ticket to the gallery assistant at the entrance.",
            "Check the website for delivery times before you arrive.",
            "If you have questions, ask for the main gallery team.",
        ]
        screen = [
            "Test your slideshow in the evening room before opening day.",
            "The slides run in file name order, followed by a credit.",
            "Please take your memory card with you after the rehearsal.",
        ]
        digital = [
            "The evening room now accepts digital files only.",
            "Email your inventory sheet to the evening crew before closing.",
            "The host will check file names against the screening order.",
        ]
        marks = (
            ("register in advance", "We can wait until we arrive."),
            ("inventory sheet", "Sam keeps the copy for the evening screening."),
        )

    sections = [
        register,
        paper_list if new else walk_in,
        screen,
        digital if new else paper_list,
    ]
    with pdf.open() as doc:
        doc.set_metadata({"title": title})
        for i, room in enumerate(rooms):
            page = doc.new_page(width=544, height=672)

            def line(x, y, value, size, color=navy, bold=False, page=page):
                name = ("hebo" if bold else "helv") if value.isascii() else "china-s"
                page.insert_text(
                    (x, y), value, fontname=name, fontsize=size, color=color
                )

            page.draw_rect(page.rect, color=None, fill=paper)
            page.draw_rect((0, 0, 544, 137), color=None, fill=navy)
            page.draw_rect((404, 30, 491, 111), color=white, width=0.8)
            page.draw_circle((456, 61), 16, fill=(0.93, 0.38, 0.23), color=None)
            page.draw_polyline(
                [(414, 100), (435, 73), (456, 93), (466, 83), (482, 100)],
                closePath=True,
                color=None,
                fill=light,
            )
            line(36, 37, "REFRACTION    /    EXHIBITOR NOTES", 10, white, True)
            line(34, 85, title, 28 if zh else 24, white, True)
            line(36, 115, room + "  /  " + version, 12, white)
            for sec in range(2):
                j = 2 * i + sec
                y = 188 + sec * 238
                page.draw_rect((36, y - 19, 108, y + 6), color=None, fill=blue)
                line(
                    72 - len(tags[j]) * (6 if zh else 3.5),
                    y - 2,
                    tags[j],
                    12,
                    white,
                    True,
                )
                line(123, y, headings[j], 18, blue, True)
                for offset, words in enumerate(sections[j]):
                    line(36, y + 41 + 27 * offset, words, 15 if zh else 14)
            if not new:
                quote, comment = marks[i]
                (box,) = page.search_for(quote, quads=True)
                ann = page.add_highlight_annot([box])
                ann.set_info(title="参展笔记" if zh else "Exhibitor", content=comment)
                ann.update()
            page.draw_line((36, 606), (507, 606), color=light, width=1)
            line(
                36,
                635,
                "虚构展览  /  批注复核练习"
                if zh
                else "Fictional exhibition for review practice",
                11,
                (0.38, 0.38, 0.47),
            )
            line(456, 635, f"0{i + 1}  /  02", 11, blue, True)
        return doc.tobytes(deflate=True, no_new_id=True)


def ferry_sheet(new, zh):
    """The marked sentence was edited and both of its neighbors were replaced."""
    navy, sky = (0.08, 0.17, 0.32), (0.58, 0.87, 0.96)
    if zh:
        title = "白鹭湾夜航"
        intro = "本月夜航改用新的候船区。" if new else "请在出发前一天确认行程。"
        focus = (
            [
                "参加周末夜航的乘客，请在开船前三十分钟到北岸服务台",
                "出示手机上的电子船票，领取登船牌。",
            ]
            if new
            else [
                "参加周末夜航的乘客，请在开船前十分钟到南岸服务台",
                "出示手机上的电子船票，领取登船牌。",
            ]
        )
        tail = "行李可在码头寄存至当晚九点。" if new else "登船后请按票面编号入座。"
        note = "坐到南岸站，提前一刻钟到就行。"
    else:
        title = "Egret Bay at dusk"
        intro = (
            "The boarding area has moved."
            if new
            else "Check your booking before departure."
        )
        focus = [
            "On weekend sailings, show your mobile ticket at the",
            "north pier thirty minutes before departure to collect"
            if new
            else "south pier ten minutes before departure to collect",
            "your boarding pass.",
        ]
        tail = (
            "The lockers close at nine."
            if new
            else "Your ticket shows your seat number."
        )
        note = "Take the southbound bus and arrive 15 minutes early."
    with pdf.open() as doc:
        page = doc.new_page(width=520, height=465)

        def line(x, y, value, size, color=navy, bold=False):
            font = ("hebo" if bold else "helv") if value.isascii() else "china-s"
            page.insert_text((x, y), value, fontname=font, fontsize=size, color=color)

        page.draw_rect((0, 0, 520, 149), fill=navy, color=None)
        page.draw_circle((440, 60), 26, color=None, fill=LEMON)
        for i in range(3):
            page.draw_line(
                (367 + i * 9, 102 + i * 9),
                (482 - i * 9, 102 + i * 9),
                color=sky,
                width=2,
            )
        line(32, 38, "EGRET BAY     /     FERRY    07", 11, sky, True)
        line(30, 93, title, 29, (1, 1, 1), True)
        line(32, 124, "NEW EDITION" if new else "ORIGINAL", 11, LEMON, True)
        line(32, 193, intro, 15)
        for i, part in enumerate(focus):
            line(32, 242 + 28 * i, part, 16, navy, True)
        line(32, 349, tail, 15)
        page.draw_line((32, 400), (488, 400), color=sky)
        line(
            32,
            429,
            "虚构示例，供本机复核练习。"
            if zh
            else "Fictional route for review practice.",
            11,
            GREY,
        )
        if not new:
            boxes = [page.search_for(part, quads=True)[0] for part in focus]
            mark = page.add_highlight_annot(boxes)
            mark.set_info(title="行程备忘" if zh else "Travel notes", content=note)
            mark.update()
        return doc.tobytes(no_new_id=True, deflate=True)


def create_demo(
    folder,
    chinese=False,
    discussion=False,
    page_break=False,
    birdwalk=False,
    exhibition=False,
    ferry=False,
):
    folder = Path(folder)
    folder.mkdir(exist_ok=True, parents=True)
    suffix = "-zh" if chinese else ""
    old, new = folder / f"notes{suffix}.pdf", folder / f"revision{suffix}.pdf"
    if any(p.exists() for p in (old, new, folder / "review.html")):
        raise FileExistsError("Use a new demo directory.")
    if page_break or birdwalk or exhibition or ferry:
        generate = next(
            fn
            for selected, fn in (
                (ferry, ferry_sheet),
                (exhibition, exhibition_sheet),
                (birdwalk, birdwalk_sheet),
                (page_break, page_break_sheet),
            )
            if selected
        )
        for target, revised in [(old, False), (new, True)]:
            with target.open("xb") as out:
                out.write(generate(revised, chinese))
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
