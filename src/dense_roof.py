"""Same beam-top contact distances and path mass conventions as v1."""

import argparse
import gzip
import re
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from build import read
from dense_cases import DATA
from paths import AREA, strokes, support, writecsv
from roof import unsupported
from slice_cases import sha


def analyze(pair):
    root, src = pair
    with gzip.open(root / (src["case"] + ".gz"), "rb") as f:
        raw = f.read()
    assert sha(raw) == src["gcode_sha256"]
    lines, roles, n, ns = strokes(raw)
    lower = lines[lines[:, 5] == n - 5, :4]
    upper = lines[lines[:, 5] == n - 4, :4]
    assert n == (60 if src["shape"] == "beam" else 30) and len(lower) and len(upper)
    d99, dmax = support(lower)
    g, p, r = unsupported(lower, upper)
    total = float(re.search(rb"total filament length .*? : ([\d.]+)", raw)[1])
    return dict(
        case=src["case"],
        d99=round(d99, 6),
        dmax=round(dmax, 6),
        max_gap_mm=round(g, 5),
        p99_gap_mm=round(p, 5),
        free_fraction=round(r, 6),
        model_filament_mm=round(total, 3),
        extra_mm=round(total - sum(roles.values()), 4),
        sparse_layers=ns,
        sparse_g=round(roles[b"Sparse infill"] * AREA * 0.00125, 5),
        wall_g=round((roles[b"Outer wall"] + roles[b"Inner wall"]) * AREA * 0.00125, 5),
        paths_sha256=sha(lines.astype("<f8").tobytes()),
    )


def main(root, jobs):
    t = time.monotonic()
    table = [(root, r) for r in read("data/v2/dense.csv") if r["status"] == "ok"]
    items = []
    with ProcessPoolExecutor(max_workers=jobs) as pool:
        for item in pool.map(analyze, table, chunksize=4):
            items.append(item)
            if len(items) % 100 == 0:
                print(len(items), len(table), round(time.monotonic() - t, 2), flush=True)
    writecsv(DATA / "dense_roof.csv", items)
    print("Complete", len(items), flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--cache", type=Path, required=True)
    p.add_argument("--jobs", type=int, default=2)
    a = p.parse_args()
    main(a.cache, a.jobs)
