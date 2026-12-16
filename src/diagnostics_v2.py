"""Decision margins, anchor comparisons, density reversals and precracked beams.

These are descriptive contrasts of deterministic calculations. The observations
are neither physical replicates nor a random subsample of independent parts.
"""

from collections import defaultdict

import numpy as np

from all_patterns import LABELS
from build import read
from dense_cases import OUT
from fracture import DIMS, RULES, Opening
from guard import POST
from paths import writecsv
from rank import tag
from study import CONTROL, HILBERT, LEVELS, MODES, PN, load_study, setting

CHECKS = tuple(c + "_" + m for c in POST for m in MODES) + tuple(
    a + "_" + q for a in DIMS for q in RULES
)


def screens(st, op):
    arr = np.concatenate([*(st.scores[t] for t in POST), op.value.reshape(st.n, -1)], axis=1)
    assert arr.shape == (st.n, len(CHECKS)) and arr.min() > 0
    return arr


def against_reference(st, op, arr):
    """Hold every comparator (thickness, sign, criterion) at the same cell."""
    c = st.loc[HILBERT]
    keys = [HILBERT, (6, 100, "concentric")]
    keys.extend(
        k for k in st.keys if k[1] == 100 or k in CONTROL[:3] or k[0] == 6 and k[1] in (25, 50)
    )
    for name in ("resistant", "guarded", "five_levels", "alternatives"):
        keys.extend(setting(r) for r in read(f"results/v2/{name}.csv") if r["status"] == "eligible")
    rows = []
    for k in dict.fromkeys(keys):
        i = st.loc[k]
        a = arr[i] / arr[c]
        b = a[-36:]
        w = CHECKS[a.argmin()]
        s = st.s[i] / st.s[c]
        rows.append(
            dict(
                **st.record(i),
                min_p99=op.web[i].min(),
                min_36=op.low[i],
                opening_met=int((b >= 1.0 - 1.0e-12).sum()),
                opening_min=b.min(),
                opening_max=b.max(),
                tight_opening=CHECKS[-36:][b.argmin()],
                vm_met=int((s >= 1 - 1.0e-12).sum()),
                vm_min=s.min(),
                vm_max=s.max(),
                main_screen_min=a.min(),
                tightest=w,
                **{f"vs_high_{name}": a[j] for j, name in enumerate(CHECKS)},
                beam_saved_s=int(st.cost[c, 0] - st.cost[i, 0]),
                thin_saved_s=int(st.cost[c, 2] - st.cost[i, 2]),
                beam_extra_g=round(st.cost[i, 1] - st.cost[c, 1], 2),
                thin_extra_g=round(st.cost[i, 3] - st.cost[c, 3], 2),
            )
        )
    return rows


def ceilings(st, op, arr):
    """Upper bounds on the best possible floor, before wider and solver challenges."""
    rows = []
    for label, values in (
        ("vm4", st.s),
        ("positive6", op.web),
        ("opening36", op.value.reshape(st.n, -1)),
        ("post_and_opening", arr),
    ):
        low = values.min(axis=1)
        for w in range(9):
            base = st.roof & ((st.w == w) if w else True)
            top = low[base].max()
            for frac in (0.80, 0.85, 0.90, 0.925, 0.95, 0.975, 0.99, 1.0, float(top)):
                mask = base & (low >= frac - 1e-12)
                rec = dict(
                    scope=label,
                    wall_filter=w,
                    threshold=frac,
                    at_max=int(frac == top),
                    eligible=mask.sum(),
                    maximum=top,
                )
                if mask.any():
                    i, excess, _ = st.order(mask, front=False)[0]
                    rec.update(**st.record(i), floor=low[i], score=excess)
                rows.append(rec)
    return rows


