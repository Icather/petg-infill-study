"""Exact target interpolation and independent audit against the discrete 1% grid.

Adjacent estimates are displayed only. They never enter the candidate set.
"""

import math
from collections import defaultdict

from all_patterns import LABELS
from build import read
from dense_cases import OUT
from figures_v2 import ART, EDGE, INK, MUTE, RUST, TEAL, TINT, Svg, axis, numbered
from paths import writecsv
from study import setting_from_label


def domain(a, requested=6):
    gap = max(max(a) - min(a), 0.0001)
    power = 10 ** math.floor(math.log10(gap / requested))
    step = next(v * power for v in (1, 2, 2.5, 5, 10) if v * power >= gap / requested)
    lo = math.floor((min(a) - gap * 0.06) / step)
    hi = math.ceil((max(a) + gap * 0.06) / step)
    return [round(step * i, 7) for i in range(lo, hi + 1)]


def audit():
    points = {r["setting"]: r for r in read("results/v2/pairs.csv")}
    response = {r["setting"]: r for r in read("results/v2/opening_pairs.csv")}
    roof = {
        (
            r["shape"],
            r["setting"]
            if "setting" in r
            else "%sw-%02d-%s" % (r["walls"], int(r["density"]), r["pattern"]),
        ): int(r["roof_ok"])
        for r in read("results/v2/points.csv")
    }
    out = []
    for r in read("results/v2/opening_matches.csv"):
        if not r["axis"].endswith("_x") or r["level"] != "high" or int(r["walls"]) not in (0, 6):
            continue
        label = r["axis"]
        shape = r["time_beam"]
        assert label == shape + "_x"
        target = float(r["target"])
        info = {
            k: r[k]
            for k in (
                "level",
                "axis",
                "time_beam",
                "target",
                "walls",
                "pattern",
                "crossings",
                "fast_name",
                "fast_seconds",
                "fast_grams",
                "nearest_name",
                "nearest_S",
            )
        }
        if r.get("interp_left"):
            a, b = r["interp_left"], r["interp_right"]
            w, d, p = setting_from_label(a)
            w2, d2, p2 = setting_from_label(b)
            assert w == w2 and p == p2 == r["pattern"] and d2 - d in (0, 1)
            assert int(r["walls"]) in (0, w) and roof[shape, a] and roof[shape, b]
            x, y = float(response[a][label]), float(response[b][label])
            z = (target - x) / (y - x) if a != b else 0.0
            assert 0 <= z <= 1 and abs((x + z * (y - x)) - target) < 1e-11
            assert abs(d + z - float(r["interp_density"])) < 0.000001
            info.update(
                left=a, right=b, weight_right=z, used_walls=w, density=d + z, left_P=x, right_P=y
            )
            for col in ("seconds", "grams"):
                m, n = [float(points[t][shape + "_" + col]) for t in (a, b)]
                v = m + z * (n - m)
                assert abs(v - float(r["interp_" + col])) < 0.00001
                info[col] = v
            info["source"] = "observed" if a == b else "interpolated"
        else:
            assert not int(r["crossings"])
            info["source"] = "no_crossing"
        out.append(info)
    assert len(out) == 88
    return out


def figure(rows):
    data = sorted(
        [r for r in rows if r["source"] != "no_crossing"], key=lambda r: (r["seconds"], r["grams"])
    )
    assert len({r["target"] for r in rows}) == 1 and len(rows) == 22
    w = rows[0]["walls"]
    h = 12 if rows[0]["time_beam"] == "beam" else 6
    target = 100 * float(rows[0]["target"])
    title = f"相同拉伸指标 P = {target:.2f}% 时的时间和用料"
    q = Svg(1530, 990, title)
    scope = "6 圈墙" if w == "6" else "1 至 8 圈墙"
    q.header(
        "INTERPOLATED COMPARISON   /   PETG",
        title,
        f"{h} mm 厚 · {scope} · 以 6 圈满填希尔伯特在该梁的主拉指标为目标。{len(data)} 种图案有交点，每种只列估时最短的交点。",
    )
    times = [r["seconds"] / 60 for r in data]
    masses = [r["grams"] for r in data]
    xt, yt = domain(times), domain(masses, 7)
    x, y, a, b = 90, 201, 804, 579
    sx, sy = axis(
        q, x, y, a, b, xt, yt, xt[0], xt[-1], yt[0], yt[-1], "整件估时 / min", "整件用料 / g"
    )
    pts = []
    for i, (r, t, g) in enumerate(zip(data, times, masses), 1):
        col = RUST if r["source"] == "observed" else TEAL
        pts.append((sx(t), sy(g), i, col))
        y0 = 197 + (i - 1) * 31
        if i % 2:
            q.rect(954, y0 - 22, 539, 30, TINT)
        q.txt(963, y0, f"{i:02}", 17, col, 700)
        q.txt(1007, y0, LABELS[r["pattern"]], 17, INK, 500)
        q.txt(1244, y0, str(r["used_walls"]), 17, INK, 500, "end")
        for pos, num in ((1330, f"{r['density']:.2f}"), (1414, f"{t:.1f}"), (1490, f"{g:.2f}")):
            q.txt(pos, y0, num, 17, INK, 500, "end")
    numbered(q, pts, x, y, a, b)
    for pos, text in (
        (963, "号"),
        (1007, "图案"),
        (1244, "墙"),
        (1330, "密度 %"),
        (1414, "min"),
        (1490, "g"),
    ):
        q.txt(pos, 160, text, 17, MUTE, 700, "start" if pos < 1040 else "end")
    q.line(954, 171, 1493, 171, EDGE)
    for pos, color, note in [
        (96, RUST, "切片点恰好达到目标"),
        (435, TEAL, "相邻两个整数密度之间的线性估计"),
    ]:
        q.point(pos, 888, 7, color)
        q.txt(pos + 17, 894, note, 18, color, 600)
    q.txt(962, 904, "没有交点的图案不外推。交点总数见数据表。", 15, MUTE)
    q.footer(
        "仅使用本厚度封顶条件合格的相邻切片。小数密度不属于已切片候选，折线交点不保证真实等强，也不参与五档优选。"
    )
    return q.output()


def main():
    out = audit()
    writecsv(OUT / "equal_response.csv", out)
    groups = defaultdict(list)
    for r in out:
        groups[r["time_beam"], r["walls"]].append(r)
    for (s, w), subset in groups.items():
        art = figure(subset)
        (ART / f"equal_{s}_w{w}.svg").write_text(art, "utf8", newline="\n")
        print(s, w, sum(r["source"] != "no_crossing" for r in subset), "available")


if __name__ == "__main__":
    main()
