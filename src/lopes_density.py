"""PET-G, Lopes et al. (2023), Figs. 5/8 and Table 2, DOI 10.3390/polym15102268.
Numeric re-expression under CC BY 4.0. The PDF/graphics are not redistributed.
The bending series and panel timing come from distinct objects.
"""

import argparse
import csv
import hashlib
import re
import unicodedata
from pathlib import Path

import numpy as np

from all_patterns import LABELS
from paths import writecsv

ROOT = Path(__file__).resolve().parents[1]
INP = ROOT / "data/external"
OUT = ROOT / "results/v2"
ART = ROOT / "assets/v2"
EXP = "137e96b7ec14cb0520f39039e641eebc8f6fe0011ac43883657244cf31074d44"
BAR = INP / "lopes_fig8.csv"
PANEL = INP / "lopes_panel.csv"
SCH = ("stars", "honeycomb")
LABEL = {**LABELS, "stars": "Stars"}


def load(f):
    with f.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def runs(a, gap=1):
    ii = np.flatnonzero(a)
    return [group for group in np.split(ii, np.where(np.diff(ii) > gap)[0] + 1) if group.size]


def extract(pdf):
    import pymupdf

    from digitize import KEYS, NAMES

    assert hashlib.sha256(pdf.read_bytes()).hexdigest() == EXP, "Check the PDF edition and scale."
    with pymupdf.open(pdf) as doc:
        text = " ".join(unicodedata.normalize("NFKC", doc[11].get_text()).split())
        text = text[text.index("Table 2. Infill geometry") :]
        items = []
        for p, k in zip(NAMES, KEYS, strict=True):
            for d in (5, 15, 25):
                match = re.findall(
                    r"(?<!\d)" + str(d) + "% " + re.escape(p) + r" ([\d.]+) (\d+) ", text
                )
                assert len(match) == 1, (d, p)
                m, h = match[0]
                items.append(dict(pattern=k, density=d, h_per_m3=int(h), kg_per_m3=float(m)))
        page = doc[8]
        images = [i[0] for i in page.get_images() if i[2:4] == (1675, 689)]
        assert len(images) == 1
        pix = pymupdf.Pixmap(doc, images[0])
        rgb = np.frombuffer(pix.samples, np.uint8).reshape(689, 1675, 3).astype(np.int16)
        r, g, b = rgb.transpose(2, 0, 1)
        grey = (np.ptp(rgb, axis=2) < 5) & (rgb.max(axis=2) < 230)
        black = rgb.max(axis=2) < 108
        axes = []
        for left, right in ((95, 770), (885, 1630)):
            a = runs(grey[:565, left:right:4].sum(axis=1) > 60)
            assert len(a) == 6
            ticks = np.array([np.mean(v) for v in a])
            fit = np.polyfit(ticks, np.arange(25, -1, -5), 1)
            assert np.max(abs(np.polyval(fit, ticks) - np.arange(25, -1, -5))) < 0.06
            axes.append((ticks, fit))
        bars = []
        for mode, col in zip(
            "XY", ((b - r > 55) & (b - g > 36), (r - b > 80) & (g - b > 26)), strict=True
        ):
            stripes = runs(col[500], gap=6)
            assert len(stripes) == 8
            for i, stripe in enumerate(stripes):
                j = i // 4
                ticks, fit = axes[j]
                l, h = stripe[0], stripe[-1]
                x = (l + h) // 2
                assert 40 <= h - l <= 48
                region = col[100:555, l + 5 : h - 4]
                # Black min/max bars interrupt the centre. Read both unobstructed shoulders.
                region = region[:, abs(np.arange(l + 5, h - 4) - x) > 9]
                tops = 100 + np.argmax(region, axis=0)
                top = float(np.median(tops)) - 0.5
                bottom = 554 - np.argmax(region[::-1], axis=0)
                assert abs(np.median(bottom) + 0.5 - ticks[-1]) <= 1.5
                assert np.max(abs(tops - np.median(tops))) < 4
                caps = runs(black[100:540, x - 10 : x + 10].sum(axis=1) > 5)
                assert len(caps) == 2
                high, low = [float(100 + v.mean()) for v in caps]
                assert high <= top <= low
                bars.append(
                    dict(
                        pattern=SCH[j],
                        direction=mode,
                        density=5 + 5 * (i % 4),
                        bar_kN=round(float(np.polyval(fit, top)), 3),
                        minimum_kN=round(float(np.polyval(fit, low)), 3),
                        maximum_kN=round(float(np.polyval(fit, high)), 3),
                        bar_y=top,
                        cap_upper_y=high,
                        cap_lower_y=low,
                        ticks_y=" ".join(str(v) for v in ticks),
                    )
                )
    return bars, items


