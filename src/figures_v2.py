"""Publication figures, rendered as text-preserving SVG from the tabulated results."""

import argparse
import html
import math
from pathlib import Path

import numpy as np

from all_patterns import LABELS
from build import read
from evidence_v2 import tensile
from matches import component
from study import HILBERT, PN, ROOT, load_study

ART = ROOT / "assets/v2"
INK = "#162E3E"
MUTE = "#526B77"
EDGE = "#D7E2E5"
TEAL = "#007B72"
NAVY = "#2564A4"
RUST = "#BB4D17"
GOLD = "#D6912E"
VIOLET = "#7549A6"
PAPER = "#FFFFFF"
TINT = "#F2F7F7"
HIL = "hilbertcurve"
COL = {"grid": NAVY, HIL: RUST, "concentric": TEAL, "triangles": VIOLET, "zig-zag": "#A5225A"}
SIZES = ("12", "6")


class Svg:
    def __init__(self, w, h, title, desc=""):
        self.w, self.h = w, h
        self.lines = [
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img">',
            f"<title>{html.escape(title)}</title><desc>{html.escape(desc)}</desc>",
            '<style>text{font-family:"Microsoft YaHei","Noto Sans CJK SC","PingFang SC",Arial,sans-serif;font-variant-numeric:tabular-nums}</style>',
        ]
        self.rect(0, 0, w, h, PAPER)

    def add(self, s):
        self.lines.append(s)

    def rect(self, x, y, w, h, fill, stroke="none", r=0):
        self.add(
            f'<rect x="{x:g}" y="{y:g}" width="{w:g}" height="{h:g}" rx="{r}" fill="{fill}" stroke="{stroke}"/>'
        )

    def txt(self, x, y, text, size=16, color=INK, weight=400, align="start", extra=""):
        self.add(
            f'<text x="{x:g}" y="{y:g}" fill="{color}" text-anchor="{align}" font-size="{size:g}" font-weight="{weight}" {extra}>{html.escape(str(text))}</text>'
        )

    def line(self, x, y, x1, y1, color=EDGE, width=1, dash=None):
        d = f' stroke-dasharray="{dash}"' if dash else ""
        self.add(
            f'<line x1="{x:.2f}" y1="{y:.2f}" x2="{x1:.2f}" y2="{y1:.2f}" stroke="{color}" stroke-width="{width:g}"{d}/>'
        )

    def point(self, x, y, r, fill, edge="none", sw=1, alpha=1):
        self.add(
            f'<circle cx="{x:.2f}" cy="{y:.2f}" r="{r:g}" fill="{fill}" stroke="{edge}" stroke-width="{sw:g}" opacity="{alpha:g}"/>'
        )

    def path(self, xy, color, width=2, dash=None, fill="none"):
        if not xy:
            return
        d = "M" + " L".join(f"{x:.2f},{y:.2f}" for x, y in xy)
        attr = f' stroke-dasharray="{dash}"' if dash else ""
        self.add(
            f'<path d="{d}" stroke="{color}" stroke-width="{width:g}" stroke-linejoin="round" stroke-linecap="round" fill="{fill}"{attr}/>'
        )

    def header(self, kicker, title, sub):
        self.rect(30, 23, 38, 5, TEAL)
        self.txt(80, 31, kicker, 15, TEAL, 700)
        self.txt(30, 78, title, 33, INK, 700)
        self.txt(30, 111, sub, 18, MUTE)

    def footer(self, text):
        self.line(30, self.h - 56, self.w - 30, self.h - 56)
        self.txt(30, self.h - 24, text, 15, MUTE)
        self.txt(self.w - 30, self.h - 24, "PETG    /    v2.0.0", 15, INK, 700, "end")

    def output(self):
        return "\n".join([*self.lines, "</svg>"]) + "\n"


