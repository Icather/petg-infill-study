"""Reconstruct 74 separate PETG process groups for cross-domain comparisons."""

import argparse
import gzip
import json
import time
from pathlib import Path

import numpy as np

from build import read
from criterion import compare, measures
from dense_cases import DATA
from elastic import Elastic
from external import groups
from paths import strokes, writecsv
from simulate import MODEL_HASH, TOL
from slice_cases import key, sha
from voxelize import voxel


def solve_one(solver, rho):
    u, mix, rec = solver.solve(rho, tol=TOL, limit=32768)
    assert max(rec["residual_axial"], rec["residual_bending"]) < TOL
    rec.update(measures(u.get(), mix, rho, solver.step))
    return rec


def run(original, root):
    start = time.monotonic()
    root.mkdir(exist_ok=True, parents=True)
    g = {r["Exp"]: r for r in groups()}
    rows = read("data/external/reconstructed.csv")
    settings = {}
    out = []
    for i, r in enumerate(rows):
        idx = r["exp"]
        f = root / ("p06_" + idx + ".json")
        if f.exists():
            old = json.loads(f.read_text("utf8"))
            if old["path_hash"] == r["path_hash"] and old["model"] == MODEL_HASH:
                out.append(old)
                continue
        raw = g[idx]
        ori = r["orientation"]
        assert ori == raw["OR"] and ori in ("X", "Y")
        w = 15 if ori == "X" else 6
        height = float(raw["LH"])
        n = int(r["layer_count"])
        h = n * height
        pattern = {"Grid": "grid", "Cubic": "cubic", "Rectilinear": "zig-zag"}[raw["IP"]]
        case = "ext" + idx, int(raw["WL"]), round(float(raw["ID"]) * 100), pattern, 1
        with gzip.open(original / (key(case) + ".gz"), "rb") as src:
            lines, _, layers, ns = strokes(src.read())
        assert n == layers and int(r["sparse_layers"]) == ns
        assert sha(lines.astype("<f8").tobytes()) == r["path_hash"]
        q, stats = voxel(lines, width=w, height=h, pz=height)
        step = (0.4, w / q.shape[1], height)
        tag = q.shape, step
        if tag not in settings:
            box = Elastic(q.shape, step)
            settings[tag] = box, solve_one(box, np.ones(q.shape))
        solver, base = settings[tag]
        a = solve_one(solver, q.astype(float) / 16000)
        result = compare(a, base)
        rec = dict(
            exp=idx,
            orientation=ori,
            sparse_layers=ns,
            path_hash=r["path_hash"],
            model=MODEL_HASH,
            dx=step[0],
            dy=step[1],
            dz=step[2],
            nx=q.shape[2],
            ny=q.shape[1],
            nz=q.shape[0],
            **stats,
            iterations=a["iterations"],
            residual_axial=a["residual_axial"],
            residual_bending=a["residual_bending"],
            base_ax=base["ax"],
            K=a["ax"],
            base_q=base["a_q99"],
            Q=a["a_q99"],
            **{k: v for k, v in result.items() if k.startswith("a_")},
        )
        f.write_text(json.dumps(rec, allow_nan=False), encoding="utf8")
        out.append(rec)
        if (i + 1) % 5 == 0:
            print(i + 1, len(rows), round(time.monotonic() - start, 2), flush=True)
    assert len(out) == 74
    writecsv(DATA / "transfer_fea.csv", out)
    print("Completed", len(out), round(time.monotonic() - start, 1), flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--cache", type=Path, required=True)
    p.add_argument("--external", type=Path, required=True)
    a = p.parse_args()
    run(a.external.resolve(), a.cache.resolve() / "transfer")
