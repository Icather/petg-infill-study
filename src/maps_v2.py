"""Maps on actual slice planes, normalized at equal applied force. No bitmap resampling."""

import argparse
import csv
from pathlib import Path

import numpy as np

from all_patterns import LABELS
from dense_cases import DATA
from figures_v2 import ART, INK, MUTE, NAVY, PAPER, RUST, TEAL, TINT, Svg
from slice_cases import key

SOLID = [
    (1, 100, "hilbertcurve"),
    (6, 100, "hilbertcurve"),
    (6, 100, "zig-zag"),
    (6, 100, "concentric"),
]
SPARSE = [(6, 25, "grid"), (6, 25, "triangles"), (6, 25, "hilbertcurve")]
SCALE = [
    "#243e65",
    "#176687",
    "#27938e",
    "#6fb899",
    "#accea1",
    "#ebde9e",
    "#f6c979",
    "#ec9b54",
    "#e07540",
    "#c85328",
    "#ae3723",
    "#7f2835",
    "#571f36",
]


def pixels(q, box, arr, mask, lo, hi):
    x, y, w, h = box
    nz, nx = arr.shape
    dx = w / nx
    dy = h / nz
    ids = np.floor((arr - lo) / (hi - lo) * len(SCALE)).astype(int).clip(0, len(SCALE) - 1)
    ids[mask < 0.05] = -1
    q.add('<g shape-rendering="crispEdges">')
    q.rect(x, y, w, h, "#f0f4f6")
    for j, col in enumerate(SCALE):
        if not (ids == j).any():
            continue
        paths = []
        for z, layer in enumerate(ids[::-1]):
            ok = layer == j
            di = np.flatnonzero(np.diff(np.r_[0, ok, 0]))
            for a, b in zip(di[::2], di[1::2]):
                paths.append(
                    f"M{x + a * dx:.2f},{y + z * dy:.2f}h{(b - a) * dx:.2f}v{dy:.2f}h{(a - b) * dx:.2f}Z"
                )
        q.add('<path fill="' + col + '" d="' + "".join(paths) + '"/>')
    q.add("</g>")


def samples(rows, name, plane, field):
    vals = [r for r in rows if r["case"] == name and r["plane"] == plane and r["variable"] == field]
    vals.sort(key=lambda r: int(r["row"]))
    assert [int(v["row"]) for v in vals] == list(range(len(vals)))
    return np.array(
        [[float(v["v" + str(i)]) for i in range(80 if plane == "xy" else 60)] for v in vals]
    )


def maps(rows, pieces, settings, sh="beam"):
    n = len(settings)
    h = 12 if sh == "beam" else 6
    high = n == 4
    low, highval = (0.8, 1.84) if high else (0, 5.2)
    title = "等拉力下，正主应力集中在哪里"
    offset = round(798 if high else 923) - (82 if h == 6 and high else 110 if h == 6 else 0)
    q = Svg(1500, offset + 156, title)
    q.header(
        "05   /   STRESS FIELD",
        title,
        f"{h} mm 厚梁 · {settings[0][1]}% 名义密度 · 颜色为局部正最大主应力与无孔梁名义拉应力之比 · 本图各列用同一色标",
    )
    start = 39
    pitch = 1420 / n
    width = pitch - 28
    height = width * 0.75
    y0 = 228
    y1 = 285 + height
    secH = width * h / 24
    q.txt(
        40,
        157,
        "俯视图取中间层上方 0.1 mm，横向为 X，范围 32 × 24 mm。下图垂直于 X，取 X = 0.2 mm。",
        17,
        MUTE,
    )
    for i, k in enumerate(settings):
        name = key((sh, *k, 1))
        x = start + i * pitch + 9
        color = RUST if k[2] == "hilbertcurve" else TEAL if k[2] == "concentric" else INK
        q.txt(x, 201, f"{k[0]} 圈墙 · {LABELS[k[2]]}", 22, color, 700)
        for plane, box in (("xy", (x, y0, width, height)), ("yz", (x, y1, width, secH))):
            st = samples(rows, name, plane, "sigma1")
            mask = samples(rows, name, plane, "fraction")
            pixels(q, box, st, mask, low, highval)
        q.txt(x, y1 - 14, "横截面   Y × Z", 15, MUTE, 500)
        match = [r for r in pieces if r["case"] == name and r["mode"] == "x"]
        wall = next(float(r["sigma1_q99"]) for r in match if r["role"] == "wall")
        bulk = next(float(r["sigma1_q99"]) for r in match if r["role"] == "infill")
        q.txt(
            x,
            y1 + secH + 31,
            f"侧墙 Q99   {wall:.2f} 倍    /    内芯   {bulk:.2f} 倍",
            16,
            INK,
            600,
        )
    left = 52
    for i, s in enumerate(SCALE):
        q.rect(left + i * 53, offset, 53, 17, s)
    for n0, d in [
        (0, f"≤{low:.1f}"),
        (3.25, f"{low + 0.25 * (highval - low):.2f}"),
        (6.5, f"{(low + highval) / 2:.2f}"),
        (9.75, f"{low + 0.75 * (highval - low):.2f}"),
        (13, f"≥{highval:.2f}"),
    ]:
        q.txt(left + n0 * 53, offset + 43, d, 15, INK, 500, "middle")
    q.txt(835, offset + 14, "浅灰留空区的指令体积分数低于 5%，仅在绘图时隐藏。", 17, MUTE)
    q.txt(835, offset + 44, "Q99 在中央 32 mm 整个体积内按角色加权，非单个截面。", 17, MUTE)
    q.footer(
        "三维线弹性结果 · 颜色反映应力集中，无法由此确定裂纹最先出现的位置。不同密度的图使用不同色标。"
    )
    return q.output()