def curve_grid(st, j=0, wall=6, alternative=None, early=False, op=None):
    width, height = 1472, 1590
    title = f"22 种图案的密度与模拟承载 · {SIZES[j]} mm 厚梁"
    if op is not None:
        title = f"22 种图案的主拉应力承载指标 · {SIZES[j]} mm 厚梁"
    q = Svg(width, height, title)
    scope = (
        "首轮离散密度 · 未补齐整数点"
        if early
        else "1%–99% 每 1 个百分点 · 100% 仅含软件接受的 6 种图案"
    )
    q.header("01   /   DENSITY RESPONSE", title, f"A1  ·  PETG Basic  ·  {wall} 圈墙  ·  {scope}")
    labels = (
        ((TEAL, "沿 X 拉伸"), (NAVY, "绕 Y 弯曲"), (RUST, "Locked Zag 专用密度同步改变时的拉伸"))
        if op is None
        else ((TEAL, "沿 X 拉伸"), (NAVY, "顶面受拉"), (RUST, "底面受拉（虚线）"))
    )
    for i, (color, name) in enumerate(labels):
        if i == 2 and alternative is None and op is None:
            continue
        x = 31 + i * 178
        q.line(x, 149, x + 30, 149, color, 3, "6 3" if op is not None and i == 2 else None)
        q.txt(x + 42, 155, name, 17, INK, 600)
    q.txt(
        width - 32,
        155,
        "纵轴为承载指标 " + ("S" if op is None else "P") + "（%） · 同形无孔体等于 100%",
        17,
        MUTE,
        400,
        "end",
    )
    for ix, p in enumerate(LABELS):
        left = 28 + (ix % 4) * 357
        top = 181 + int(ix / 4) * 223
        ids = np.flatnonzero((st.w == wall) & (st.p == PN[p]))
        q.rect(left, top, 343, 209, TINT, "none", 8)
        q.txt(left + 12, top + 27, f"{ix + 1:02d}", 15, MUTE, 600)
        q.txt(left + 46, top + 28, LABELS[p], 20, COL.get(p, INK), 700)
        if np.max(st.d[ids]) == 100:
            q.txt(left + 330, top + 26, "含 100%", 13, MUTE, 500, "end")
        x = lambda v: left + 43 + v * 2.78
        y = lambda s: top + 176 - 130 * s
        for val in (0, 0.5, 1):
            q.line(x(0), y(val), x(100), y(val), EDGE, 1)
            q.txt(x(0) - 7, y(val) + 5, int(100 * val), 13, MUTE, 400, "end")
        for val in (0, 25, 50, 75, 100):
            q.line(x(val), y(0), x(val), y(1), "#E3EBED", 0.8)
            q.txt(x(val), y(0) + 20, val, 13, MUTE, 400, "middle")
        draw = ((1, NAVY), (0, TEAL)) if op is None else ((1, NAVY), (2, RUST), (0, TEAL))
        for m, color in draw:
            values = st.s[:, 2 * j + m] if op is None else op.web[:, 3 * j + m]
            pts = [(x(st.d[i]), y(values[i])) for i in ids]
            q.path(pts, color, 2.6, "5 3" if m == 2 else None)
            for a, b in pts:
                if early:
                    q.point(a, b, 2.7, color)
            q.point(*pts[-1], 3.5, color, PAPER, 1)
        if p == "lockedzag" and alternative is not None:
            pts = [
                (x(int(r["density"])), y(float(r["a_q99"])))
                for r in alternative
                if int(r["walls"]) == wall and r["shape"] == ("beam", "thin")[j]
            ]
            q.path(sorted(pts), RUST, 2.6, "6 4")
    x0, y0 = 742, 1296
    q.rect(x0, y0, 699, 209, "#EAF2F1", "none", 8)
    q.txt(x0 + 21, y0 + 37, "读图方法", 21, TEAL, 700)
    for i, s in enumerate(
        (
            "横轴为稀疏填充密度（%），各图使用相同刻度。",
            "连线仅辅助阅读，图中包含未通过封顶筛选的点。",
            "两弯曲方向的曲线可能重合。密度相邻不保证指标递增。",
            "指标取决于孔隙、网格和应力判据，不能当作实测破坏强度。",
        )
    ):
        q.txt(x0 + 21, y0 + 74 + i * 32, s, 17, INK)
    q.footer(
        "160 × 24 mm 平放 · 0.4 mm 喷嘴 · 0.20 mm 层高 · 顶底各 5 层 · Q99 "
        + ("等效应力" if op is None else "正最大主应力")
    )
    return q.output()


def axis(q, x, y, w, h, xticks, yticks, lo, hi, bottom, top, xtext, ytext):
    fx = lambda v: x + w * (v - lo) / (hi - lo)
    fy = lambda v: y + h * (top - v) / (top - bottom)
    for v in xticks:
        q.line(fx(v), y, fx(v), y + h, EDGE)
        q.txt(fx(v), y + h + 26, f"{v:g}", 16, MUTE, 400, "middle")
    for v in yticks:
        q.line(x, fy(v), x + w, fy(v), EDGE)
        q.txt(x - 13, fy(v) + 5.5, f"{v:g}", 16, MUTE, 400, "end")
    q.txt(x - 2, y - 24, ytext, 17, MUTE, 600)
    q.txt(x + w / 2, y + h + 57, xtext, 17, MUTE, 600, "middle")
    q.line(x, y + h, x + w, y + h, MUTE)
    q.line(x, y, x, y + h, MUTE)
    return fx, fy