def margins(st, op, arr):
    rows = []
    cumulative = st.roof.copy()
    for lvl in range(1, 5):
        base = arr[st.loc[CONTROL[lvl]]] if lvl < 4 else np.full(arr.shape[1], 0.95)
        ratio = arr / base
        cumulative &= ratio.min(axis=1) >= 1 - 1e-12
        for margin in (0.0, 0.001, 0.005, 0.01, 0.02, 0.05, 0.10):
            keep = st.roof & (ratio.min(axis=1) >= 1 + margin - 1e-12)
            item = dict(
                level=LEVELS[lvl],
                margin=margin,
                eligible=keep.sum(),
                cumulative_at_zero=int(cumulative.sum()),
            )
            if keep.any():
                i, exc, _ = st.order(keep, front=False)[0]
                item.update(
                    **st.record(i),
                    score=exc,
                    min_ratio=ratio[i].min(),
                    tightest=CHECKS[ratio[i].argmin()],
                    opening_floor=op.low[i],
                )
            rows.append(item)
    return rows


def reversals(st, op):
    """All adjacent reported integer densities, including unprintable-roof cases."""
    out = []
    for p in LABELS:
        for w in range(1, 9):
            ii = np.flatnonzero((st.p == PN[p]) & (st.w == w))
            assert np.all(np.diff(st.d[ii]) == 1)
            for name, v in [
                *zip(MODES, st.s.T),
                *zip(DIMS, op.web.T),
                ("opening_min", op.low),
                ("thick_s", st.cost[:, 0]),
                ("thin_s", st.cost[:, 2]),
            ]:
                diff = np.diff(v[ii])
                j = int(diff.argmin())
                threshold = 1.0 if name.endswith("_s") else 0.005
                out.append(
                    dict(
                        pattern=p,
                        walls=w,
                        metric=name,
                        pairs=len(diff),
                        declines=int((diff < -1.0e-9).sum()),
                        threshold=threshold,
                        declines_over=int((diff < -threshold - 1.0e-9).sum()),
                        min_diff=diff[j],
                        density_from=st.d[ii[j]],
                        density_to=st.d[ii[j + 1]],
                    )
                )
    return out


def precrack(rows):
    def cell(r):
        return r["shape"], r["xy_mm"], r["face"], r["mode"], r["from_mm"], r["to_mm"]

    base = {cell(r): r for r in rows if r["setting"] == tag(HILBERT)}
    groups = defaultdict(list)
    pairs = []
    for a in rows:
        b = base[cell(a)]
        ok = a["status"] == b["status"] == "valid"
        row = {
            k: a[k]
            for k in ("setting", "shape", "xy_mm", "face", "mode", "from_mm", "to_mm", "status")
        }
        row.update(reference_status=b["status"], paired=int(ok))
        for f in ("gross", "product", "lower", "upper"):
            key = "ratio_" + f
            if ok and float(b[key]) > 0:
                row[key] = float(a[key]) / float(b[key])
        groups[a["setting"], a["xy_mm"]].append(row)
        pairs.append(row)
    summary = []
    for (setting_name, spacing), items in groups.items():
        assert len(items) == 24
        for f in ("gross", "product", "lower", "upper"):
            key = "ratio_" + f
            d = np.array([i[key] for i in items if key in i])
            a = dict(
                setting=setting_name,
                xy_mm=spacing,
                area=f,
                total=len(items),
                comparable=len(d),
                met=int((d >= 1.0 - 1e-12).sum()),
            )
            if len(d):
                a.update(min_ratio=d.min(), median=np.median(d), max_ratio=d.max())
            summary.append(a)
    return pairs, summary


def main():
    st = load_study()
    op = Opening(st)
    arr = screens(st, op)
    contrast = against_reference(st, op, arr)
    writecsv(OUT / "vs_hilbert.csv", contrast)
    writecsv(OUT / "ceilings.csv", ceilings(st, op, arr))
    writecsv(OUT / "margins.csv", margins(st, op, arr))
    writecsv(OUT / "reversals.csv", reversals(st, op))
    q, r = precrack(read("results/v2/slit_drive.csv"))
    writecsv(OUT / "slit_vs_h.csv", q)
    writecsv(OUT / "slit_vs_h_summary.csv", r)
    print(len(contrast), "reference contrasts and", len(q), "crack increments.")
    print(
        "Ceilings for VM, six principal components, 36 opening cells and all postprocessing",
        *(
            f"{x[st.roof].max():.6f}"
            for x in (st.minimum, op.web.min(axis=1), op.low, arr.min(axis=1))
        ),
    )


if __name__ == "__main__":
    main()
