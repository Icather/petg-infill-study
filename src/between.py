"""Post hoc ordering of Hilbert, grid, and alternatives at matched settings."""

import csv
import itertools
from collections import Counter

from all_patterns import LABELS, DENSITIES
from extend import MORE
from slice_cases import PATTERNS, DENSITY, WALLS, ROOT
from rank import dataset
from paths import writecsv

ALT = [a for a in PATTERNS + MORE if a not in ("hilbertcurve", "grid")]


def between(x, a, b):
    return int(min(a, b) < x < max(a, b))


def main():
    _, g = dataset()
    full = len(g) == 2471
    alts = [k for k in LABELS if k not in ("grid", "hilbertcurve")] if full else ALT
    detail = []
    for s, w, d in itertools.product(
        ["beam", "thin"], range(2, 9) if full else WALLS, DENSITIES if full else DENSITY
    ):
        grid, h = [g[w, d, p][s] for p in ("grid", "hilbertcurve")]
        for p in alts:
            a = g[w, d, p][s]
            test = {
                c: between(a[c], grid[c], h[c])
                for c in ["seconds", "grams", "A0", "A1", "A2", "W0", "W1", "W2"]
            }
            detail.append(
                dict(
                    shape=s,
                    walls=w,
                    density=d,
                    pattern=p,
                    **test,
                    joint_mid=test["seconds"] * test["A1"] * test["W1"],
                    joint_all=int(all(v for k, v in test.items() if k != "grams")),
                    grid_faster=int(grid["seconds"] < h["seconds"]),
                    grid_A1_larger=int(grid["A1"] > h["A1"]),
                    grid_W1_larger=int(grid["W1"] > h["W1"]),
                )
            )
    writecsv(ROOT / "results/between.csv", detail)
    summary = []
    for p in alts:
        rows = [r for r in detail if r["pattern"] == p]
        summary.append(
            dict(pattern=p, n=len(rows), **{k: sum(r[k] for r in rows) for k in list(rows[0])[4:]})
        )
    writecsv(ROOT / "results/between_summary.csv", summary)
    print("Matched beam conditions per alternative", len(rows))
    if not (ROOT / "data/slice/size_check.csv").exists():
        return
    with (ROOT / "data/slice/size_check.csv").open(encoding="utf8") as f:
        table = {(r["shape"], int(r["density"]), r["pattern"]): r for r in csv.DictReader(f)}
    comp = []
    for geo, d in itertools.product(["short40", "short160", "smallopen", "open"], [15, 25, 30, 50]):

        def time(p):
            return float(table[geo, d, p]["s_per_layer"])

        for p in LABELS if geo.startswith("short") else PATTERNS + MORE:
            if (geo, d, p) not in table:
                continue
            rec = table[geo, d, p]
            comp.append(
                dict(
                    shape=geo,
                    density=d,
                    pattern=p,
                    seconds_per_layer=time(p),
                    grid=time("grid"),
                    hilbert=time("hilbertcurve"),
                    between=between(time(p), time("grid"), time("hilbertcurve")),
                    baseline_pct=rec["baseline_pct"],
                    increment_g=rec["delta_g"],
                )
            )
    writecsv(ROOT / "results/size_between.csv", comp)
    for geo in ["short40", "short160"]:
        print(geo, Counter(r["pattern"] for r in comp if r["between"] and r["shape"] == geo))


if __name__ == "__main__":
    main()
