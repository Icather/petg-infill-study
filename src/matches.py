"""Operational meanings of equal strength. No smoothing or extrapolation across missing cases."""

import numpy as np

from all_patterns import LABELS
from dense_cases import OUT
from paths import writecsv
from rank import tag
from study import HILBERT, LEVELS, MODES, PN, load_study

HALF_WIDTH = 0.02
AXES = (*MODES, "weakest", "relative_high")


def component(st, axis):
    if axis == "relative_high":
        return (st.s / st.s[st.loc[HILBERT]]).min(axis=1), st.roof
    if axis == "weakest":
        return st.minimum, st.roof
    j = MODES.index(axis)
    return st.s[:, j], st.roof2[:, j // 2]


def fields(st, i, x, j, prefix):
    return {
        prefix + "_name": tag(st.keys[i]),
        prefix + "_S": float(x[i]),
        prefix + "_seconds": int(st.cost[i, 2 * j]),
        prefix + "_grams": float(st.cost[i, 2 * j + 1]),
    }


def match(st, ids, x, y, j, interpolate):
    """Indices in wall, density order for one pattern. Keep all within-band candidates in the UI."""
    result = {"valid": len(ids), "meets": 0, "near": 0, "crossings": 0}
    if not len(ids):
        return result
    t = st.cost[:, 2 * j]
    g = st.cost[:, 2 * j + 1]
    result.update(low=float(min(x[ids])), high=float(max(x[ids])))
    passed = ids[x[ids] >= y - 1.0e-12]
    result["meets"] = len(passed)
    if len(passed):
        i = min(passed, key=lambda i: (t[i], g[i], -x[i], i))
        result.update(fields(st, i, x, j, "fast"))
        i = min(passed, key=lambda i: (g[i], t[i], -x[i], i))
        result.update(fields(st, i, x, j, "lightest"))
    near = ids[np.abs(x[ids] - y) <= HALF_WIDTH + 1.0e-12]
    result["near"] = len(near)
    if len(near):
        i = min(near, key=lambda i: (abs(x[i] - y), t[i], g[i], i))
        result.update(fields(st, i, x, j, "nearest"))
        i = min(near, key=lambda i: (t[i], g[i], abs(x[i] - y), i))
        result.update(fields(st, i, x, j, "fast_near"))
    if interpolate:
        hits = []
        for i in ids[np.abs(x[ids] - y) <= 1.0e-12]:
            hits.append((t[i], g[i], st.w[i], float(st.d[i]), i, i))
        for a, b in zip(ids[:-1], ids[1:]):
            if st.w[a] != st.w[b] or st.d[b] != st.d[a] + 1:
                continue
            if (x[a] - y) * (x[b] - y) >= 0 or min(abs(x[a] - y), abs(x[b] - y)) <= 1.0e-12:
                continue
            z = (y - x[a]) / (x[b] - x[a])
            hits.append(
                (t[a] + z * (t[b] - t[a]), g[a] + z * (g[b] - g[a]), st.w[a], st.d[a] + z, a, b)
            )
        result["crossings"] = len(hits)
        if hits:
            sec, gm, w, d, a, b = min(hits)
            result.update(
                interp_left=tag(st.keys[a]),
                interp_right=tag(st.keys[b]),
                interp_wall=w,
                interp_density=round(d, 6),
                interp_seconds=round(sec, 5),
                interp_grams=round(gm, 5),
            )
    return result


def targets(st, axis):
    if axis == "relative_high":
        return [("hilbert", 1.0)]
    if axis == "weakest":
        return [("dense95", 0.95), ("dense90", 0.9)]
    idx = MODES.index(axis)
    res = [
        (LEVELS[level], st.targets(level)[idx]) for level in (1, 2, 3) if st.targets(level)[idx] > 0
    ]
    return res + [("dense60", 0.6), ("dense80", 0.80), ("dense95", 0.95)]


def compare(st):
    result = []
    for axis in AXES:
        x, ok = component(st, axis)
        geo = range(2) if axis not in MODES else (MODES.index(axis) // 2,)
        for p in LABELS:
            valid = np.flatnonzero(ok & (st.p == PN[p]))
            for w in (0, *range(1, 9)):
                ids = valid[st.w[valid] == w] if w else valid
                for rule, y in targets(st, axis):
                    for j in geo:
                        result.append(
                            dict(
                                axis=axis,
                                target_name=rule,
                                target=y,
                                walls=w,
                                time_beam=("beam", "thin")[j],
                                pattern=p,
                                **match(st, ids, x, y, j, axis in MODES),
                            )
                        )
    return result


def bracket(st):
    rows = []
    for j, axis in enumerate(MODES):
        x, roof = component(st, axis)
        c = 2 * (j // 2)
        for w in range(1, 9):
            for d in range(1, 100):
                a, b = [st.loc[w, d, p] for p in ("grid", "hilbertcurve")]
                lo, hi = sorted((x[a], x[b]))
                t0, t1 = sorted((st.cost[a, c], st.cost[b, c]))
                count = 0
                for pat in LABELS:
                    if pat in ("grid", "hilbertcurve"):
                        continue
                    i = st.loc[w, d, pat]
                    if lo < x[i] < hi and t0 < st.cost[i, c] < t1:
                        count += 1
                        rows.append(
                            dict(
                                axis=axis,
                                walls=w,
                                density=d,
                                pattern=pat,
                                grid_S=x[a],
                                candidate_S=x[i],
                                hilbert_S=x[b],
                                grid_sec=st.cost[a, c],
                                candidate_sec=st.cost[i, c],
                                hilbert_sec=st.cost[b, c],
                                meets_roof=int(roof[i]),
                                all_meet_roof=int(roof[a] and roof[i] and roof[b]),
                                min_gap_pp=round(float(100 * min(hi - x[i], x[i] - lo)), 6),
                                min_gap_seconds=min(t1 - st.cost[i, c], st.cost[i, c] - t0),
                            )
                        )
    return rows


def main():
    st = load_study()
    matched = compare(st)
    writecsv(OUT / "same_strength.csv", matched)
    inside = bracket(st)
    writecsv(OUT / "between.csv", inside)
    print(len(matched), "comparisons,", len(inside), "strictly interior points")


if __name__ == "__main__":
    main()
