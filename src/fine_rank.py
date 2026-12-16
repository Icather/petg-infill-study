"""Re-evaluate R1 criteria over the union of the balanced and F1 candidate sets."""

from angles import features
from directions import load_fields, ratios
from paths import writecsv
from rank import RES, SH, LEVELS, BASELINES, assess, dataset, tag, FIELDS
from slice_cases import key
from build import read
import numpy as np


def combined():
    _, g = dataset()
    assert len(g) == 2471
    for r in read("data/slice/fine.csv"):
        k = int(r["walls"]), int(r["density"]), r["pattern"]
        assert r["shape"] not in g.get(k, {})
        g.setdefault(k, {})[r["shape"]] = {
            f: float(r[f])
            for f in (
                "seconds",
                "grams",
                "d99",
                "dmax",
                "A0",
                "A1",
                "A2",
                "W0",
                "W1",
                "W2",
                "wall_g",
                "sparse_g",
            )
        }
    assert len(g) == 3153 and all(set(v) == set(SH) for v in g.values())
    return g


def full_fields(g):
    initial = dataset()[1]
    field, span = load_fields(initial)
    a = {
        r["case"]: features(r, 12 if r["case"].startswith("beam_") else 6)
        for r in read("data/slice/fine_angles.csv")
    }
    gap = {r["case"]: float(r["max_gap_mm"]) for r in read("data/slice/fine_roof.csv")}
    assert len(a) == len(gap) == 1364
    for k in sorted(set(g) - set(initial)):
        field[k] = np.stack([a[key((s, *k, 1))] for s in SH])
        span[k] = np.array([gap[key((s, *k, 1))] for s in SH])
    return field, span


def analyze():
    g = combined()
    field, span = full_fields(g)
    cap = span[BASELINES[0]] + 0.2
    winners = []
    ranks = []
    rat = []
    for i, l in enumerate(LEVELS):
        ratio = ratios(field, i)
        if i:
            for k in sorted(g):
                for j, s in enumerate(SH):
                    rat.append(
                        dict(
                            level=l,
                            setting=tag(k),
                            shape=s,
                            min_ratio=round(float(ratio[k][j].min()), 10),
                        )
                    )
        r1 = next(
            r for r in read("results/directions.csv") if r["scenario"] == "joint" and r["level"] == l
        )
        for variant, scale, w in [
            ("joint", 1.0, None),
            ("target_0.95", 0.95, None),
            ("target_1.05", 1.05, None),
            ("time_weight_0", 1.0, 0),
            ("time_weight_0.5", 1.0, 0.5),
            ("time_weight_1", 1.0, 1),
        ]:
            valid = {k for k in g if (span[k] <= cap).all() and ratio[k].min() >= scale - 1e-10}
            sol = assess(g, i, scale=scale, weight=w, candidates=valid)
            if sol:
                k, score, _ = sol[0]
                best = {s + "_" + f: min(g[c][s][f] for c, _, _ in sol) for s in SH for f in FIELDS}
            else:
                k = None
                score = None
                best = {}
            winners.append(
                dict(
                    level=l,
                    scenario=variant,
                    r1_default=r1["winner"],
                    winner=tag(k) if k else "",
                    score=round(score, 8) if k else "",
                    next_best=tag(sol[1][0]) if len(sol) > 1 else "",
                    feasible=len(sol),
                    pareto=sum(v[2] for v in sol),
                    **best,
                )
            )
            if variant == "joint":
                print(l, len(sol), tag(k), score, sol[1][0], flush=True)
                for j, (c, sc, front) in enumerate(sol, 1):
                    ranks.append(
                        dict(
                            level=l,
                            rank=j,
                            walls=c[0],
                            density=c[1],
                            pattern=c[2],
                            pareto=int(front),
                            score=round(sc, 8),
                        )
                    )
    writecsv(RES / "fine.csv", winners)
    writecsv(RES / "fine_feasible.csv", ranks)
    writecsv(RES / "fine_ratios.csv", rat)


if __name__ == "__main__":
    analyze()
