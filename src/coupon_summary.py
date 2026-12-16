"""Same-design normalization, paired reversals and a compact shape-specific graphic."""

import math
from collections import defaultdict

from build import read
from coupons import MAIN, THICKNESS, TITLES, border, jobs
from dense_cases import OUT
from figures_v2 import ART, EDGE, INK, MUTE, NAVY, RUST, TEAL, TINT, Svg
from paths import writecsv
from rank import tag
from slice_cases import key
from study import HILBERT, setting

RULES = ("p99", "p999", "ptail", "z99", "z999", "ztail", "vm", "across")
NAMES = {
    "x": "拉伸",
    "top": "顶拉",
    "base": "底拉",
    "open": "张开",
    "close": "合拢",
    "up": "出平面 +",
    "down": "出平面 −",
}
VIEWS = {"regular": "主网格", "fine": "细网格", "oriented": "沿丝方向"}
STYLES = ("concentric", "zig-zag", "hilbertcurve")


def axes(kind):
    return ("open", "close", "up", "down") if kind == "elbow" else ("x", "top", "base")


def expected(kind, height, variant, rows):
    if variant in ("regular", "fine"):
        yield f"solid_{kind}{height}"
    for r in rows:
        if r["geometry"] != kind or int(r["height"]) != height:
            continue
        if variant == "regular" or (
            int(r["walls"]) == 6 and int(r["density"]) == 100 and r["pattern"] in MAIN
        ):
            yield r["case"]


def normalize(sliced, rows, early=False):
    assert [key(x[0]) for x in jobs(early)] == [r["case"] for r in sliced]
    info = {r["case"]: r for r in sliced}
    lookup = {(r["case"], r["variant"], r["mode"]): r for r in rows}
    assert len(lookup) == len(rows) and len({r["model"] for r in rows}) == 1
    assert max(float(r["residual"]) for r in rows) < 2.0e-5
    points = []
    n = 0
    for kind in TITLES:
        for height in THICKNESS:
            for variant in VIEWS:
                for name in expected(kind, height, variant, sliced):
                    for mode in axes(kind):
                        raw = lookup[name, variant, mode]
                        n += 1
                        if name.startswith("solid_"):
                            continue
                        rec = info[name]
                        assert rec["paths_sha256"] == raw["paths_sha256"]
                        ref = lookup[
                            f"solid_{kind}{height}",
                            "fine" if variant == "fine" else "regular",
                            mode,
                        ]
                        h = lookup[key((f"{kind}{height}", *HILBERT, 1)), variant, mode]
                        base = lookup[name, "regular", mode]
                        if variant == "oriented":
                            assert base["encoded_sha256"] == raw["encoded_sha256"]
                        x = dict(
                            case=name,
                            geometry=kind,
                            height=height,
                            variant=variant,
                            mode=mode,
                            setting=tag(setting(rec)),
                            walls=int(rec["walls"]),
                            density=int(rec["density"]),
                            pattern=rec["pattern"],
                            seconds=int(rec["seconds"]),
                            grams=float(rec["grams"]),
                            stiffness=float(raw["stiffness"]) / float(ref["stiffness"]),
                        )
                        for k in RULES:
                            assert float(raw[k]) > 0
                            x[k] = x["stiffness"] * float(ref[k]) / float(raw[k])
                            x[k + "_over_H"] = (
                                float(raw["stiffness"])
                                / float(h["stiffness"])
                                * float(h[k])
                                / float(raw[k])
                            )
                        assert all(math.isfinite(x[t]) and x[t] > 0 for t in RULES)
                        points.append(x)
    assert n == len(rows)
    return points


def comparison(pts):
    group = defaultdict(dict)
    for r in pts:
        if r["walls"] == 6 and r["density"] == 100 and r["pattern"] in STYLES:
            group[r["geometry"], r["height"], r["variant"], r["mode"]][r["pattern"]] = r
    contrast = []
    for (kind, h, v, load), g in group.items():
        assert set(g) == set(STYLES)
        c, z, b = [g[p] for p in STYLES]
        item = dict(
            geometry=kind,
            height=h,
            variant=v,
            mode=load,
            sec_c_over_line=c["seconds"] / z["seconds"],
            sec_c_over_h=c["seconds"] / b["seconds"],
            g_c_minus_line=round(c["grams"] - z["grams"], 2),
        )
        for k in RULES:
            item[k + "_c_over_line"] = c[k] / z[k]
            item[k + "_c_over_h"] = c[k] / b[k]
        contrast.append(item)
    assert len(contrast) == 78
    return contrast