def energy(pieces, sh="beam"):
    h = 12 if sh == "beam" else 6
    title = "侧墙、内芯和顶底层各承担多少弹性能"
    q = Svg(1450, 860, title)
    q.header(
        "06   /   WALLS AND INFILL",
        title,
        f"{h} mm 厚梁 · 100% 稀疏填充 · 同一实物按打印路径分组 · 同一体素有多种路径时按挤出体积分配",
    )
    roles = ("wall", "infill", "other")
    colors = (NAVY, TEAL, "#CF7B27")
    for j, label in enumerate(("内外墙", "稀疏图案对应内芯", "其他走线，主要为顶底层")):
        q.rect(41 + 298 * j, 146, 22, 14, colors[j])
        q.txt(73 + 298 * j, 159, label, 17, INK, 500)
    for i, k in enumerate(SOLID):
        x = 39 + (i % 2) * 705
        y = 196 + (i // 2) * 264
        q.rect(x, y, 665, 243, TINT, r=10)
        q.txt(x + 24, y + 41, f"{k[0]} 圈 · {LABELS[k[2]]}", 22, INK, 700)
        for j, (label, m, field) in enumerate(
            [
                ("材料", "x", "material_share"),
                ("拉伸", "x", "energy_share"),
                ("弯曲", "top", "energy_share"),
            ]
        ):
            yy = y + 65 + j * 54
            q.txt(x + 22, yy + 25, label, 17, INK, 500)
            name = key((sh, *k, 1))
            row = {r["role"]: r for r in pieces if r["case"] == name and r["mode"] == m}
            fields = [float(row[z][field]) for z in roles]
            xx = x + 94
            for r, v in enumerate(fields):
                c = colors[r]
                w = 466 * v
                q.rect(xx, yy, w, 35, c)
                if w > 55:
                    q.txt(xx + w / 2, yy + 23, f"{v * 100:.1f}%", 16, PAPER, 700, "middle")
                xx += w
            q.txt(x + 646, yy + 23, f"墙 {fields[0] * 100:.1f}%", 16, NAVY, 600, "end")
    q.txt(
        41,
        761,
        "比较同一组合的三行。内芯的材料份额高、拉伸能量份额也高，不能据此判定内芯材料更耐裂。",
        19,
        MUTE,
    )
    q.footer(
        "材料为中央 48 mm 模型的截断体积分数。弯曲正反向弹性能相同。数值软区与四舍五入可使比例和略低于 100%。"
    )
    return q.output()


def generate(preview=None):
    outdir = preview / "fig" if preview else ART
    outdir.mkdir(exist_ok=True, parents=True)

    def source(tag):
        path = preview / (tag + "_preview.csv") if preview else DATA / (tag + ".csv")
        with path.open("r", encoding="utf8", newline="") as f:
            return list(csv.DictReader(f))

    rows = source("fields")
    pieces = source("roles")
    for sh, tail in (("beam", ""), ("thin", "_thin")):
        for name, fig in (
            ("field", maps(rows, pieces, SOLID, sh)),
            ("field25", maps(rows, pieces, SPARSE, sh)),
            ("energy", energy(pieces, sh)),
        ):
            (outdir / (name + tail + ".svg")).write_text(fig, encoding="utf8", newline="\n")
    print("Rendered six field and energy figures.")


if __name__ == "__main__":
    opts = argparse.ArgumentParser()
    opts.add_argument("--preview", type=Path)
    generate(opts.parse_args().preview)
