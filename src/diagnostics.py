"""Audit removal of near-duplicate path/cost distinctions and assumptions."""

import csv
from collections import defaultdict
from rank import ROOT, RES, LEVELS, BASELINES, SH, dataset, assess, tag
from slice_cases import key
from paths import writecsv


def compute():
    runs, g = dataset()
    assert len(g) == 2471
    with (ROOT / "data/slice/roof.csv").open(encoding="utf8") as f:
        roof = {r["case"]: {k: float(v) for k, v in r.items() if k != "case"} for r in csv.DictReader(f)}
    assert len(roof) == 4942

    def roof_info(k, s):
        return roof[key((s, *k, 1))]

    out = []
    margins = []
    for i, level in enumerate(LEVELS):
        primary = assess(g, i)
        for name, test in [
            ("primary", lambda k, s: True),
            (
                "max_gap",
                lambda k, s: (
                    roof_info(k, s)["max_gap_mm"] <= roof_info(BASELINES[0], s)["max_gap_mm"] + 0.2
                ),
            ),
            (
                "p99_gap",
                lambda k, s: (
                    roof_info(k, s)["p99_gap_mm"] <= roof_info(BASELINES[0], s)["p99_gap_mm"] + 0.2
                ),
            ),
            (
                "max_gap_by_tier",
                lambda k, s: (
                    roof_info(k, s)["max_gap_mm"] <= roof_info(BASELINES[i], s)["max_gap_mm"] + 0.2
                ),
            ),
            ("support_by_tier", lambda k, s: g[k][s]["d99"] <= g[BASELINES[i]][s]["d99"] + 0.15),
            ("exclude_reference", lambda k, s: k != BASELINES[i]),
            ("no_special_support", lambda k, s: k[2] not in ("lightning", "supportcubic")),
            ("no_concentric", lambda k, s: k[2] != "concentric"),
        ]:
            reduced = {k: v for k, v in g.items() if all(test(k, s) for s in SH)}
            # Keep reference data accessible, but filter it out from selection if requested.
            admissible = {k for k, score, front in primary if k in reduced}
            if not admissible:
                continue
            # Ranking on a restricted set must recompute each cost minimum. Pass a filter
            # through the public estimator without changing the mechanical baseline.
            allowed = assess(g, i, candidates=admissible)
            assert len(allowed) == len(admissible)
            k, score, _ = allowed[0]
            out.append(
                dict(
                    level=level,
                    scenario=name,
                    winner=tag(k),
                    feasible=len(allowed),
                    pareto=sum(x[2] for x in allowed),
                    score=round(score, 8),
                )
            )
        for k, score, front in primary:
            if not front and k != BASELINES[i]:
                continue
            for s in SH:
                r = g[k][s]
                ref = g[BASELINES[i]][s]
                l = roof_info(k, s)
                margins.append(
                    dict(
                        level=level,
                        setting=tag(k),
                        shape=s,
                        pareto=int(front),
                        reference=int(k == BASELINES[i]),
                        score=round(score, 8),
                        D99_mm=r["d99"],
                        **l,
                        min_A_ratio=round(min(r["A" + str(j)] / ref["A" + str(j)] for j in range(3)), 7),
                        min_W_ratio=round(min(r["W" + str(j)] / ref["W" + str(j)] for j in range(3)), 7),
                    )
                )
    writecsv(RES / "diagnostics.csv", out)
    writecsv(RES / "margins.csv", margins)
    print("Distinct labels", len(g))
    hashes = {r["case"]: r["paths_sha256"] for r in runs if r["shape"] in SH and r["rep"] == "1"}
    same = defaultdict(list)
    for k in g:
        same[tuple(hashes[key((s, *k, 1))] for s in SH)].append(k)
    dup = []
    for group in same.values():
        if len(group) < 2:
            continue
        for k in sorted(group)[1:]:
            a = sorted(group)[0]
            dup.append(
                dict(
                    first=tag(a),
                    other=tag(k),
                    same_cost=int(
                        all(g[a][s][f] == g[k][s][f] for f in ["seconds", "grams"] for s in SH)
                    ),
                )
            )
    print("Distinct pairs of centered extrusion hashes", len(same), "exceptions", len(dup))
    writecsv(RES / "same_paths.csv", dup)


if __name__ == "__main__":
    compute()
