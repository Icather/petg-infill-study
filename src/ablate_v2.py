"""Sensitivity of selection and aggregate exploration. Only two beam roofs are used here."""

import numpy as np

from all_patterns import LABELS
from build import read
from dense_cases import OUT
from paths import writecsv
from rank import tag
from select_v2 import criterion_mask, select_band
from study import CONTROL, CRITERIA, LEVELS, PN, STRAIGHT, Study, load_study, setting


def scenarios(st, l):
    mask = st.allowed(l)
    yield "primary", mask, {}
    yield "initial_4112", mask & st.first, {}
    yield "uniform_3388", mask & st.balanced, {}
    yield "original_walls_2_to_8", mask & (st.w >= 2), {}
    yield "shared_1_to_99", mask & (st.d < 100), {}
    yield "no_roof", st.allowed(l, roof=False), {}
    yield "cumulative", st.allowed(l, cumulative=True), {}
    yield "fastest", mask, {"weights": [0.5, 0, 0.5, 0]}
    yield "lightest", mask, {"weights": [0, 0.5, 0, 0.5]}
    yield "equal_mean", mask, {"weights": [0.25] * 4}
    for w in range(1, 9):
        yield "fixed_wall_" + str(w), mask & (st.w == w), {}
        if l == 3:
            yield "anchor_wall_" + str(w), st.allowed(l, reference=(w, 100, "hilbertcurve")), {}
    if l == 0:
        return
    if l < 4:
        yield "exclude_reference", mask & (np.arange(st.n) != st.loc[CONTROL[l]]), {}
    for name in CRITERIA[1:]:
        yield name, st.allowed(l, criterion=name), {}
    for v in (0.95, 0.98, 1.02, 1.05):
        yield "target_" + str(v), st.allowed(l, scale=v), {}
    if l == 1:
        t = st.s[st.loc[CONTROL[l]]]
        yield "light_also_bend", st.roof & np.all(st.s >= t - 1e-12, axis=1), {}
    for shape, j in (("beam", 0), ("thin", 1)):
        valid = st.allowed(l, roof=False, modes=[2 * j, 2 * j + 1]) & st.roof2[:, j]
        yield shape + "_only", valid, {"columns": (2 * j, 2 * j + 1)}
    if l >= 2:
        yield "axial_only", st.allowed(l, modes=[0, 2]), {}
        yield "bending_only", st.allowed(l, modes=[1, 3]), {}
    if l == 3:
        yield "robust_postprocess", criterion_mask(st, "robust_high"), {}
    if l == 4:
        for cutoff in (0.90, 0.92, 0.93, 0.94, 0.98):
            yield "ideal_" + str(cutoff), st.allowed(4, ultra=cutoff), {}
        for cutoff in (0.95, 0.98, 1.0):
            yield "printed_" + str(cutoff), st.allowed(4, ultra=st.s[st.loc[STRAIGHT]] * cutoff), {}
        for name in ("nearest", "plateau"):
            yield name, select_band(st, st.roof, name), {}


def sensitivity(st):
    out = []
    for l, label in enumerate(LEVELS):
        for case, ok, options in scenarios(st, l):
            order = st.order(ok, front=False, **options)
            meta = dict(level=label, scenario=case, pass_beams=int(ok.sum()))
            if order:
                i, score, _ = order[0]
                meta.update(score=score, **st.record(i))
            out.append(meta)
    return out


def by_pattern(st):
    out = []
    for l, label in enumerate(LEVELS):
        mask = st.allowed(l)
        for pat in LABELS:
            for w in (0, *range(1, 9)):
                use = st.p == PN[pat]
                if w:
                    use &= st.w == w
                ids = use & st.roof
                order = st.order(mask & ids)
                row = dict(
                    level=label,
                    pattern_id=pat,
                    wall_filter=w,
                    choices=int(use.sum()),
                    roof_ok=int(ids.sum()),
                    eligible=len(order),
                    frontier=sum(x[2] for x in order),
                )
                if order:
                    i, score, _ = order[0]
                    row.update(**st.record(i), score_within_subset=score)
                if ids.any():
                    a = np.argmax(np.where(ids, st.minimum, -np.inf))
                    row.update(best_weakest=st.minimum[a], strongest=tag(st.keys[a]))
                out.append(row)
    return out


def actual_grid(st):
    out = []
    for j, sh in enumerate(("beam", "thin")):
        for p in LABELS:
            for w in range(1, 9):
                ids = np.flatnonzero((st.w == w) & (st.p == PN[p]))
                r = [st.rows[k][j] for k in ids]
                t = np.array([x["seconds"] for x in r])
                g = np.array([x["grams"] for x in r])
                a = st.s[ids, 2 * j]
                b = st.s[ids, 2 * j + 1]
                out.append(
                    dict(
                        shape=sh,
                        pattern=p,
                        walls=w,
                        n=len(r),
                        min_sec=t.min(),
                        max_sec=t.max(),
                        min_g=g.min(),
                        max_g=g.max(),
                        max_a=a.max(),
                        max_b=b.max(),
                        min_a=a.min(),
                        min_b=b.min(),
                        max_a_density=st.d[ids[a.argmax()]],
                        max_b_density=st.d[ids[b.argmax()]],
                        time_falls_gt30s=int((np.diff(t) < -30).sum()),
                        mass_falls_gt01g=int((np.diff(g) < -0.10000001).sum()),
                        a_falls_gt1pp=int((np.diff(a) < -0.01).sum()),
                        b_falls_gt1pp=int((np.diff(b) < -0.01).sum()),
                        roof_pass=int(st.roof2[ids, j].sum()),
                    )
                )
    return out


