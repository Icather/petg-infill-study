"""Recompute tier spacing and eligibility from the archived observations.

Only the numeric arrays use the same order as the published pair table. No selection
or stress normalization code from snapshot_v2, study or fracture is called here.
"""

import csv
import hashlib
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results/v2"
RAW = ROOT / "data/v2"
OLD = ("2w-04-crosszag", "4w-08-crosszag", "8w-08-adaptivecubic", "6w-100-concentric")
NEW = (OLD[0], "4w-45-crosszag", "5w-60-concentric", OLD[3])
ALT = "3w-45-crosszag"
TOP5 = (NEW[1], ALT, "2w-45-crosszag", "8w-10-2dlattice", "3w-45-concentric")
FINAL = (NEW[0], TOP5[-1], *NEW[2:])
CHECK = (*NEW, OLD[1], OLD[2], ALT)
SHAPES = ("beam", "thin")
RULES = ("q99", "q95", "q999", "center", "layer", "principal")
FIELDS = [("a_q99", "ax"), ("b_q99", "bend")] + [
    (a + "_" + k, "ax" if a == "x" else "bend")
    for a in ("x", "top", "base")
    for k in ("p99", "p999", "ptail", "z99", "z999", "ztail")
]
EXTRA = [(a + "_" + k, m) for k in RULES[1:] for a, m in (("a", "ax"), ("b", "bend"))]
METRICS = [s + "_" + f for s in SHAPES for f, m in FIELDS]
CRITERIA = ("fit", "light", "general", "high", "ultra")
MODELS = (
    "primary",
    "xy06",
    "xy03",
    "xy02",
    "offset_mesh",
    "left",
    "right",
    "short",
    "stiffer_void",
    "softer_void",
    "penalty",
    "nu_low",
    "nu_high",
    "tight",
    "unit_flow",
    "redistribute",
    "unit_blend",
)


