"""Conservative road rectangle/voxel clipping for the PETG strength study.

Coordinates are millimetres, with the build plate centre subtracted. One
unrounded road volume comes from E times filament area. No G-code is executed.
"""

import argparse
from concurrent.futures import ProcessPoolExecutor
import gzip
import hashlib
import json
import math
from pathlib import Path
import time
from itertools import chain

from numba import njit
import numpy as np

from build import read
from dense_cases import DATA, SHAPES
from paths import AREA, strokes, writecsv
from slice_cases import sha


@njit(cache=True)
def clip(pts, n, out, axis, bound, side):
    count = 0
    if n == 0:
        return 0
    x0, y0 = pts[n - 1, 0], pts[n - 1, 1]
    d0 = (pts[n - 1, axis] - bound) * side
    for i in range(n):
        x, y = pts[i, 0], pts[i, 1]
        d = (pts[i, axis] - bound) * side
        if (d0 > 0 and d < 0) or (d0 < 0 and d > 0):
            t = d0 / (d0 - d)
            out[count, 0] = x0 + t * (x - x0)
            out[count, 1] = y0 + t * (y - y0)
            count += 1
        if d >= 0:
            out[count, 0] = x
            out[count, 1] = y
            count += 1
        d0 = d
        x0, y0 = x, y
    return count


@njit(cache=True)
def polygon_area(a, n):
    area = 0.0
    for i in range(1, n - 1):
        area += (a[i, 0] - a[0, 0]) * (a[i + 1, 1] - a[0, 1]) - (a[i + 1, 0] - a[0, 0]) * (
            a[i, 1] - a[0, 1]
        )
    return abs(area) * 0.5


@njit(cache=True)
def deposit(lines, nx, ny, nz, hx, hy, hz, xc, flow):
    grid = np.zeros((nz, ny, nx))
    L = nx * hx
    B = ny * hy
    rect = np.zeros((12, 2))
    a = np.zeros_like(rect)
    b = np.zeros_like(rect)
    c = np.zeros_like(rect)
    d = np.zeros_like(rect)
    total = 0.0
    fallback = 0.0
    expected = 0.0
    for k in range(len(lines)):
        x0, y0, x1, y1, e, layer = lines[k]
        x0 += L * 0.5 - xc
        x1 += L * 0.5 - xc
        y0 += B * 0.5
        y1 += B * 0.5
        vol = e * AREA / flow
        total += vol
        if min(x0, x1) > L + 1 or max(x0, x1) < -1:
            continue
        dx, dy = x1 - x0, y1 - y0
        ell = math.hypot(dx, dy)
        if ell == 0.0:
            # A tiny path whose ends were rounded to the same XY location.
            ell = math.sqrt(vol / hz)
            dx = ell
            dy = 0.0
            x0 -= ell * 0.5
            x1 += ell * 0.5
            fallback += vol
        width = vol / (hz * ell)
        if width > 2.0:
            # Bound the footprint of a sub-resolution move, retain its mass.
            fallback += vol
            width = 0.4
        mult = vol / (width * ell * hz)
        ox, oy = -0.5 * width * dy / ell, 0.5 * width * dx / ell
        rect[0, 0], rect[0, 1] = x0 + ox, y0 + oy
        rect[1, 0], rect[1, 1] = x1 + ox, y1 + oy
        rect[2, 0], rect[2, 1] = x1 - ox, y1 - oy
        rect[3, 0], rect[3, 1] = x0 - ox, y0 - oy
        jz = int(layer) - 1
        assert 0 <= jz < nz
        count = clip(rect, 4, a, 0, 0.0, 1.0)
        count = clip(a, count, b, 0, L, -1.0)
        count = clip(b, count, c, 1, 0.0, 1.0)
        count = clip(c, count, d, 1, B, -1.0)
        expected += polygon_area(d, count) * mult * hz
        lo = max(0, math.floor((min(x0, x1) - abs(ox)) / hx))
        hi = min(nx, math.ceil((max(x0, x1) + abs(ox)) / hx))
        for ix in range(lo, hi):
            na = clip(rect, 4, a, 0, ix * hx, 1.0)
            nb = clip(a, na, b, 0, (ix + 1) * hx, -1.0)
            if nb < 3:
                continue
            ymin = ymax = b[0, 1]
            for j in range(1, nb):
                ymin = min(ymin, b[j, 1])
                ymax = max(ymax, b[j, 1])
            for iy in range(max(0, math.floor(ymin / hy)), min(ny, math.ceil(ymax / hy))):
                nc = clip(b, nb, c, 1, iy * hy, 1.0)
                nd = clip(c, nc, d, 1, (iy + 1) * hy, -1.0)
                area = polygon_area(d, nd)
                if area > 0:
                    grid[jz, iy, ix] += area * mult / (hx * hy)
    return grid, total, expected, fallback