def time_cloud(st, j=0, m=0, wall=6, op=None):
    code = "S" if op is None else "P"
    response = st.s[:, 2 * j + m] if op is None else op.web[:, 3 * j + m]
    name = ("拉伸", "弯曲")[m] if op is None else ("拉伸", "顶面受拉", "底面受拉")[m]
    title = "打印时间与" + name + "承载指标 " + code
    q = Svg(1340, 825, title)
    good = (st.w == wall) & st.roof2[:, j]
    groups = np.flatnonzero(good)
    base = response[st.loc[HILBERT]] * 100
    q.header(
        "02   /   TIME × RESPONSE",
        title,
        f"厚度 {SIZES[j]} mm · 固定 {wall} 圈墙 · {len(groups):,} 个通过本梁封顶筛选的设置 · 横带为 6 墙满填希尔伯特的 {code} ± 2 个百分点",
    )
    ts = st.cost[:, 2 * j] / 60
    a = response * 100
    ymax = max(100, 10 * math.ceil(max(a[groups]) / 10))
    low = max(0, math.floor(ts[groups].min() / 20) * 20)
    high = math.ceil(ts[groups].max() / 20) * 20
    tstep = 20 if high - low <= 260 else 40
    fx, fy = axis(
        q,
        94,
        183,
        935,
        503,
        list(range(low, high + 1, tstep)),
        range(0, ymax + 1, 10),
        low,
        high,
        0,
        ymax,
        "整件 Studio 估时（min）",
        f"模拟承载 {code}（%）",
    )
    q.rect(fx(low), fy(base + 2), 935, fy(base - 2) - fy(base + 2), "#FAE5CC")
    q.line(fx(low), fy(base), fx(high), fy(base), RUST, 1.6, "8 5")
    for i in groups:
        if st.keys[i][2] not in COL:
            q.point(fx(ts[i]), fy(a[i]), 2.15, "#A3B4BE", alpha=0.62)
    for n, p in enumerate(COL):
        c = COL[p]
        for i in np.flatnonzero(good & (st.p == PN[p])):
            q.point(fx(ts[i]), fy(a[i]), 3, c, alpha=0.84)
        q.point(1078, 211 + n * 41, 6, c)
        q.txt(1097, 217 + n * 41, LABELS[p], 19, c, 700)
    q.point(1078, 416, 5, "#9FAFB7")
    q.txt(1097, 422, "其余 17 种", 18, MUTE)
    q.line(1072, 457, 1305, 457)
    q.txt(1072, 496, "高载参考", 18, INK, 600)
    q.txt(1072, 548, f"{base:.1f}%", 42, RUST, 700)
    q.txt(1072, 580, "6 圈墙 · 100%", 17, MUTE)
    q.txt(1072, 608, "希尔伯特曲线", 17, MUTE)
    ref = st.loc[HILBERT]
    q.point(fx(ts[ref]), fy(base), 8, RUST, PAPER, 2)
    q.footer(
        "每点为一次切片与有限元计算，重合点可能共享走线。带内仅限该载荷与厚度，五档另用联合判据。"
    )
    return q.output()


def numbered(q, pts, left, top, width, height):
    """Place callout numbers outside dense clusters and connect to the exact observations."""
    need = []
    coords = [(p[0], p[1]) for p in pts]
    for x, y, number, col in pts:
        choices = []
        for r in range(22, 190, 8):
            for deg in range(0, 360, 18):
                angle = deg * math.pi / 180
                i = x + math.cos(angle) * r
                j = y + math.sin(angle) * r
                if not (left + 15 < i < left + width - 15 and top + 15 < j < top + height - 15):
                    continue
                d = min(
                    [math.hypot(i - u, j - v) - 31 for u, v, *_ in need]
                    + [math.hypot(i - u, j - v) - 19 for u, v in coords]
                )
                if d >= 0:
                    choices.append((r + abs(i - x) * 0.05, i, j))
            if choices:
                break
        if not choices:
            raise ValueError("callout collision")
        _, i, j = min(choices)
        need.append((i, j, number, col, x, y))
    for i, j, n, c, x, y in need:
        q.line(x, y, i, j, c, 1.2)
    for i, j, n, c, x, y in need:
        q.point(x, y, 5, c, PAPER, 1.2)
    for i, j, n, c, x, y in need:
        q.point(i, j, 13, c, PAPER, 1.1)
        q.txt(i, j + 4.5, f"{n:02}", 13, PAPER, 700, "middle")


