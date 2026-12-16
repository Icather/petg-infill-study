"""Two focused, offline views for bracketed settings and alternate shapes."""

import json
from pathlib import Path

from build import read
from coupon_summary import NAMES, RULES, VIEWS
from coupons import TITLES
from figures_v2 import ART
from study import PN

HERE = Path(__file__).parent


def extra_data():
    boxes = {}
    for r in read("results/v2/intervals.csv"):
        a = boxes.setdefault(r["walls"] + "_" + r["density"], [])
        a.append(
            [
                PN[r["pattern"]],
                int(r["min_sec"]),
                float(r["min_pp"]),
                float(r["min_equivalent_pp"]),
                int(r["counts_open"]),
                int(r["all_roofs"]),
                *[
                    int(r[k])
                    for k in ("principal", "equivalent", "combined", "tail36", "principal_room")
                ],
            ]
        )
    assert len(boxes) == 792 and all(len(x) == 20 for x in boxes.values())
    specimen = {}
    for r in read("results/v2/coupons.csv"):
        scope = "_".join(r[k] for k in ("geometry", "height", "variant", "mode"))
        q = specimen.setdefault(scope, [])
        q.append(
            [
                PN[r["pattern"]],
                int(r["walls"]),
                int(r["density"]),
                int(r["seconds"]),
                float(r["grams"]),
                *[float(r[k]) for k in RULES],
            ]
        )
    assert len(specimen) == 78
    return dict(
        boxes=boxes, specimen=specimen, labels=TITLES, tests=NAMES, views=VIEWS, checks=list(RULES)
    )


def augment(text, early):
    menus = ""
    section = ""
    logic = ""
    if not early:
        menus = '<a href="#range">两图案之间</a><a href="#other">异形件</a>'
        section = (HERE / "extras_v2.html").read_text("utf-8-sig")
        for f in ("shape_6", "shape_12", "between_w6"):
            svg = (ART / (f + ".svg")).read_text("utf8")
            section = section.replace("@@" + f + "@@", svg[svg.index("<svg") :])
        obj = json.dumps(extra_data(), ensure_ascii=False, separators=(",", ":"), allow_nan=False)
        assert "</script" not in obj
        logic = (
            "(()=>{\nconst ext="
            + obj
            + ";\n"
            + (HERE / "extras_v2.js").read_text("utf-8-sig")
            + "\n})();"
        )
    return text.replace("@@MENU@@", menus).replace("@@EXTRA@@", section).replace("@@RANGE@@", logic)
