"""Zero-density closed beams for matched wall and skin baselines, no production recommendation."""

import argparse
import gzip
import json
import re
from pathlib import Path

import numpy as np

from dense_cases import DATA, SHAPES
from paths import AREA, strokes, writecsv
from roof import unsupported
from slice_cases import key, profile, run, sha
from voxelize import voxel


def main(exe, cache):
    from criterion import compare
    from elastic import Elastic
    from transfer_fea import solve_one

    cfg = profile(exe)
    cache.mkdir(exist_ok=True, parents=True)
    records = []
    for s in SHAPES:
        h = 12 if s == "beam" else 6
        for w in range(2, 9):
            case = (s, w, 0, "grid", 1)
            run(exe, cache, cfg, case)
            r = json.loads((cache / (key(case) + ".json")).read_text("utf-8"))
            with gzip.open(cache / (key(case) + ".gz"), "rb") as f:
                raw = f.read()
            assert sha(raw) == r["gcode_sha256"]
            lines, roles, n, ns = strokes(raw)
            assert n == h * 5 and ns == 0
            q, stats = voxel(lines, height=h)
            if w == 2:
                engine = Elastic(q.shape)
                base = solve_one(engine, np.ones(q.shape))
            res = solve_one(engine, q.astype(float) / 16000)
            ratios = compare(res, base)
            span, _, _ = unsupported(
                lines[lines[:, 5] == n - 5, :4], lines[lines[:, 5] == n - 4, :4]
            )
            total = float(re.search(rb"total filament length .*? : ([\d.]+)", raw)[1])
            wall = roles[b"Outer wall"] + roles[b"Inner wall"]
            r.update(
                sparse_layers=ns,
                wall_g=round(wall * AREA * 0.00125, 5),
                extra_mm=round(total - sum(roles.values()), 4),
                max_gap_mm=round(span, 5),
                paths_sha256=sha(lines.astype("<f8").tobytes()),
                **stats,
                residual_axial=res["residual_axial"],
                residual_bending=res["residual_bending"],
                **ratios,
            )
            records.append(r)
    writecsv(DATA / "empty_beams.csv", records)
    print("Completed", len(records), flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--cache", type=Path, required=True)
    p.add_argument("--exe", type=Path, required=True)
    a = p.parse_args()
    main(a.exe.resolve(), a.cache.resolve() / "empty")