def analyze(bars, times):
    ref = load(INP / "lopes.csv")
    assert len(bars) == 16 and len(times) == 36 and len(ref) == 12
    old = {r["pattern"]: r for r in ref}
    panel = {(r["pattern"], int(r["density"])): r for r in times}
    values = {(r["pattern"], r["direction"], int(r["density"])): r for r in bars}
    assert len(values) == 16 and len(panel) == 36
    bench = []
    for d in (5, 15, 25):
        grid = int(panel["grid", d]["h_per_m3"])
        h = int(panel["hilbertcurve", d]["h_per_m3"])
        for p in old:
            r = panel[p, d]
            if d == 25:
                for col in ("h_per_m3", "kg_per_m3"):
                    assert float(r[col]) == float(old[p][col])
            sec = int(r["h_per_m3"])
            bench.append(
                {
                    **r,
                    "grid_h_per_m3": grid,
                    "hilbert_h_per_m3": h,
                    "strict_between": int(grid < sec < h),
                }
            )
    rows = []
    for p in SCH:
        for mode in "XY":
            last = None
            for d in (5, 10, 15, 20, 25):
                m, M = "", ""
                if d == 25:
                    val = float(old[p]["fig5_" + mode + "_kN"])
                else:
                    r = values[p, mode, d]
                    m, val, M = (float(r[c]) for c in ("minimum_kN", "bar_kN", "maximum_kN"))
                    assert m <= val <= M
                    # Recompute all three from just the top and bottom grid lines.
                    ticks = np.fromstring(r["ticks_y"], sep=" ")
                    assert ticks.shape == (6,) and np.all(np.diff(ticks) > 0)
                    y = np.array([r[k] for k in ("cap_lower_y", "bar_y", "cap_upper_y")], float)
                    assert (
                        max(abs((ticks[-1] - y) * 25 / (ticks[-1] - ticks[0]) - [m, val, M])) < 0.06
                    )
                delta = val - last if last is not None else None
                rows.append(
                    dict(
                        pattern=p,
                        direction=mode,
                        density=d,
                        figure=8 if d < 25 else 5,
                        force_kN=val,
                        minimum_kN=m,
                        maximum_kN=M,
                        difference_kN=round(delta, 3) if delta is not None else "",
                    )
                )
                last = val
    return rows, bench


def figure(rows):
    out = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="1000" height="405" viewBox="0 0 1000 405" role="img"><title>PET-G 两种内部几何随密度改变的三点弯曲破坏力</title><rect width="100%" height="100%" fill="#f4f8fa"/><g font-family="Arial,Microsoft YaHei,sans-serif">'
    ]
    blue, red = "#00756d", "#ad4823"

    def text(x, y, t, fill="#193e4b", size=16, align="start", w=400):
        out.append(
            f'<text x="{x}" y="{y}" text-anchor="{align}" font-size="{size}" font-weight="{w}" fill="{fill}">{t}</text>'
        )

    def path(d, c, width=1):
        out.append(
            f'<path d="{d}" stroke="{c}" stroke-width="{width}" fill="none" stroke-linejoin="round"/>'
        )

    text(28, 31, "PET-G 三点弯曲破坏力（kN）", size=21, w=700)
    text(595, 30, "●   X 平行层面", blue, 17, w=600)
    text(774, 30, "◆   Y 垂直层面", red, 17, w=600)
    for j, p in enumerate(SCH):
        x0 = 70 + 480 * j
        text(x0 + 196, 68, LABEL[p], size=20, align="middle", w=700)

        def gx(d):
            return x0 + 18 * (d - 5) + 15

        def gy(k):
            return 306 - round(8.85 * k, 2)

        for k in range(0, 26, 5):
            path(f"M{x0} {gy(k)}h390", "#cedde2")
            text(x0 - 10, gy(k) + 5, k, align="end")
        for d in range(5, 26, 5):
            text(gx(d), 331, f"{d}%", align="middle")
        for a, c in zip("XY", (blue, red), strict=True):
            rr = [r for r in rows if r["direction"] == a and r["pattern"] == p]
            points = [(gx(r["density"]), gy(r["force_kN"])) for r in rr]
            path("M" + " L".join(f"{x} {y}" for x, y in points), c, 2.5)
            for r, (x, y) in zip(rr, points, strict=True):
                if r["density"] < 25:
                    u, v = gy(r["minimum_kN"]), gy(r["maximum_kN"])
                    path(f"M{x} {u}V{v}m-5 0h10M{x - 5} {u}h10", c, 1.7)
                if a == "X":
                    out.append(
                        f'<circle cx="{x}" cy="{y}" r="5" fill="{blue}" stroke="#fff" stroke-width="1.2"/>'
                    )
                else:
                    out.append(
                        f'<path d="M{x} {y - 6}l6 6 -6 6 -6 -6Z" fill="{red}" stroke="#fff" stroke-width="1"/>'
                    )
    text(
        30,
        368,
        "横轴为填充密度。5%～20% 读自图 8，竖线为试验最小值与最大值。25% 只取图 5 柱高。",
        size=16,
    )
    text(30, 391, "Lopes 等，2023，Polymers 15, 2268，CC BY 4.0。依据出版图读数重绘。", size=15)
    return "".join(out) + "</g></svg>\n"


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--pdf", type=Path, help="optional original article for extraction verification")
    p.add_argument("--extract", action="store_true")
    args = p.parse_args()
    if args.extract and not args.pdf:
        p.error("supply --pdf to extract")
    if args.pdf:
        bars, panels = extract(args.pdf)
        for path, rr in ((BAR, bars), (PANEL, panels)):
            if args.extract:
                writecsv(path, rr)
            assert load(path) == [{k: str(v) for k, v in row.items()} for row in rr]
    rows, bench = analyze(load(BAR), load(PANEL))
    writecsv(OUT / "lopes_density.csv", rows)
    writecsv(OUT / "lopes_timing.csv", bench)
    (ART / "lopes_density.svg").write_text(figure(rows), "utf8", newline="\n")
    print("P03", len(rows), "bars", len(bench), "panel estimates")


if __name__ == "__main__":
    main()
