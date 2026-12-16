"""Post hoc wide-surface diagnostic, separate from the beam optimizer."""

import argparse
import gzip
import json
from pathlib import Path
import numpy as np
from scipy.spatial import cKDTree

from slice_cases import ROOT, SHAPES, profile, run, key, sha, BASELINES
from paths import strokes, writecsv
from roof import samples

CASES = [
    BASELINES[0],
    (2, 1, "adaptivecubic"),
    (2, 2, "adaptivecubic"),
    (2, 1, "supportcubic"),
    (2, 2, "supportcubic"),
    (2, 4, "zig-zag"),
    (2, 5, "zig-zag"),
    (2, 5, "line"),
    (2, 5, "2dlattice"),
    (2, 5, "3dhoneycomb"),
    (2, 5, "gyroid"),
    (2, 8, "lightning"),
]


def diagnose(raw, shape):
    w, d, h = SHAPES[shape]
    n = round(h / 0.2)
    assert raw.count(b"; CHANGE_LAYER") == n
    lid = b"; CHANGE_LAYER".join(raw.split(b"; CHANGE_LAYER")[-6:-4])
    lines, _, count, _ = strokes(b"; CHANGE_LAYER" + lid)
    assert count == 2
    below = lines[lines[:, 5] == 1, :4]
    above = lines[lines[:, 5] == 2, :4]
    x = w / 2 - 2
    y = d / 2 - 2
    lower = samples(below, 0.1, False)[0]
    tree = cKDTree(lower)
    xx, yy = np.meshgrid(np.arange(-x + 0.125, x, 0.25), np.arange(-y + 0.125, y, 0.25))
    q = tree.query(np.column_stack((xx.ravel(), yy.ravel())))[0]
    pts, step, offsets = samples(above, 0.1, True)
    free = (abs(pts[:, 0]) <= x) & (abs(pts[:, 1]) <= y)
    free[free] = tree.query(pts[free], distance_upper_bound=0.450000001)[0] > 0.45
    split = np.zeros(len(pts), bool)
    split[0] = True
    split[offsets[1:]] = np.linalg.norm(above[1:, :2] - above[:-1, 2:4], axis=1) > 1e-5
    gaps = np.add.reduceat(step * free, np.flatnonzero(split | np.r_[True, np.diff(free)]))
    return dict(
        D99=round(np.quantile(q, 0.99), 6),
        max_gap_mm=round(gaps.max(), 6),
        floating_vertical_shell=int(
            b"; FEATURE: Floating vertical shell" in lid.split(b"; CHANGE_LAYER")[0]
        ),
    )


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--cache", type=Path, required=True)
    p.add_argument("--exe", type=Path, required=True)
    args = p.parse_args()
    exe = args.exe.resolve()
    base = profile(exe)
    args.cache.mkdir(exist_ok=True, parents=True)
    SHAPES.update(small=(40, 40, 20), panel=(160, 80, 12))
    rows = []
    for s in ("small", "panel", "block"):
        for k in CASES:
            c = s, *k, 1
            run(exe, args.cache, base, c)
            r = json.loads((args.cache / (key(c) + ".json")).read_text("utf8"))
            raw = gzip.open(args.cache / (key(c) + ".gz"), "rb").read()
            assert sha(raw) == r["gcode_sha256"]
            r.update(diagnose(raw, s))
            if k == BASELINES[0]:
                ref = r.copy()
            r.update(D99_cap=round(ref["D99"] + 0.15, 6), gap_cap=round(ref["max_gap_mm"] + 0.2, 6))
            r.update(eligible=int(r["D99"] <= r["D99_cap"] and r["max_gap_mm"] <= r["gap_cap"]))
            rows.append(r)
            print(r["case"], r["D99"], r["max_gap_mm"], r["eligible"], flush=True)
    writecsv(ROOT / "data/slice/footprint.csv", rows)


if __name__ == "__main__":
    main()
