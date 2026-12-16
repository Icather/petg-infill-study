"""Finite-grid decision rule. No material allowable or service rating is inferred."""

import csv
import itertools
import numpy as np
from slice_cases import BASELINES, DENSITY, PATTERNS, WALLS, ROOT, design
from paths import writecsv

RES = ROOT / "results"
SH = ("beam", "thin")
LEVELS = ("fit", "light", "general", "high")
FIELDS = ("seconds", "grams")


def dataset(e2=True):
    with (ROOT / "data/slice/runs.csv").open(encoding="utf8") as f:
        runs = list(csv.DictReader(f))
    if e2 and (ROOT / "data/slice/e2.csv").exists():
        with (ROOT / "data/slice/e2.csv").open(encoding="utf8") as f:
            runs.extend(csv.DictReader(f))
    groups = {}
    for r in runs:
        if int(r["rep"]) != 1 or r["shape"] == "block":
            continue
        k = (int(r["walls"]), int(r["density"]), r["pattern"])
        groups.setdefault(k, {})[r["shape"]] = {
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
                "sparse_g",
                "wall_g",
            )
        }
    assert all(set(v) == set(SH) for v in groups.values())
    return runs, groups


def frontier_flags(cost):
    # Lexicographic sweep. Any strict dominator is earlier in this order.
    # Preserve exact cost ties even when two settings produce the same path.
    keys = [tuple(c) for c in cost.tolist()]
    front = []
    for row in sorted(set(keys)):
        if not any(all(v <= w for v, w in zip(x, row)) for x in front):
            front.append(row)
    front = set(front)
    return [k in front for k in keys]


def assess(
    groups,
    level,
    shapes=SH,
    etas=(0, 1, 2),
    scale=1.0,
    cap=True,
    weight=None,
    wall_floor=0,
    grid_only=False,
    metric="both",
    radius_tol=0.15,
    anchor=None,
    candidates=None,
):
    ref = BASELINES[level] if anchor is None else anchor
    req = ["A"] if level == 1 else (["A", "W"] if level > 1 else [])
    if metric == "section" and level > 1:
        req = ["W"]
    if metric == "axial" and level > 1:
        req = ["A"]
    feasible = []
    for k, r in groups.items():
        if candidates is not None and k not in candidates:
            continue
        if k[0] < wall_floor or (grid_only and k[2] != "grid"):
            continue
        if cap and any(
            r[s]["d99"] > groups[BASELINES[0]][s]["d99"] / scale + radius_tol for s in shapes
        ):
            continue
        if any(
            r[s][f + str(i)] < groups[ref][s][f + str(i)] * scale - 1e-8
            for s in shapes
            for f in req
            for i in etas
        ):
            continue
        feasible.append(k)
    if not feasible:
        return []
    costs = np.array([[groups[k][s][f] for s in shapes for f in FIELDS] for k in feasible])
    excess = costs / np.min(costs, axis=0) - 1
    scores = (
        excess.max(axis=1)
        if weight is None
        else (weight * excess[:, ::2].mean(axis=1) + (1 - weight) * excess[:, 1::2].mean(axis=1))
    )
    frontier = frontier_flags(costs)
    order = sorted(range(len(feasible)), key=lambda j: (scores[j], np.mean(excess[j]), feasible[j]))
    return [(feasible[j], float(scores[j]), bool(frontier[j])) for j in order]


def tag(k):
    return "%dw-%02d-%s" % k


def comparison(groups, level, k):
    ref = BASELINES[level]
    return {
        s + "_" + f + "_pct": round(100 * (groups[k][s][f] / groups[ref][s][f] - 1), 4)
        for s in SH
        for f in FIELDS
    }


def options():
    yield "primary", {}
    for e in (0, 1, 2):
        yield f"eta_{e / 2:g}", dict(etas=(e,))
    for s in SH:
        yield s, dict(shapes=(s,))
    for v in (0.95, 1.05):
        yield f"target_{v:g}", dict(scale=v)
    for w in (0, 0.25, 0.5, 0.75, 1):
        yield f"time_weight_{w:g}", dict(weight=w)
    yield "no_support", dict(cap=False)
    yield "no_gap_tolerance", dict(radius_tol=0)
    yield "section_only", dict(metric="section")
    yield "axial_only", dict(metric="axial")


