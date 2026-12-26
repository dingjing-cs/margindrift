"""Reproduce a synthetic 200-page studio comparison. No browser or network."""

import argparse
import ctypes
import hashlib
import json
import random
import struct
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

import pymupdf as pdf

from studio import process

PHRASES = ("forest patch", "river bank", "weather data", "survey route", "field notes")
VOCABULARY = (
    "after close inspection white large rocks reflect water around small "
    "pond along well marked shoreline near pass north south east west "
    "many old young trees before sunrise shallow quiet lagoon bay "
    "migratory birds seldom visit rare species seen under shelter "
    "returning back two four more some groups observe watch carefully "
    "from viewing tower surrounding nearby river channel main trail "
    "outcrop side cliff daily record notes track wildlife activity using "
    "thermal optics distant point from bridge samples survey line marked "
    "beach each volunteer collects quiet morning evening sessions "
    "sediment sand island eastern reaches record counts return to the "
    "other team by noon bring a jacket if rain continues into sunny "
    "afternoon previous log reflects range total number per route "
    "available during season nests tides winds pines meadow bend basin "
    "valley marsh low clouds cleared toward midday"
)
WORDS = VOCABULARY.split()
PAGES, MARKS = 200, 500


def make(root, pages, marks, repeated):
    selected = sorted((i * pages * 5) // marks for i in range(marks))
    assert len(set(selected)) == marks
    for rev in [False, True]:
        with pdf.open() as doc:
            for j in range(pages):
                p = doc.new_page(width=570, height=735)
                original = (j + pages // 3) % pages if rev else j
                p.insert_text(
                    (38, 32), f"RIVER COUNT    /    No. {original:04d}", fontsize=10
                )
                for k in range(5):
                    block = original * 5 + k
                    rnd = random.Random(55900 + block)
                    rows = [" ".join(rnd.choices(WORDS, k=12)) for _ in range(8)]
                    label = PHRASES[k] + ("" if repeated else f" B{block:04d}")
                    rows[3] = rows[3][:19] + " " + label + " " + rows[3][-20:]
                    assert all(
                        pdf.get_text_length(line, fontsize=9) < 500 for line in rows
                    )
                    p.insert_text(
                        (38, 67 + 128 * k), "\n".join(rows), fontsize=9, lineheight=1.45
                    )
                    if not rev and block in selected:
                        boxes = [
                            b
                            for b in p.search_for(label)
                            if abs(b.y1 - (67 + k * 128 + 39)) < 8
                        ]
                        assert len(boxes) == 1, (j, k, len(boxes))
                        ann = p.add_highlight_annot(boxes)
                        ann.set_info(content=str(block))
                        ann.update()
                p.insert_text((277, 713), str(j + 1), fontsize=9)
            with (root / ("b.pdf" if rev else "a.pdf")).open("xb") as out:
                out.write(doc.tobytes(deflate=True, no_new_id=True))


def peak_mb():
    if sys.platform == "win32":

        class Mem(ctypes.Structure):
            _fields_ = [
                ("size", ctypes.c_ulong),
                ("faults", ctypes.c_ulong),
                ("peak", ctypes.c_size_t),
                ("other", ctypes.c_size_t * 8),
            ]

        memory = Mem()
        memory.size = ctypes.sizeof(Mem)
        assert ctypes.windll.psapi.GetProcessMemoryInfo(
            ctypes.c_void_p(-1), ctypes.byref(memory), memory.size
        )
        return round(memory.peak / 1024**2, 1)
    import resource

    units = 1024**2 if sys.platform == "darwin" else 1024
    return round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / units, 1)


def measure(action):
    # A fresh process for each stage keeps the peak working sets separate.
    a, b = Path("a.pdf"), Path("b.pdf")
    body = (
        struct.pack(">II", a.stat().st_size, b.stat().st_size)
        + a.read_bytes()
        + b.read_bytes()
    )
    choices = Path("choices.json")
    if action == "apply":
        body += choices.read_bytes()
    started = time.perf_counter()
    result = process(body, "/" + action)
    metrics = {
        "action": action,
        "PyMuPDF": pdf.VersionBind,
        "seconds": round(time.perf_counter() - started, 3),
        "peak_MiB": peak_mb(),
        "response_bytes": len(result),
    }
    if action == "text":
        data = json.loads(result)
        items = data["items"]
        assert len(items) == MARKS
        metrics["status"] = dict(Counter(r["status"] for r in items))
        metrics["response_sha256"] = hashlib.sha256(result).hexdigest()
        picked = {r["id"]: 0 for r in items if r["status"] == "ready"}
        with choices.open("x", encoding="utf8") as out:
            json.dump({"plan": data["plan"], "choices": picked}, out)
    else:
        with pdf.open(stream=result, filetype="pdf") as doc:
            landed = [
                (p.number, int(a.info["content"]), a.vertices)
                for p in doc
                for a in p.annots()
            ]
        metrics["written"] = len(landed)
        assert len(landed) == len(json.loads(choices.read_bytes())["choices"])
        assert all(p == (block // 5 - PAGES // 3) % PAGES for p, block, _ in landed)
        metrics["geometry_sha256"] = hashlib.sha256(
            json.dumps(landed).encode()
        ).hexdigest()
    print(json.dumps(metrics), flush=True)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without -O to retain the checks.")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--unique", action="store_true", help="Give each phrase a distinct identifier."
    )
    parser.add_argument("--worker", choices=("text", "apply"), help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.worker:
        measure(args.worker)
    else:
        with TemporaryDirectory() as temp:
            print(
                "Unique identifiers" if args.unique else "Repeated phrases", flush=True
            )
            make(Path(temp), PAGES, MARKS, not args.unique)
            for mode in ("text", "apply"):
                subprocess.run(
                    [
                        sys.executable,
                        "-B",
                        str(Path(__file__).resolve()),
                        "--worker",
                        mode,
                    ],
                    cwd=temp,
                    check=True,
                )