def paired_plot(st, wall=6, mode="band", op=None):
    joint = mode == "joint"
    axis_id = "relative_high" if joint else "beam_a"
    if op is None:
        vals, ok = component(st, axis_id)
    elif joint:
        vals, ok = op.factor(3), st.roof
    else:
        vals, ok = op.web[:, 0], st.roof2[:, 0]
    tag = "S" if op is None else "P"
    tar = 1.0 if joint else vals[st.loc[HILBERT]]
    scope = "固定 " + str(wall) + " 圈墙" if wall else "1–8 圈墙"
    hits = []
    for p in LABELS:
        valid = ok & (st.p == PN[p])
        if wall:
            valid &= st.w == wall
        mask = valid & (
            (vals + 1.0e-12 >= tar) if joint else (np.abs(vals - tar) <= 0.020000000001)
        )
        options = np.flatnonzero(mask)
        if len(options):
            best = min(
                options,
                key=lambda k: (
                    st.cost[k, 0],
                    st.cost[k, 1],
                    -vals[k] if joint else abs(vals[k] - tar),
                    k,
                ),
            )
            hits.append((best, st.cost[best, 0] / 60, st.cost[best, 1], vals[best]))
    hits.sort(key=lambda r: (r[1], r[2], r[0]))
    if not hits:
        raise ValueError("No discrete matches")
    title = "同一高载门槛下，各图案的最快点" if joint else "拉伸承载相近时，时间和耗材差多少"
    sub = (
        "两种厚度的拉伸与弯曲都达到 6 墙 100% 希尔伯特"
        if joint
        else f"12 mm 厚梁 · 拉伸 S 为 {100 * tar - 2:.1f}%–{100 * tar + 2:.1f}%"
    )
    if op is not None:
        sub = (
            "两梁 36 项拉开与层向指标都达到 6 墙满填希尔伯特"
            if joint
            else sub.replace("拉伸 S", "正主应力拉伸 P")
        )
    W, H = 1510, 925
    q = Svg(W, H, title)
    q.header(
        "03   /   MATCHED COSTS", title, scope + " · " + sub + f" · {len(hits)} 种图案有可用点"
    )
    x0 = math.floor((min(r[1] for r in hits) - 3) / 20) * 20
    x1 = math.ceil((max(r[1] for r in hits) + 3) / 20) * 20
    y0 = math.floor((min(r[2] for r in hits) - 0.3) / 2) * 2
    y1 = math.ceil((max(r[2] for r in hits) + 0.3) / 2) * 2
    ystep = 2 if y1 - y0 <= 24 else 4
    x, y, w, h = 80, 197, 822, 545
    fx, fy = axis(
        q,
        x,
        y,
        w,
        h,
        range(x0, x1 + 1, 20),
        range(y0, y1 + 1, ystep),
        x0,
        x1,
        y0,
        y1,
        "12 mm 梁整件估时（min）",
        "12 mm 梁估计耗材（g）",
    )
    pts = []
    pos = [959, 993, 1218, 1314, 1391, 1475]
    for k, lab in enumerate(["#", "图案", "墙 / %", "min", "g", "R %" if joint else tag + " %"]):
        q.txt(pos[k], 160, lab, 16, MUTE, 600, "end" if k >= 2 else "start")
    q.line(950, 172, 1477, 172)
    row_h = min(35, 638 / len(hits))
    for ix, (i, t, g, s) in enumerate(hits, 1):
        height = 192 + (ix - 1) * row_h
        wall0, d, p = st.keys[i]
        color = COL.get(p, "#4E6476")
        if ix % 2 == 0:
            q.rect(950, height - 19, 532, row_h, TINT)
        pts.append((fx(t), fy(g), ix, color))
        for h0, val in enumerate(
            [f"{ix:02d}", LABELS[p], f"{wall0} / {d}", f"{t:.1f}", f"{g:.2f}", f"{s * 100:.1f}"]
        ):
            q.txt(
                pos[h0],
                height,
                val,
                16,
                color if h0 < 2 else INK,
                650 if h0 < 2 else 400,
                "end" if h0 >= 2 else "start",
            )
    numbered(q, pts, x, y, w, h)
    q.txt(
        80,
        838,
        "R 为" + ("四" if op is None else "36") + "项承载相对对应参照的最小比例，100% 恰好过线。"
        if joint
        else "带内点允许略低于目标。花费相近时可对照右列的 " + tag + "。",
        16,
        MUTE,
    )
    q.footer("按 12 mm 梁最短估时选点和编号。已检查封顶几何。Locked Zag 的表皮与骨架均为 100%。")
    return q.output()


