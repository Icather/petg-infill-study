"""Rebuild the published finite snapshot without a slicer, GPU or network."""

from pathlib import Path

import numpy as np

from build import read
from coupon_summary import comparison, normalize
from figures_v2 import LABELS, curve_grid, paired_plot, time_cloud
from fracture import AXES, RULES, Opening, fields, resistant_post
from guard import POST
from paths import writecsv
from rank import tag
from study import CONTROL, LEVELS, SHAPES, Study, merged, setting

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results/v2"
ART = ROOT / "assets/v2"


def source(k):
    return read("data/v2/" + k + ".csv")


def save(name, rows):
    writecsv(OUT / (name + ".csv"), rows)


def main():
    st = Study(merged(False, snapshot=True), partial=True)
    assert st.n == 3844
    op = Opening(st, snapshot=True)
    masks = [resistant_post(st, op, l, POST) for l in range(5)]
    table = []
    for l, mask in enumerate(masks):
        order = st.order(mask, front=False)
        record = dict(level=LEVELS[l], eligible=len(order))
        if order:
            i, excess, _ = order[0]
            record.update(st.record(i), cost_excess=excess)
        table.append(record)
        print(LEVELS[l], len(order), record.get("setting", "empty"))
    save("screen", table)
    best = int(st.minimum.argmax())
    print("maximin S", st.keys[best], st.minimum[best])
    rows = []
    for i in range(st.n):
        r = st.record(i)
        r.update(
            roof=int(st.roof[i]), **{"pass_" + LEVELS[l]: int(m[i]) for l, m in enumerate(masks)}
        )
        for j, shape in enumerate(SHAPES):
            for a, axis in enumerate(AXES):
                for t, rule in enumerate(RULES):
                    r[f"{shape}_{axis}_{rule}"] = op.value[i, j, a, t]
        rows.append(r)
    save("screen_pairs", rows)
    ref = CONTROL[3]
    hi = st.loc[ref]
    info = []
    for k in (
        ref,
        (6, 100, "concentric"),
        (6, 100, "zig-zag"),
        (5, 90, "concentric"),
        (6, 90, "concentric"),
    ):
        i = st.loc[k]
        v = op.value[i] / op.value[hi]
        info.append(
            dict(
                setting=tag(k),
                checks=int((v >= 1 - 1e-12).sum()),
                minimum=v.min(),
                beam_seconds=st.cost[i, 0],
                beam_grams=st.cost[i, 1],
            )
        )
    base = {x["shape"]: x for x in source("snapshot_opening") if x["case"].startswith("ideal_")}
    single = {x["case"]: x for x in source("single_solve")}
    slices = {x["case"]: x for x in source("one")}
    for pattern in ("hilbertcurve", "concentric", "zig-zag"):
        vs = []
        for j, s in enumerate(SHAPES):
            key = f"{s}_w1_d100_{pattern}_r1"
            x = next(r for r in source("single_opening") if r["case"] == key)
            a = single[key]
            assert (
                a["converged"] == "1"
                and max(float(a["residual_" + m]) for m in ("axial", "bending")) < 2e-5
            )
            assert x["opening_model"] == base[s]["opening_model"]
            assert x["model"] == a["model"] == base[s]["model"]
            assert x["encoded_sha256"] == a["encoded_sha256"] == slices[key]["encoded_sha256"]
            scale = np.array([float(x[c]) / float(base[s][c]) for c in ("ax", "bend", "bend")])
            vs.append(scale[:, None] * fields(base[s]) / fields(x) / op.value[hi, j])
        v = np.stack(vs)
        cost = slices["beam_w1_d100_" + pattern + "_r1"]
        info.append(
            dict(
                setting=tag((1, 100, pattern)),
                checks=int((v >= 1 - 1e-12).sum()),
                minimum=v.min(),
                beam_seconds=cost["seconds"],
                beam_grams=cost["grams"],
            )
        )
    save("high_checks", info)
    pool = [st.loc[(6, 25, p)] for p in LABELS]
    interval = []
    for i in pool:

        def inside(a):
            u, v = [a[st.loc[6, 25, p]] for p in ("grid", "hilbertcurve")]
            return int(np.all((a[i] > np.minimum(u, v)) & (a[i] < np.maximum(u, v))))

        interval.append(
            dict(
                both_times=inside(st.cost[:, ::2]),
                six_P=inside(op.web),
                four_S=inside(st.s),
                **st.record(i),
            )
        )
    save("between25", interval)
    print(
        "between", [(x["pattern"], x["four_S"]) for x in interval if x["both_times"] and x["six_P"]]
    )
    v = source("snapshot_variants")
    lookup = {(r["variant"], setting(r), r["shape"]): r for r in v}
    assert len(lookup) == len(v) == 510
    tests = []
    for k in sorted({setting(r) for r in v}):
        for variant in sorted({r["variant"] for r in v}):
            g = [
                float(lookup[variant, k, s][a]) / float(lookup[variant, ref, s][a])
                for s in SHAPES
                for a in ("a_q99", "b_q99")
            ]
            tests.append(
                dict(
                    setting=tag(k), variant=variant, minimum=min(g), passed=int(min(g) >= 1 - 1e-12)
                )
            )
    save("sensitivity_high", tests)
    for k in ("6w-90-concentric", "6w-100-concentric", "6w-100-zig-zag"):
        vals = [r["minimum"] for r in tests if r["setting"] == k]
        print(k, sum(x >= 1 - 1e-12 for x in vals), min(vals))
    pts = normalize(source("snapshot_coupons"), source("snapshot_coupon_output"), True)
    save("shapes", pts)
    save("shapes_matched", comparison(pts))
    for d in (50, 99, 100):
        choose = {
            (r["geometry"], r["height"], r["mode"], r["pattern"]): r["p99"]
            for r in pts
            if r["variant"] == "regular" and r["density"] == d and r["walls"] == 6
        }
        z = [
            v / choose[geo, h, m, "zig-zag"]
            for (geo, h, m, p), v in choose.items()
            if p == "concentric"
        ]
        assert len(z) == 26
        print(d, sum(x > 1 for x in z), min(z), max(z))
    import physical_v2 as trial

    def plan(arms, n, quick=False):
        schedule = trial.design(arms, n, quick)
        for item in schedule:
            w, d, p = arms[item["arm"]]
            s = "thin" if item["thickness"] == 6 else "beam"
            key = f"{s}_w{w}_d{d:03}_{p}_r1"
            rec = slices[key] if w == 1 else st.rows[st.loc[w, d, p]][SHAPES.index(s)]
            assert rec["case"] == key
            item.update(case=key, estimate_s=int(rec["seconds"]), estimate_g=float(rec["grams"]))
        return schedule

    records = list(trial.planning())
    save("power", records)
    n = min(
        x["n_pairs_per_stratum"]
        for x in records
        if x["assumed_clear_win"] == 0.8 and x["all_six_lower"] >= 0.8
    )
    assert n == 30
    costs = []
    for name, jobs in (
        ("pilot9", plan(trial.QUICK, 3, True)),
        ("confirmation", plan({"reference": ref, "comparison": (6, 100, "concentric")}, n)),
    ):
        save(name + "_order", jobs)
        save(name + "_form", trial.blank(jobs))
        costs.append(trial.budget(name, jobs))
    save("trial_costs", costs)
    print(costs[0])

    for name, svg in {
        "sample_curves": curve_grid(st, 0, early=True, op=op),
        "sample_thin": curve_grid(st, 1, early=True, op=op),
        "sample_time": time_cloud(st, op=op),
        "sample_match": paired_plot(st, op=op),
        "sample_high": paired_plot(st, mode="joint", op=op),
    }.items():
        (ART / (name + ".svg")).write_text(svg, encoding="utf8", newline="\n")


if __name__ == "__main__":
    main()