def voxel(lines, length=48, width=24, height=12, px=0.4, py=0.4, pz=0.2, center=0.0, flow=1.0):
    n = [round(x / y) for x, y in zip([length, width, height], [px, py, pz])]
    assert len(lines) and np.all(lines[:, 5] <= n[2]) and n[2] == int(lines[:, 5].max())
    step = np.array([length, width, height]) / n
    g, total, expected, exception = deposit(
        np.ascontiguousarray(lines), *n, *step, float(center), float(flow)
    )
    err = abs(g.sum() * np.prod(step) - expected) / max(expected, 1.0e-20)
    assert err < 1e-8, err
    # uint16 over [0,4.0959375] preserves both overfill and low-density cells.
    q = np.rint(np.minimum(65535, 16000 * g)).astype("<u2")
    return q, dict(
        raw_volume_mm3=round(total, 7),
        sample_fraction=round(g.mean(), 8),
        capped_fraction=round(np.minimum(g, 1).mean(), 8),
        overlap_fraction=round(np.maximum(0, g - 1).mean(), 8),
        unusual_mm3=round(exception, 10),
        mass_relative_error=float("%.5g" % err),
        encoded_sha256=sha(q.tobytes()),
        clipped_cells=int(np.sum(g > 65535 / 16000)),
    )


def workload():
    sources = ["data/slice/runs.csv", "data/slice/e2.csv", "data/slice/fine.csv"]
    for src in sources + ["data/v2/dense.csv"]:
        for r in read(src):
            if r["shape"] in SHAPES and r["rep"] == "1" and r.get("status", "ok") == "ok":
                yield r, src.startswith("data/v2")


def cached(rawroot, dense, row):
    name = row["case"]
    source = rawroot / (name + ".gz")
    dest = dense / "voxel" / (name + ".npz")
    fp = sha(Path(__file__).read_bytes())
    if dest.exists():
        with np.load(dest, allow_pickle=False) as obj:
            old = json.loads(str(obj["meta"]))
        if old["extractor"] == fp and old["gcode_sha256"] == row["gcode_sha256"]:
            return old
    with gzip.open(source, "rb") as stream:
        raw = stream.read()
    assert sha(raw) == row["gcode_sha256"]
    lines, _, n, ns = strokes(raw)
    h = 12 if row["shape"] == "beam" else 6
    assert n == 5 * h
    paths = sha(lines.astype("<f8").tobytes())
    assert row.get("paths_sha256", paths) == paths
    q, stats = voxel(lines, height=h)
    rec = dict(
        case=name,
        shape=row["shape"],
        walls=int(row["walls"]),
        density=int(row["density"]),
        pattern=row["pattern"],
        seconds=int(row["seconds"]),
        grams=float(row["grams"]),
        sparse_layers=ns,
        gcode_sha256=row["gcode_sha256"],
        paths_sha256=paths,
        extractor=fp,
        **stats,
    )
    tmp = dest.with_suffix(".tmp")
    with tmp.open("wb") as stream:
        np.savez_compressed(stream, q=q, meta=json.dumps(rec))
    tmp.replace(dest)
    return rec


def get(dense, case):
    with np.load(dense / "voxel" / (case + ".npz"), allow_pickle=False) as obj:
        rec = json.loads(str(obj["meta"]))
        a = obj["q"]
    assert rec["encoded_sha256"] == sha(a.tobytes())
    return a.astype(float) / 16000, rec


def worker(task):
    a, b, r = task
    return cached(a, b, r)


def prepare(orig, dense, jobs, old_only=False):
    (dense / "voxel").mkdir(exist_ok=True, parents=True)
    DATA.mkdir(parents=True, exist_ok=True)
    start = time.monotonic()
    if old_only:
        rows = [
            (r, False)
            for table in ["runs", "e2", "fine"]
            for r in read("data/slice/" + table + ".csv")
            if r["shape"] in SHAPES and r["rep"] == "1"
        ]
    else:
        rows = list(workload())
    assert len({r["case"] for r, _ in rows}) == len(rows)
    work = [(dense if add else orig, dense, r) for r, add in rows]
    # Populate the JIT cache once before spawning simultaneous workers.
    worker(work[0])
    records = []
    with ProcessPoolExecutor(max_workers=jobs) as pool:
        for r in pool.map(worker, work, chunksize=6):
            records.append(r)
            if len(records) % 100 == 0:
                print(len(records), len(work), round(time.monotonic() - start, 1), flush=True)
    if not old_only:
        writecsv(DATA / "voxel.csv", records)
    print("Prepared", len(records), "volumes", flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--original", type=Path, required=True)
    p.add_argument("--cache", type=Path, required=True)
    p.add_argument("--jobs", type=int, default=2)
    p.add_argument("--old-only", action="store_true")
    a = p.parse_args()
    prepare(a.original.resolve(), a.cache.resolve(), a.jobs, a.old_only)