def rows(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def unique(items, key=lambda r: r["case"]):
    out = {key(r): r for r in items}
    if len(out) != len(items):
        raise ValueError("Non-unique records")
    return out


def write(stem, items):
    with (OUT / ("spacing_" + stem + ".csv")).open("w", encoding="utf8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(items[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(items)


def case(name, shape):
    w, d, p = name.split("-", 2)
    return f"{shape}_w{int(w[:-1])}_d{int(d):03d}_{p}_r1"


def ratio(r, base, fields=FIELDS):
    return [float(r[m]) * float(base[k]) / (float(base[m]) * float(r[k])) for k, m in fields]


def check_input():
    table = rows(OUT / "screen_pairs.csv")
    keys = list(unique(table, lambda r: r["setting"]))
    assert len(keys) == 3844
    raw = unique(rows(RAW / "snapshot_solve.csv"))
    opening = unique(rows(RAW / "snapshot_opening.csv"))
    assert set(raw) == set(opening) and len(raw) == 7690
    vox = unique(rows(RAW / "voxel.csv"))
    for k, r in raw.items():
        q = opening[k]
        assert all(r[x] == q[x] for x in ("shape", "model", "ax", "bend", "encoded_sha256"))
        assert (
            r["converged"] == "1"
            and max(float(r["residual_" + i]) for i in ("axial", "bending")) < 2e-5
        )
        if not k.startswith("ideal_"):
            assert r["encoded_sha256"] == vox[k]["encoded_sha256"]
        r.update(q)
    support = {}
    for stem in ("runs", "e2", "fine", "roof", "fine_roof"):
        for r in rows(ROOT / "data/slice" / (stem + ".csv")):
            if r["case"] in vox:
                support.setdefault(r["case"], {}).update(r)
    support.update(unique(rows(RAW / "dense_roof.csv")))
    X = []
    top = []
    cost = []
    for name, r in zip(keys, table, strict=True):
        values = []
        additional = []
        skin = []
        price = []
        for s in SHAPES:
            n = case(name, s)
            base = raw["ideal_" + s]
            obs = raw[n]
            assert obs["model"] == base["model"] and obs["opening_model"] == base["opening_model"]
            values.extend(ratio(obs, base))
            additional.extend(ratio(obs, base, EXTRA))
            for field in ("seconds", "grams"):
                assert float(vox[n][field]) == float(r[s + "_" + field])
                price.append(float(r[s + "_" + field]))
            skin.extend([float(support[n][f]) for f in ("d99", "max_gap_mm")])
        X.append(values + additional)
        top.append(skin)
        cost.append(price)
    X = np.array(X)
    top = np.array(top)
    assert X.shape == (3844, 60) and np.all(np.isfinite(X)) and X.min() > 0
    published = [k.replace("_q99", "") for k in METRICS]
    np.testing.assert_allclose(
        X[:, :40], [[float(r[k]) for k in published] for r in table], rtol=1e-11
    )
    roof = (top <= top[keys.index("2w-08-adaptivecubic")] + [0.15, 0.2, 0.15, 0.2] + 1e-9).all(1)
    good = [roof]
    for name in ("3w-15-zig-zag", "4w-30-cubic", "6w-100-hilbertcurve"):
        good.append(roof & (X + 1e-12 >= X[keys.index(name)]).all(1))
    good.append(roof & (X + 1e-12 >= 0.95).all(1))
    good = np.array(good).T
    for j, level in enumerate(CRITERIA):
        assert np.array_equal(good[:, j], [bool(int(r["pass_" + level])) for r in table])
    assert good.sum(0).tolist() == [3623, 2246, 1570, 408, 0]
    return keys, X, good, np.array(cost), raw, vox


def progress(x, lo, hi):
    span = x[hi] - x[lo]
    if not np.isfinite(x).all() or np.any(span <= 1e-12):
        raise ValueError("Invalid endpoints")
    return (x - x[lo]) / span


def ranking(u, mask, target, rms=False):
    e = np.abs(u - target)
    score = np.sqrt(np.mean(e**2, axis=1)) if rms else e.max(1)
    ids = np.flatnonzero(mask)
    if not len(ids):
        raise ValueError("Empty eligibility mask")
    return sorted((float(score[i]), int(i)) for i in ids)


def selection(keys, X, good, cost):
    a, d = keys.index(NEW[0]), keys.index(NEW[3])
    u = progress(X, a, d)
    balanced = {8, 98, 99, *range(5, 100, 5)}
    even = np.array([int(k.split("-", 2)[1]) in balanced for k in keys])
    assert even.sum() == 3388
    from itertools import product

    included = {
        (int(w[:-1]), int(d), p)
        for key, keep in zip(keys, even, strict=True)
        if keep
        for w, d, p in [key.split("-", 2)]
    }
    pats = {p for _, _, p in included}
    assert len(pats) == 22 and included == set(product(range(2, 9), balanced, pats))
    specs = [
        ("main40", np.arange(40)),
        ("criteria60", np.arange(60)),
        ("P99", [i for i, k in enumerate(METRICS) if k.endswith("_p99")]),
        ("S99", [0, 1, 20, 21]),
        ("thick", range(20)),
        ("thin", range(20, 40)),
        ("rms40", range(40)),
        ("shared_grid", range(40)),
    ]
    out = []
    full = []
    for variant, cols in specs:
        for j in (1, 2):
            keep = good[:, j] & (even if variant == "shared_grid" else True)
            ranking_list = ranking(u[:, cols], keep, j / 3, variant == "rms40")
            candidate = keys.index(NEW[j])
            if variant == "main40":
                assert ranking_list[0][1] == candidate
                for rank, (loss, i) in enumerate(ranking_list, 1):
                    full.append(dict(tier=j + 1, rank=rank, setting=keys[i], max_error=loss))
            loss, win = ranking_list[0]
            second, runner = ranking_list[1]
            own = next((loss for loss, i in ranking_list if i == candidate), None)
            out.append(
                dict(
                    rule=variant,
                    tier=j + 1,
                    eligible=len(ranking_list),
                    winner=keys[win],
                    loss=loss,
                    runner=keys[runner],
                    runner_loss=second,
                    selected=NEW[j],
                    selected_loss=own,
                )
            )
    write("ranking", full)
    write("rules", out)
    summary = []
    pairwise = []
    for label, names in (("cost", OLD), ("spacing", NEW), ("checked", FINAL)):
        ids = [keys.index(k) for k in names]
        assert all(good[i, j] for j, i in enumerate(ids))
        values = u[ids, :40]
        changes = np.diff(values, axis=0)
        if label != "cost":
            assert np.all(changes > 0)
        for j, i in enumerate(ids):
            v = values[j]
            summary.append(
                dict(
                    plan=label,
                    tier=j + 1,
                    setting=keys[i],
                    position_min=v.min(),
                    position_mean=v.mean(),
                    position_max=v.max(),
                    target=j / 3,
                    max_error=np.abs(v - j / 3).max(),
                    worst_metric=METRICS[np.abs(v - j / 3).argmax()] if j in (1, 2) else "",
                    beam_s=int(cost[i, 0]),
                    beam_g=cost[i, 1],
                    thin_s=int(cost[i, 2]),
                    thin_g=cost[i, 3],
                )
            )
        for k, m in enumerate(METRICS):
            line = dict(plan=label, metric=m)
            for j, i in enumerate(ids):
                line[f"level{j + 1}_to_high"] = X[i, k] / X[d, k]
                line[f"level{j + 1}_position"] = values[j, k]
            line.update(
                step12=changes[0, k],
                step23=changes[1, k],
                step34=changes[2, k],
                increasing=int((changes[:, k] > 0).all()),
            )
            pairwise.append(line)
    write("summary", summary)
    write("metrics", pairwise)
    return summary, pairwise


def plot(summary):
    """Fixed coordinates, system fonts and data labels; no plotting library required."""
    svg = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="1160" height="652" viewBox="0 0 1160 652" role="img" aria-labelledby="title desc">',
        '<title id="title">轻载和一般承力在外观至高载区间的位置</title>',
        '<desc id="desc">按两种平放梁主网格的 40 项指标，横线展示极值，圆点展示均值。参考线为三等分目标。</desc>',
        '<rect width="1160" height="652" rx="12" fill="#f8fafc"/>',
        '<g font-family="Microsoft YaHei, Noto Sans CJK SC, sans-serif">',
    ]

    def label(x, y, text, size=17, color="#1e344a", align="start", weight=400):
        svg.append(
            f'<text x="{x}" y="{y}" fill="{color}" font-size="{size}" text-anchor="{align}" font-weight="{weight}">{text}</text>'
        )

    def line(x1, y1, x2, y2, color, width=1, dash="none"):
        svg.append(
            f'<line x1="{x1:.3f}" y1="{y1}" x2="{x2:.3f}" y2="{y2}" stroke="{color}" stroke-width="{width}" stroke-dasharray="{dash}" stroke-linecap="round"/>'
        )

    def at(t):
        return 216 + t * 672

    label(34, 46, "四档之间的差距有多大？", 27, weight=700)
    label(
        34, 81, "以外观档为 0%，高载档为 100%。横线是 40 项指标的最小值至最大值，圆点是均值。", 18
    )
    line(32, 101, 1128, 101, "#cad6e1")
    line(32, 279, 1128, 279, "#cad6e1")
    line(32, 415, 1128, 415, "#cad6e1")
    for i, text in enumerate(("外观  0%", "目标  33.3%", "目标  66.7%", "高载  100%")):
        x = at(i / 3)
        label(x, 138, text, 16, "#475569", "middle", 600)
        line(x, 155, x, 549, "#8194a8", 1.4, "6 5" if i in (1, 2) else "none")
    label(1030, 138, "均值  [最小值, 最大值]", 16, "#475569", "middle", 600)
    for i, (row, y) in enumerate(
        zip((summary[k] for k in (1, 2, 5, 6, 9, 10)), (187, 242, 320, 375, 456, 511), strict=True)
    ):
        c = ("#995221", "#325597", "#006f66")[i // 2]
        label(
            34,
            y + 6,
            ("成本优先", "主模型", "复核后")[i // 2] if i % 2 == 0 else "",
            17,
            c,
            weight=700,
        )
        label(123, y + 6, ("轻载", "一般承力")[i % 2], 17)
        lo, mean, hi = [row["position_" + k] for k in ("min", "mean", "max")]
        line(at(lo), y, at(hi), y, c, 5)
        for v in (lo, hi):
            line(at(v), y - 9, at(v), y + 9, c, 2)
        svg.append(
            f'<circle cx="{at(mean):.3f}" cy="{y}" r="7" fill="{c}" stroke="#f8fafc" stroke-width="2"/>'
        )
        label(
            1030,
            y + 6,
            f"{100 * mean:.1f}  [{100 * lo:.1f}, {100 * hi:.1f}] %",
            17,
            c,
            "middle",
            600,
        )
    line(32, 571, 1128, 571, "#cad6e1")
    label(34, 604, "两种厚度平放梁  /  主网格 0.4 × 0.4 × 0.2 mm  /  负值表示该项低于外观档。", 16)
    label(
        34,
        631,
        "区间反映指标间差异，不能解释为实物首裂载荷或统计置信区间。主模型轻载档在细网格上出现反例。",
        16,
        "#475569",
    )
    svg.append("</g></svg>")
    (ROOT / "assets/v2/spacing.svg").write_text(
        "\n".join(svg) + "\n", encoding="utf-8", newline="\n"
    )


ALL = (*CHECK, *TOP5[2:])


def cases(names):
    return {case(n, s) for n in names for s in SHAPES}


def check_slices(vox):
    from spacing_profiles import make

    repeated = unique(rows(RAW / "spacing_reslice.csv"))
    profiles = unique(rows(RAW / "spacing_profiles.csv"))
    assert set(repeated) == cases(ALL) and set(profiles) == cases(FINAL)
    for n, r in repeated.items():
        for field in ("seconds", "grams", "paths_sha256", "encoded_sha256", "sparse_layers"):
            assert r[field] == vox[n][field], (n, field)
    for name, profile in zip(FINAL, make().values(), strict=True):
        for n in cases([name]):
            r = profiles[n]
            assert r["profile_sha256"] == hashlib.sha256(profile).hexdigest()
            for field in ("seconds", "grams", "paths_sha256"):
                assert r[field] == vox[n][field]
    print("Reslices", len(repeated), "profile trials", len(profiles))


def check_cpu(raw):
    from verify_full import delta

    separate = unique(rows(RAW / "spacing_cpu.csv") + rows(RAW / "spacing_cpu_extra.csv"))
    assert set(separate) == cases(ALL)
    results = []
    for name, row in separate.items():
        ref = raw[name]
        assert float(row["tolerance"]) == 2e-6
        item = delta(row, ref)
        # The ideal-body divisor cancels in a CPU vs GPU comparison.
        err = np.abs(np.asarray(ratio(row, ref)) - 1)
        item.update(max_relative_index_error=err.max(), limiting_field=FIELDS[err.argmax()][0])
        results.append(item)
    peak = max(r["max_relative_index_error"] for r in results)
    assert peak < 1e-3  # A regression tripwire, not a physical uncertainty bound.
    write("cpu_delta", results)
    print("CPU cases", len(results), "largest relative index difference", peak)


def report_model(model, x, plans):
    details = []
    failures = []
    p99 = [i for i, m in enumerate(METRICS) if m.endswith("_p99")]
    for plan, names in plans:
        scores = np.stack([x[n] for n in names])
        u = progress(scores, 0, 3)
        step = np.diff(u, axis=0)
        ordered = (step > 0).all(0)
        ratios = scores[1:] / scores[:-1]
        details.append(
            dict(
                variant=model,
                plan=plan,
                light=names[1],
                general=names[2],
                increasing=int(ordered.sum()),
                increasing_p99=int(ordered[p99].sum()),
                min_ratio=ratios.min(),
                min_ratio_metric=METRICS[ratios.argmin() % 40],
                min_ratio_from=int(ratios.argmin() // 40) + 1,
                min_step=step.min(),
                max_step=step.max(),
                max_step_error=np.abs(step - 1 / 3).max(),
                light_min=u[1].min(),
                light_max=u[1].max(),
                general_min=u[2].min(),
                general_max=u[2].max(),
                light_error=np.abs(u[1] - 1 / 3).max(),
                general_error=np.abs(u[2] - 2 / 3).max(),
                max_error=np.abs(u[1:3] - [[1 / 3], [2 / 3]]).max(),
            )
        )
        for j, k in zip(*np.nonzero(step <= 0), strict=True):
            failures.append(
                dict(
                    variant=model,
                    plan=plan,
                    metric=METRICS[k],
                    lower=names[j],
                    higher=names[j + 1],
                    lower_score=scores[j, k],
                    higher_score=scores[j + 1, k],
                    higher_to_lower=ratios[j, k],
                    change=step[j, k],
                )
            )
    return details, failures


def check_models(keys, X, vox):
    data = unique(rows(RAW / "spacing_models.csv"), lambda r: (r["variant"], r["case"]))
    needed = cases(ALL) | {"ideal_" + s for s in SHAPES}
    assert set(data) == {(m, n) for m in MODELS for n in needed}

    # Rebuild the archived run fingerprint without importing the GPU stack.
    def sha(text):
        return hashlib.sha256(text.encode()).hexdigest()

    def source(file, encoding="utf-8-sig"):
        return (ROOT / "src" / file).read_text(encoding)

    base = sha("".join(source(f) for f in ("elastic.py", "elastic.cu", "criterion.py", "hex8.py")))
    fp = sha(sha(base + source("variants.py")) + source("spacing_check.py", "utf8"))
    assert {r["fp"] for r in data.values()} == {fp}
    for (m, n), r in data.items():
        assert r["path"] == ("ideal" if n.startswith("ideal_") else vox[n]["paths_sha256"])
        tol = 2e-6 if m == "tight" else 2e-5
        assert float(r["tolerance"]) == tol and 0 <= float(r["residual"]) < tol
        assert int(r["iterations"]) > 0
        assert all(0 < float(r[f]) < np.inf for f in ("ax", "bend", *(k for k, _ in FIELDS)))
    previous = unique(rows(RAW / "snapshot_variants.csv"), lambda r: (r["variant"], r["case"]))
    top = rows(OUT / "spacing_ranking.csv")[:5]
    assert tuple(r["setting"] for r in top) == TOP5
    plans = (
        [("cost", OLD), ("spacing", NEW)]
        + [("light_rank_" + str(j), (NEW[0], n, *NEW[2:])) for j, n in enumerate(TOP5[1:-1], 2)]
        + [("checked", FINAL)]
    )
    stats = []
    flags = []
    for m in MODELS:
        values = {}
        for n in ALL:
            x = []
            for s in SHAPES:
                k = (m, case(n, s))
                sub = ratio(data[k], data[m, "ideal_" + s])
                if n in (NEW[0], NEW[3]):
                    np.testing.assert_allclose(
                        sub[:2], [float(previous[k][f]) for f in ("a_q99", "b_q99")], rtol=1e-6
                    )
                x.extend(sub)
            if m == "primary":
                np.testing.assert_allclose(x, X[keys.index(n), :40], rtol=1e-5)
            values[n] = np.asarray(x)
        lines, bad = report_model(m, values, plans)
        stats.extend(lines)
        flags.extend(bad)
    write("sensitivity", stats)
    write("exceptions", flags)
    comparison = []
    for name, seq in plans:
        group = [r for r in stats if r["plan"] == name]
        worst = max(group, key=lambda r: r["max_error"])
        comparison.append(
            dict(
                plan=name,
                light=seq[1],
                general=seq[2],
                n_models=len(group),
                all_increasing=sum(r["increasing"] == 40 for r in group),
                increasing=sum(r["increasing"] for r in group),
                increasing_p99=sum(r["increasing_p99"] for r in group),
                min_ratio=min(r["min_ratio"] for r in group),
                primary_error=group[0]["max_error"],
                worst_error=worst["max_error"],
                worst_model=worst["variant"],
                worst_step_error=max(r["max_step_error"] for r in group),
            )
        )
    write("comparison", comparison)
    print("Model records", len(data), "non-increasing steps", len(flags))
    # A post-hoc ordering check, restricted to the first five light candidates.
    selected = [r["light"] for r in comparison[1:] if r["all_increasing"] == len(MODELS)]
    assert selected == [FINAL[1]], selected
    for r in [*comparison[:2], comparison[-1]]:
        print(r)


def main():
    if not __debug__:
        raise RuntimeError("Run without -O so all checks remain active")
    keys, X, good, cost, raw, vox = check_input()
    print("Eligibility", good.sum(0).tolist())
    summary, _ = selection(keys, X, good, cost)
    check_slices(vox)
    check_models(keys, X, vox)
    check_cpu(raw)
    plot(summary)
    print("Spacing checks complete")


if __name__ == "__main__":
    main()