def solve(groups, label):
    ranks = []
    choices = []
    for i, level in enumerate(LEVELS):
        for scenario, kwargs in options():
            result = assess(groups, i, **kwargs)
            row = dict(
                pool=label,
                level=level,
                scenario=scenario,
                feasible=len(result),
                pareto=sum(q[2] for q in result),
                ref=tag(BASELINES[i]),
                winner="",
                score="",
                next_best="",
                next_score="",
            )
            if result:
                k, score, front = result[0]
                assert front
                row.update(winner=tag(k), score=round(score, 6), **comparison(groups, i, k))
                if len(result) > 1:
                    row.update(next_best=tag(result[1][0]), next_score=round(result[1][1], 6))
            choices.append(row)
            if scenario != "primary":
                continue
            print(
                label,
                level,
                tag(k),
                len(result),
                row["pareto"],
                round(score, 4),
                row["next_best"],
                str([groups[k][s][f] for s in SH for f in FIELDS]),
            )
            for j, (k, score, front) in enumerate(result, 1):
                ranks.append(
                    dict(
                        pool=label,
                        level=level,
                        rank=j,
                        walls=k[0],
                        density=k[1],
                        pattern=k[2],
                        pareto=int(front),
                        score=round(score, 8),
                        **comparison(groups, i, k),
                    )
                )
    return choices, ranks


def paired(groups):
    rows = []
    # Balanced core only; no mixing density levels or wall counts in a contrast.
    specs = [
        ("walls", 2, 3),
        ("walls", 3, 4),
        ("walls", 4, 5),
        ("walls", 5, 6),
        ("walls", 2, 6),
        ("density", 8, 15),
        ("density", 15, 30),
        ("density", 25, 50),
        ("density", 30, 50),
        ("density", 50, 75),
    ]
    specs.extend(("pattern", "grid", a) for a in PATTERNS if a != "grid")
    specs.extend([("pattern", "cubic", "gyroid"), ("pattern", "cubic", "adaptivecubic")])
    for s in SH:
        for col, a, b in specs:
            idx = ["walls", "density", "pattern"].index(col)
            pairs = []
            for k in itertools.product(WALLS, DENSITY, PATTERNS):
                if k[idx] != a:
                    continue
                l = list(k)
                l[idx] = b
                pairs.append((groups[k][s], groups[tuple(l)][s]))
            for f in [
                "seconds",
                "grams",
                "d99",
                "A0",
                "A1",
                "A2",
                "W0",
                "W1",
                "W2",
                "sparse_g",
                "wall_g",
            ]:
                d = np.array(
                    [100 * (after[f] / before[f] - 1) for before, after in pairs if before[f] > 0]
                )
                rows.append(
                    dict(
                        shape=s,
                        factor=col,
                        low=a,
                        high=b,
                        outcome=f,
                        n=len(d),
                        **{
                            k: round(z, 5)
                            for k, z in zip(
                                ("min", "q25", "median", "q75", "max"),
                                np.quantile(d, [0, 0.25, 0.5, 0.75, 1]),
                            )
                        },
                        positive=int(sum(d > 0)),
                        negative=int(sum(d < 0)),
                    )
                )
    return rows


def main():
    runs, g = dataset()
    core = {k: g[k] for k in {c[1:4] for c in design() if c[0] == "beam"}}
    assert len(core) == 155
    a, b = solve(core, "core")
    if len(g) > len(core):
        e1 = dataset(e2=False)[1]
        assert len(e1) == 717
        aa, bb = solve(e1, "expanded")
        a += aa
        b += bb
    if len(g) > 717:
        assert len(g) == 2471
        aa, bb = solve(g, "full")
        a += aa
        b += bb
    writecsv(RES / "sensitivity.csv", a)
    writecsv(RES / "feasible.csv", b)
    writecsv(RES / "paired.csv", paired(core))
    checks = []
    for r in runs:
        if int(r["rep"]) == 1:
            continue
        original = next(t for t in runs if t["case"] == r["case"][:-1] + "1")
        checks.append(
            dict(
                case=r["case"],
                dt_s=int(r["seconds"]) - int(original["seconds"]),
                dm_g=round(float(r["grams"]) - float(original["grams"]), 6),
                same_paths=int(r["paths_sha256"] == original["paths_sha256"]),
            )
        )
    writecsv(RES / "repeatability.csv", checks)


if __name__ == "__main__":
    main()