def outline(s, kind, cx, cy):
    face = border(kind)
    if kind != "elbow":
        from shapely import box

        face = face.intersection(box(-24, -12, 24, 12))
    k = 3.15 if kind == "elbow" else 3.3
    lines = []
    for ring in [face.exterior, *face.interiors]:
        points = [(cx + k * x, cy - k * y) for x, y in ring.coords[:-1]]
        lines.append("M" + " L".join(f"{x:.2f},{y:.2f}" for x, y in points) + " Z")
    s.add(
        '<path d="'
        + " ".join(lines)
        + '" fill="#D4E8EC" stroke="#38627A" stroke-width="2.1" fill-rule="evenodd"/>'
    )
    if kind == "elbow":
        s.line(cx - 18 * k, cy - 18 * k, cx - 4 * k, cy - 18 * k, TEAL, 5)
        s.line(cx + 18 * k, cy + 18 * k, cx + 18 * k, cy + 4 * k, RUST, 5)
    else:
        for sign in (-1, 1):
            s.line(cx + sign * 24 * k, cy - 12 * k, cx + sign * 24 * k, cy + 12 * k, NAVY, 4)


def plot(stats, height=6):
    title = f"同心对直线，几何变化后谁占优？   ·   {height} mm 厚"
    q = Svg(1480, 1040, title)
    q.header(
        "09   /   SHAPE TRANSFER",
        title,
        "6 圈墙、100% 稀疏填充。每格为同心与直线的正最大主应力 Q99 承载指标之比，100 表示相同。",
    )
    for x, label in [
        (130, "求解外形"),
        (302, "载荷"),
        (567, "主网格 0.4 mm"),
        (900, "细网格 0.2 mm"),
        (1230, "沿丝方向扰动"),
    ]:
        q.txt(x, 166, label, 18, MUTE, 600, "middle")
    data = {
        (r["geometry"], r["mode"], r["variant"]): r for r in stats if int(r["height"]) == height
    }
    limit = max(
        2, math.ceil(max(abs(float(r["p99_c_over_line"]) - 1) * 100 for r in data.values()))
    )
    for i, kind in enumerate(TITLES):
        y = 188 + i * 181
        q.rect(31, y, 1418, 172, TINT if i % 2 == 0 else "#FAFBFC", "none", 8)
        outline(q, kind, 130, y + 70)
        q.txt(130, y + 153, TITLES[kind], 18, INK, 700, "middle")
        ns = axes(kind)
        for j, mode in enumerate(ns):
            py = y + 86 + (j - (len(ns) - 1) / 2) * 39
            q.txt(302, py + 6, NAMES[mode], 17, INK, 600, "middle")
            for a, v in enumerate(VIEWS):
                ratio = float(data[kind, mode, v]["p99_c_over_line"])
                pct = 100 * ratio
                x = 530 + 331 * a
                q.line(x - 106, py, x + 106, py, EDGE, 2)
                q.line(x, py - 13, x, py + 13, MUTE, 1.4)
                end = x + 104 * (pct - 100) / limit
                color = TEAL if pct > 100 else RUST
                q.line(x, py, end, py, color, 6)
                q.point(end, py, 5.2, color)
                q.txt(x + 176, py + 6, f"{pct:.1f}", 17, color, 700, "end")
    q.txt(
        35,
        948,
        f"横标范围为 100 ± {limit}。绿色为同心较高，橙色为直线较高。直角臂上端固定，右端导向，三种长条只画中段。",
        17,
        MUTE,
    )
    q.footer("同一形状和加载方式内配对。小差距易受走线和网格影响，不能据此宣称实物强度等效。")
    return q.output()


def main():
    items = normalize(read("data/v2/coupons.csv"), read("data/v2/coupon_response.csv"))
    writecsv(OUT / "coupons.csv", items)
    pairs = comparison(items)
    writecsv(OUT / "shape_transfer.csv", pairs)
    for h in THICKNESS:
        (ART / f"shape_{h}.svg").write_text(plot(pairs, h), "utf8", newline="\n")
    for v in VIEWS:
        chosen = [r for r in pairs if r["variant"] == v]
        print(
            v,
            "C wins",
            sum(r["p99_c_over_line"] > 1 for r in chosen),
            "of",
            len(chosen),
            "C above H",
            sum(r["p99_c_over_h"] > 1 for r in chosen),
        )


if __name__ == "__main__":
    main()
