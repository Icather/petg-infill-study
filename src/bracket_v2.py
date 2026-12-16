"""Conditional interpolation question in the user's own terms. No interpolation of specimen data."""

from collections import Counter

import numpy as np

from all_patterns import LABELS
from dense_cases import OUT
from figures_v2 import ART, EDGE, INK, MUTE, RUST, TEAL, TINT, Svg
from fracture import DIMS, Opening
from paths import writecsv
from study import load_study

ENDS = ("grid", "hilbertcurve")
COMPARE = [p for p in LABELS if p not in ENDS]


def margins(grid, sample, hilbert):
    """Element-wise margin inside an open interval. Negative outside, zero on either edge."""
    return np.minimum(sample - np.minimum(grid, hilbert), np.maximum(grid, hilbert) - sample)


def examine(st, op, walls=range(1, 9), densities=range(1, 100)):
    records = []
    for w in walls:
        for d in densities:
            g, h = (st.loc[w, d, p] for p in ENDS)
            for p in COMPARE:
                i = st.loc[w, d, p]
                dt = margins(st.cost[g, ::2], st.cost[i, ::2], st.cost[h, ::2])
                ds = margins(st.s[g], st.s[i], st.s[h])
                dp = margins(op.value[g], op.value[i], op.value[h])
                principal = dp[:, :, 0]
                timed = bool(dt.min() > 0)
                both = bool(timed and principal.min() > 1e-12)
                equivalent = bool(timed and ds.min() > 1e-12)
                all_roofs = bool(st.roof[[g, h, i]].all())
                records.append(
                    dict(
                        walls=w,
                        density=d,
                        pattern=p,
                        time_both=int(timed),
                        axial=int(timed and principal[:, 0].min() > 1e-12),
                        top=int(timed and principal[:, 1].min() > 1e-12),
                        base=int(timed and principal[:, 2].min() > 1e-12),
                        principal=int(both),
                        equivalent=int(equivalent),
                        combined=int(both and equivalent),
                        tail36=int(timed and dp.min() > 1e-12),
                        principal_room=int(dt.min() >= 30 and principal.min() >= 0.01 - 1e-12),
                        all_roofs=int(all_roofs),
                        supported=int(both and all_roofs),
                        counts_open=int((dp > 1e-12).sum()),
                        min_sec=int(dt.min()),
                        min_pp=round(float(principal.min()) * 100, 8),
                        min_equivalent_pp=round(float(ds.min()) * 100, 8),
                        limit=DIMS[principal.argmin()],
                    )
                )
    return records


def summary(rows):
    counts = Counter()
    freq = Counter()
    tests = (
        "time_both",
        "axial",
        "top",
        "base",
        "principal",
        "equivalent",
        "combined",
        "tail36",
        "principal_room",
        "supported",
    )
    for r in rows:
        for w in (r["walls"], 0):
            k = (r["pattern"], w)
            freq[k] += 1
            for test in tests:
                counts[k, test] += r[test]
    return [
        dict(pattern=p, walls=w, pairs=freq[p, w], **{t: counts[(p, w), t] for t in tests})
        for p, w in sorted(freq, key=lambda x: (x[1], -counts[x, "principal"], x[0]))
    ]


def map_chart(rows, wall=6):
    idx = {(r["pattern"], r["density"]): r for r in rows if r["walls"] == wall}
    pat = sorted(COMPARE, key=lambda p: -sum(idx[p, d]["principal"] for d in range(1, 100)))
    w, h = 1480, 1045
    title = f"哪些图案介于网格和希尔伯特之间？   ·   {wall} 圈墙"
    s = Svg(w, h, title)
    s.header(
        "08   /   MATCHED WALLS AND DENSITY",
        title,
        "每列为同一密度。两种厚度的整件用时、拉伸与正反弯曲共 8 项都严格落在两端之间，才算符合。",
    )
    for a, b, txt in [
        (35, "#BED1E0", "只满足用时"),
        (258, TEAL, "用时和 6 项主拉指标都符合"),
        (599, RUST, "再要求 4 项等效指标也符合"),
        (1001, TINT, "用时未落在两端之间"),
    ]:
        s.rect(a, 140, 22, 18, b, EDGE, 3)
        s.txt(a + 35, 155, txt, 17)
    x = lambda d: 225 + (d - 1) * 11.2
    for d in (1, 10, 20, 25, 30, 40, 50, 60, 70, 80, 90, 99):
        s.txt(x(d) + 5, 203, d, 16, RUST if d == 25 else MUTE, 700, "middle")
    s.txt(33, 203, "稀疏填充密度（%）", 16, MUTE)
    s.txt(1406, 203, "符合 / 99", 16, INK, 600, "middle")
    for n, p in enumerate(pat):
        y = 219 + n * 34
        s.txt(32, y + 20, LABELS[p], 18, INK, 600)
        total = 0
        for d in range(1, 100):
            r = idx[p, d]
            c = (
                RUST
                if r["combined"]
                else TEAL
                if r["principal"]
                else "#BED1E0"
                if r["time_both"]
                else TINT
            )
            total += r["principal"]
            s.rect(x(d), y, 10.5, 27, c)
        s.txt(1406, y + 20, str(total), 18, TEAL if total else MUTE, 700, "middle")
    s.rect(x(25) - 1, 212, 12.5, 688, "none", RUST)
    s.txt(
        33,
        930,
        "主拉指标用正最大主应力 Q99，等效指标用 von Mises Q99。两者均按同形致密体归一化。",
        17,
    )
    s.txt(
        33,
        959,
        "右列合计绿色与橙色。这里不预筛封顶，也不要求主拉与等效指标的两端顺序相同。没有 100% 网格对照。",
        17,
        MUTE,
    )
    s.footer(
        "A1 · PETG Basic · 160 × 24 × 12 / 6 mm · 图中是有限元与切片配对结果，未做实物破坏试验。"
    )
    return s.output()


def main():
    model = load_study()
    op = Opening(model)
    rows = examine(model, op)
    assert len(rows) == 15840
    totals = summary(rows)
    assert len(totals) == 180
    writecsv(OUT / "intervals.csv", rows)
    writecsv(OUT / "interval_counts.csv", totals)
    for w in range(1, 9):
        (ART / f"between_w{w}.svg").write_text(map_chart(rows, w), "utf8", newline="\n")
    print(
        "All walls",
        [(r["pattern"], r["principal"], r["combined"]) for r in totals if not r["walls"]],
    )
    print("6w25", [r for r in rows if r["walls"] == 6 and r["density"] == 25 and r["principal"]])


if __name__ == "__main__":
    main()
