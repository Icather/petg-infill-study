"""Independent, CC BY 4.0 data. Liu et al., 10.53941/jimme.2026.100006, Tables 1, 2, 4."""

from itertools import combinations

import numpy as np

from dense_cases import OUT
from figures_v2 import (
    ART,
    INK,
    MUTE,
    NAVY,
    RUST,
    TEAL,
    TINT,
    VIOLET,
    Svg,
    axis,
    numbered,
)
from paths import writecsv

LEVELS = {
    "density_pct": [20, 40, 60, 80],
    "layer_mm": [0.10, 0.15, 0.20, 0.25],
    "pattern": ["Grid", "Honeycomb", "Spiral", "Lines"],
    "walls": [2, 3, 4, 5],
    "temperature_C": [230, 240, 250, 260],
}
# Group means, n=3. MUE is envelope volume / consumed mass. No individual uncertainty supplied.
# Use integer centi-MPa and tenths of mm^3/g so that comparisons do not depend on formatting.
OBS = [
    ("11111", 2271, 348, 12714),
    ("12222", 2937, 448, 11025),
    ("13333", 3470, 353, 10662),
    ("14444", 3929, 319, 9756),
    ("21234", 3234, 750, 9609),
    ("22143", 3762, 433, 9435),
    ("23412", 2584, 357, 10884),
    ("24321", 3234, 349, 10188),
    ("31342", 3482, 698, 9201),
    ("32431", 3638, 488, 9126),
    ("33124", 3049, 387, 9681),
    ("34213", 2964, 462, 9345),
    ("41423", 3415, 720, 8608),
    ("42314", 3214, 747, 9148),
    ("43241", 3864, 522, 8574),
    ("44132", 3550, 367, 8857),
]
VALIDATION = {
    "density_pct": 52,
    "layer_mm": 0.25,
    "pattern": "Grid",
    "walls": 5,
    "temperature_C": 250,
    "strength_MPa": 38.81,
    "seconds": 291,
    "MUE_mm3_g": 915,
    "pred_MPa": 39.01,
    "pred_s": 277,
    "pred_MUE": 900.4,
}


def paired():
    rows = []
    for i, (code, st, t, mue) in enumerate(OBS, 1):
        x = {
            field: values[int(v) - 1]
            for (field, values), v in zip(LEVELS.items(), code, strict=True)
        }
        rows.append(
            dict(
                group=i, levels=code, **x, n=3, strength_MPa=st / 100, seconds=t, MUE_mm3_g=mue / 10
            )
        )
    for a, b in combinations(LEVELS, 2):
        assert len({(r[a], r[b]) for r in rows}) == 16
    for r in rows:
        for suffix, extra in (("2d", False), ("3d", True)):
            better = [
                v["group"]
                for v in rows
                if v is not r
                and v["seconds"] <= r["seconds"]
                and v["strength_MPa"] >= r["strength_MPa"]
                and (not extra or v["MUE_mm3_g"] >= r["MUE_mm3_g"])
                and (
                    v["seconds"] < r["seconds"]
                    or v["strength_MPa"] > r["strength_MPa"]
                    or (extra and v["MUE_mm3_g"] > r["MUE_mm3_g"])
                )
            ]
            r["dominators_" + suffix] = "|".join(map(str, better))
            r["front_" + suffix] = int(not better)
    return rows


def effects(rows):
    for a, levels in LEVELS.items():
        for level in levels:
            keep = [r for r in rows if r[a] == level]
            assert len(keep) == 4
            yield dict(
                factor=a,
                level=level,
                groups=4,
                **{
                    k: round(float(np.mean([v[k] for v in keep])), 6)
                    for k in ("strength_MPa", "seconds", "MUE_mm3_g")
                },
            )


