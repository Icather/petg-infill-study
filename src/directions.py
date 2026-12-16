"""R1 sensitivity. Preserve the longitudinal ranking as a separate output."""

import numpy as np
from angles import features, ANGLES
from paths import writecsv
from slice_cases import key
from rank import RES, dataset, BASELINES, SH, LEVELS, assess, tag
from build import read


def load_fields(g):
    m = {
        r["case"]: features(r, 12 if r["case"].startswith("beam_") else 6)
        for r in read("data/slice/angles.csv")
    }
    roof = {r["case"]: float(r["max_gap_mm"]) for r in read("data/slice/roof.csv")}
    assert len(m) == len(roof) == len(g) * 2
    field = {}
    span = {}
    for k in g:
        field[k] = np.stack([m[key((s, *k, 1))] for s in SH])
        span[k] = np.array([roof[key((s, *k, 1))] for s in SH])
    return field, span


def ratios(field, i):
    # Values by setting, shape and direction. Keep all eta values simultaneously.
    if not i:
        return {k: np.full((2, 4), np.inf) for k in field}
    stop = 1 if i == 1 else 2
    ref = field[BASELINES[i]][:, :, :, :stop]
    return {k: (v[:, :, :, :stop] / ref).min(axis=(2, 3)) for k, v in field.items()}


def scenarios():
    yield "longitudinal", (), False, 1.0, None
    yield "add_transverse", (2,), False, 1.0, None
    yield "add_diagonals", (1, 3), False, 1.0, None
    yield "directions", range(4), False, 1.0, None
    yield "roof", (), True, 1.0, None
    yield "joint", range(4), True, 1.0, None
    for scale in (0.95, 1.05):
        yield f"target_{scale:g}", range(4), True, scale, None
    for w in (0, 0.25, 0.5, 0.75, 1):
        yield f"time_weight_{w:g}", range(4), True, 1.0, w


def run():
    _, g = dataset()
    field, span = load_fields(g)
    cap = span[BASELINES[0]] + 0.2
    rows = []
    allranks = []
    audit = []
    app = []
    for i, level in enumerate(LEVELS):
        ratio = ratios(field, i)
        shortlisted = {BASELINES[i]}
        for option, ids, roof, scale, w in scenarios():
            allowed = {
                k
                for k in g
                if (not roof or (span[k] <= cap).all())
                and (not ids or np.min(ratio[k][:, ids]) >= scale - 1e-10)
            }
            sol = assess(g, i, candidates=allowed, weight=w, scale=scale)
            best = sol[0] if sol else None
            rows.append(
                dict(
                    level=level,
                    scenario=option,
                    feasible=len(sol),
                    pareto=sum(x[2] for x in sol),
                    winner=tag(best[0]) if best else "",
                    score=round(best[1], 8) if best else "",
                    next_best=tag(sol[1][0]) if len(sol) > 1 else "",
                )
            )
            if option in ("longitudinal", "joint"):
                print(level, option, len(sol), tag(best[0]), round(best[1], 6), flush=True)
                shortlisted.update(k for k, v, front in sol if front)
            if option == "joint":
                for j, (k, v, front) in enumerate(sol, 1):
                    allranks.append(
                        dict(
                            level=level,
                            rank=j,
                            walls=k[0],
                            density=k[1],
                            pattern=k[2],
                            pareto=int(front),
                            score=round(v, 8),
                        )
                    )
        for k in sorted(shortlisted):
            for j, shape in enumerate(SH):
                audit.append(
                    dict(
                        level=level,
                        setting=tag(k),
                        shape=shape,
                        span_mm=span[k][j],
                        span_cap_mm=round(cap[j], 6),
                        **{f"dir_{d}": round(r, 7) if i else "" for d, r in zip(ANGLES, ratio[k][j])},
                    )
                )
        for k in sorted(g):
            for j, s in enumerate(SH):
                if i:
                    app.append(
                        dict(
                            level=level,
                            setting=tag(k),
                            shape=s,
                            min_ratio=round(float(ratio[k][j].min()), 10),
                        )
                    )
    writecsv(RES / "directions.csv", rows)
    writecsv(RES / "joint_feasible.csv", allranks)
    writecsv(RES / "direction_audit.csv", audit)
    writecsv(RES / "direction_ratios.csv", app)


if __name__ == "__main__":
    run()