def locked_points():
    base = {r["shape"]: r for r in read("data/v2/fea.csv") if r["case"].startswith("ideal_")}
    alt = {
        r["case"]: r for r in read("data/v2/fea_locked.csv") + read("data/v2/fea_one_locked.csv")
    }
    for r in read("data/v2/locked.csv") + read("data/v2/one_locked.csv"):
        x = alt[r["case"]]
        assert x["encoded_sha256"] == r["encoded_sha256"] and int(x["converged"]) == 1
        b = base[r["shape"]]
        assert x["model"] == b["model"]
        rec = dict(
            case=r["case"],
            shape=r["shape"],
            walls=int(r["walls"]),
            density=int(r["density"]),
            pattern=r["pattern"],
            seconds=int(r["seconds"]),
            grams=float(r["grams"]),
            d99=float(r["d99"]),
            max_gap_mm=float(r["max_gap_mm"]),
            sparse_layers=int(r["sparse_layers"]),
            sparse_g=float(r["sparse_g"]),
            wall_g=float(r["wall_g"]),
            material=float(x["material"]),
            overlap=float(r["overlap_fraction"]),
        )
        for m, k in (("a", "ax"), ("b", "bend")):
            for c in CRITERIA:
                f = m + "_" + c
                stiff = float(x[k]) / float(b[k])
                rec[f] = stiff if c == "stiffness" else stiff * float(b[f]) / float(x[f])
        yield rec


def locked(st):
    points = list(locked_points())
    assert len(points) == 1584
    source = [r for pair in st.rows for r in pair if r["pattern"] != "lockedzag"]
    alt = Study(source + points)
    assert st.keys == alt.keys
    zeros = {(r["shape"], int(r["walls"])): r for r in read("data/v2/empty_beams.csv")}
    for r in points:
        i = alt.loc[setting(r)]
        j = int(r["shape"] == "thin")
        z = zeros[r["shape"], r["walls"]]
        r.update(
            roof_ok=int(alt.roof2[i, j]),
            pair_ok=int(alt.roof[i]),
            delta_seconds=r["seconds"] - int(z["seconds"]),
            delta_g=round(r["grams"] - float(z["grams"]), 2),
        )
    writecsv(OUT / "locked_points.csv", points)
    out = []
    for x, label in ((st, "default"), (alt, "coupled")):
        for i, level in enumerate(LEVELS):
            for name, scope in (
                ("all", np.ones(x.n, dtype=bool)),
                ("locked", x.p == PN["lockedzag"]),
            ):
                order = x.order(x.allowed(i) & scope)
                row = dict(configuration=label, level=level, scope=name, eligible=len(order))
                if order:
                    q, score, _ = order[0]
                    row.update(score=score, **x.record(q))
                out.append(row)
    return out


def matched_components(st):
    """Effects of varying walls for a fixed density or density for a fixed wall count."""
    rows = []
    for shape, j in (("beam", 0), ("thin", 1)):
        for w0, d0, w1, d1 in [
            (2, 10, 6, 10),
            (2, 25, 6, 25),
            (2, 50, 6, 50),
            (2, 90, 6, 90),
            (2, 15, 2, 30),
            (4, 15, 4, 30),
            (6, 15, 6, 30),
            (6, 50, 6, 90),
            (6, 90, 6, 99),
        ]:
            for p in LABELS:
                i, k = st.loc[w0, d0, p], st.loc[w1, d1, p]
                rows.append(
                    dict(
                        shape=shape,
                        pattern=p,
                        w0=w0,
                        d0=d0,
                        w1=w1,
                        d1=d1,
                        delta_seconds=int(st.cost[k, 2 * j] - st.cost[i, 2 * j]),
                        delta_grams=round(st.cost[k, 2 * j + 1] - st.cost[i, 2 * j + 1], 2),
                        delta_a_pp=round(100 * (st.s[k, 2 * j] - st.s[i, 2 * j]), 5),
                        delta_b_pp=round(100 * (st.s[k, 2 * j + 1] - st.s[i, 2 * j + 1]), 5),
                    )
                )
    return rows


def main():
    st = load_study()
    for fn, fun in (
        ("sensitivity", sensitivity),
        ("patterns", by_pattern),
        ("shape_response", actual_grid),
        ("wall_density", matched_components),
        ("locked_sensitivity", locked),
    ):
        out = fun(st)
        writecsv(OUT / (fn + ".csv"), out)
        print(fn, len(out))


if __name__ == "__main__":
    main()