def plot(rows=None):
    rows = rows or paired()
    q = Svg(1420, 840, "PETG 试样的拉伸强度与切片估时")
    q.header(
        "07   /   PUBLISHED EXPERIMENT",
        "同为 32.34 MPa，两组估时相差 401 秒",
        "Liu 等，2026 · 拓竹 PETG / X1 Carbon · 16 组正交设计 · 各 3 件实测拉伸取均值 · 时间来自切片，未计启动等辅助时间",
    )
    colors = {"Grid": NAVY, "Honeycomb": RUST, "Spiral": TEAL, "Lines": VIOLET}
    for j, (k, c) in enumerate(colors.items()):
        x = 94 + j * 172
        q.point(x, 159, 6, c)
        q.txt(x + 13, 165, k, 17, INK, 600)
    q.txt(933, 166, "圈内数字为原表组号", 15, MUTE, 500, "end")
    x, y, w, h = 86, 233, 833, 431
    fx, fy = axis(
        q,
        x,
        y,
        w,
        h,
        range(300, 801, 100),
        range(22, 41, 2),
        264,
        807,
        21,
        41,
        "切片估时（秒）",
        "拉伸强度均值（MPa）",
    )
    a, b = rows[4], rows[7]
    assert a["strength_MPa"] == b["strength_MPa"]
    q.line(fx(b["seconds"]), fy(32.34), fx(a["seconds"]), fy(32.34), MUTE, 1.5, "6 5")
    q.txt(fx(521), fy(32.34) - 13, "32.34 MPa", 15, INK, 600, "middle")
    pts = [
        (fx(r["seconds"]), fy(r["strength_MPa"]), r["group"], colors[r["pattern"]]) for r in rows
    ]
    numbered(q, pts, x, y, w, h)
    q.rect(962, 151, 422, 566, TINT, r=12)
    q.txt(989, 196, "表列均值相同的两组", 23, INK, 700)
    for i, row in enumerate((a, b)):
        yp = 243 + 139 * i
        q.txt(
            989,
            yp,
            f"{row['group']:02}  /  {row['pattern']}  {row['density_pct']}%",
            21,
            colors[row["pattern"]],
            700,
        )
        q.txt(
            989,
            yp + 35,
            f"{row['walls']} 圈墙 · 层高 {row['layer_mm']:.2f} mm · {row['temperature_C']} °C",
            17,
            INK,
            500,
        )
        q.txt(
            989,
            yp + 67,
            f"{row['seconds']} 秒 · 体积质量比 {row['MUE_mm3_g']:.1f} mm³/g",
            17,
            INK,
            500,
        )
    q.line(990, 491, 1358, 491)
    for j, s in enumerate(
        [
            "第 8 组估时少 53.5%。同一标称体积下，",
            "按体积质量比反算，用料少约 5.7%。",
            "四项工艺参数一起改变，无法单独比较",
            "图案的贡献。原文没有逐件值或标准差，",
            "不能由均值相同推断统计等效。",
        ]
    ):
        q.txt(989, 534 + j * 33, s, 17, INK if j < 2 else MUTE, 600 if j < 2 else 400)
    q.footer(
        "Liu 等，表 1–2 二次计算 · DOI 10.53941/jimme.2026.100006 · CC BY 4.0 · 该图的 Spiral 和 Lines 不直接映射到本研究的图案代码。"
    )
    return q.output()


def main():
    rows = paired()
    OUT.mkdir(parents=True, exist_ok=True)
    ART.mkdir(parents=True, exist_ok=True)
    writecsv(OUT / "liu.csv", rows)
    writecsv(OUT / "liu_main_effects.csv", list(effects(rows)))
    writecsv(OUT / "liu_validation.csv", [VALIDATION])
    (ART / "liu.svg").write_text(plot(rows), encoding="utf8", newline="\n")
    print(
        "2d:",
        [r["group"] for r in rows if r["front_2d"]],
        "3d:",
        [r["group"] for r in rows if r["front_3d"]],
    )


if __name__ == "__main__":
    main()
