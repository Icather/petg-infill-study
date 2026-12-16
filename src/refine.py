"""Numerical sensitivity on reference and Pareto paths, independent of the chosen ranking."""

import csv
import argparse
import gzip
from pathlib import Path
from paths import SHAPES, ROOT, strokes, support, sections, indices, writecsv
from slice_cases import key, BASELINES
from rank import SH, RES, tag


def main(base):
    with (RES / "feasible.csv").open(encoding="utf8") as f:
        front = [
            (int(r["walls"]), int(r["density"]), r["pattern"])
            for r in csv.DictReader(f)
            if r["pool"] in ("expanded", "full") and r["pareto"] == "1"
        ]
    with (RES / "joint_feasible.csv").open(encoding="utf8") as f:
        front.extend(
            (int(r["walls"]), int(r["density"]), r["pattern"])
            for r in csv.DictReader(f)
            if r["pareto"] == "1"
        )
    cases = list(dict.fromkeys(BASELINES + front))
    records = []
    for s in SH:
        _, w, h = SHAPES[s]
        for c in cases:
            name = key((s, *c, 1))
            data = gzip.open(base / (name + ".gz"), "rb").read()
            lines, _, n, _ = strokes(data)
            last = lines[lines[:, 5] == n - 5]
            q, m = support(last)
            q2, m2 = support(last, 0.125, 0.075)
            for span in (2.5, 5, 10, 20, 30):
                moments = sections(lines, h, w, round(120 / span))
                rec = dict(
                    shape=s,
                    setting=tag(c),
                    bin_mm=span,
                    d99=round(q, 5),
                    fine_d99=round(q2, 5),
                    dmax=round(m, 5),
                    fine_dmax=round(m2, 5),
                )
                for i, e in enumerate([0, 0.5, 1]):
                    a, b = indices(moments, e, h)
                    rec["A" + str(i)] = round(a, 6)
                    rec["W" + str(i)] = round(b, 6)
                records.append(rec)
    writecsv(ROOT / "data/slice/refine.csv", records)
    print("Max abs D99 change", max(abs(r["d99"] - r["fine_d99"]) for r in records))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--cache", required=True, type=Path)
    main(p.parse_args().cache)