def measured():
    rows = [r for r in tensile() if r["source"] == "P08"]
    title = "PETG 实测拉伸强度与论文报告的打印时间"
    q = Svg(1340, 755, title)
    q.header(
        "04   /   EXTERNAL DATA",
        title,
        "Purba 等 · A1 · ASTM D638 I 型试样 · 30% 填充 · 每种三件 · 点为均值，误差棒为样本标准差",
    )
    fx, fy = axis(
        q,
        85,
        191,
        793,
        422,
        range(110, 181, 10),
        range(14, 29, 2),
        107,
        185,
        14,
        28,
        "论文表 2 所列时间（min）",
        "实测极限拉伸强度（MPa）",
    )
    style = {
        "concentric": (15, 31),
        "grid": (-10, 26),
        "line": (22, 10),
        "triangles": (21, -12),
        "honeycomb": (-24, -13),
    }
    for n, r in enumerate(rows):
        p = r["pattern"]
        tm = r["table_minutes"]
        mu = r["mean_mpa"]
        sd = r["sd_mpa"]
        x, y = fx(tm), fy(mu)
        c = COL.get(p, "#4E6476")
        q.line(x, fy(mu + sd), x, fy(mu - sd), c, 2)
        for yy in (fy(mu + sd), fy(mu - sd)):
            q.line(x - 6, yy, x + 6, yy, c, 2)
        q.point(x, y, 6, c, PAPER, 1.4)
        dx, dy = style[p]
        q.txt(x + dx, y + dy, LABELS[p], 17, c, 700, "start" if dx > 0 else "end")
    q.rect(931, 156, 377, 489, TINT, "none", 10)
    q.txt(955, 198, "核对时间冲突", 23, INK, 700)
    q.txt(955, 233, "同一篇文章中的两种记录（min）", 16, MUTE)
    for k, col in enumerate(("图案", "表 2", "正文 §3.2")):
        q.txt((955, 1140, 1276)[k], 279, col, 16, MUTE, 600, "start" if k == 0 else "end")
    q.line(955, 293, 1282, 293)
    for i, row in enumerate(rows):
        y = 322 + i * 40
        q.txt(955, y, LABELS[row["pattern"]], 17, INK, 500)
        q.txt(1140, y, row["table_minutes"], 17, INK, 600, "end")
        q.txt(
            1276,
            y,
            row["text_minutes"],
            17,
            RUST if row["table_minutes"] != row["text_minutes"] else MUTE,
            600,
            "end",
        )
    q.line(955, 506, 1282, 506)
    for i, txt in enumerate(
        [
            "主图采用表 2。三组时间存在冲突。",
            "强度从表 1 的三个观测重新计算。",
            "时间来源包括切片估计，计量口径",
            "不宜直接移作本研究的单件耗时。",
        ]
    ):
        q.txt(955, 537 + 27 * i, txt, 16, MUTE)
    q.footer(
        "据 Purba 等（2025）表 1–2 及 §3.2 二次计算 · DOI 10.2991/978-94-6463-982-7_24 · CC BY-NC 4.0"
    )
    return q.output()


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--preview", type=Path)
    args = p.parse_args()
    early = args.preview is not None
    dst = (args.preview / "fig") if early else ART
    dst.mkdir(exist_ok=True, parents=True)
    st = load_study(not early, args.preview)
    locked = None if early else read("results/v2/locked_points.csv")
    items = dict(
        curves=curve_grid(st, 0, 6, locked, early),
        curves_thin=curve_grid(st, 1, 6, locked, early),
        time_tension=time_cloud(st),
        time_bending=time_cloud(st, m=1),
        same_strength=paired_plot(st),
        same_high=paired_plot(st, mode="joint"),
        real=measured(),
    )
    if not early:
        from fracture import Opening

        op = Opening(st)
        items.update(
            p_curves=curve_grid(st, op=op),
            p_curves_thin=curve_grid(st, j=1, op=op),
            p_time_tension=time_cloud(st, op=op),
            p_time_top=time_cloud(st, m=1, op=op),
            p_time_bottom=time_cloud(st, m=2, op=op),
            p_matched=paired_plot(st, op=op),
            p_high=paired_plot(st, mode="joint", op=op),
            p_high_any=paired_plot(st, wall=0, mode="joint", op=op),
        )
    for k, v in items.items():
        (dst / (k + ".svg")).write_text(v, encoding="utf8", newline="\n")
    print("Figures", len(items), "settings", st.n)


if __name__ == "__main__":
    main()
