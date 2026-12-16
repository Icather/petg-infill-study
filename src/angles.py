"""R1. Central-area direction indicators from the deposited volume, no force units."""

import argparse
from concurrent.futures import ProcessPoolExecutor
import gzip
import json
from pathlib import Path
import time
import numpy as np
from paths import strokes, writecsv, indices, PITCH, AREA
from slice_cases import design, key, sha, ROOT, SHAPES
from extend import expanded
from all_patterns import extra

ANGLES = (0, 45, 90, -45)
NAMES = ("x", "p", "y", "n")


def measure(lines, height, width=24):
    x, y, u, v, e, layer = lines.T
    dx, dy = u - x, v - y
    lo, hi = np.minimum(x, u), np.maximum(x, u)
    overlap = np.maximum(0, np.minimum(60, hi) - np.maximum(-60, lo))
    frac = np.divide(overlap, hi - lo, out=((lo >= -60) & (lo < 60)).astype(float), where=(hi > lo))
    z = (layer - 0.5) * PITCH - height / 2
    m = frac * e * AREA / (120 * width)
    m1 = m * z
    m2 = m * (z**2 + PITCH**2 / 12)
    v0 = np.array([np.sum(a) for a in (m, m1, m2)])
    norm = dx**2 + dy**2
    vals = {"V" + str(j): round(float(v), 11) for j, v in enumerate(v0)}
    # Studio sometimes rounds both ends of a tiny positive-E XY segment to the
    # same location. It has no defined azimuth. Retain its volume, assign zero
    # directional weight as in paths.py, and expose the residual for auditing.
    deg = norm == 0
    vals.update({"Z" + str(j): round(float(v[deg].sum()), 11) for j, v in enumerate((m, m1, m2))})
    vals["zero_xy"] = int(np.count_nonzero(deg & (frac > 0)))
    for alpha, name in zip(ANGLES, NAMES):
        angle = np.deg2rad(alpha)
        cos2 = np.divide(
            (dx * np.cos(angle) + dy * np.sin(angle)) ** 2, norm, out=np.zeros_like(dx), where=norm > 0
        )
        q = cos2**2
        c = np.array([np.sum(a * q) for a in (m, m1, m2)])
        vals.update({name + str(j): round(float(v), 11) for j, v in enumerate(c)})
    return vals


def features(row, height):
    v = np.array([float(row["V" + str(i)]) for i in range(3)])
    res = []
    for k in NAMES:
        c = np.array([float(row[k + str(i)]) for i in range(3)])
        res.append([indices(np.r_[v, c][None, :], eta, height) for eta in (0, 0.5, 1)])
    return np.asarray(res)


def calc(task):
    cache, case = task
    stem = key(case)
    f = cache / "angles" / (stem + ".json")
    src = json.loads((cache / (stem + ".json")).read_text("utf8"))
    fp = sha(Path(__file__).read_bytes())
    if f.exists():
        row = json.loads(f.read_text("utf8"))
        if row["input"] == src["gcode_sha256"] and row["fp"] == fp:
            return row["data"]
    data = gzip.open(cache / (stem + ".gz"), "rb").read()
    assert sha(data) == src["gcode_sha256"]
    lines, _, n, _ = strokes(data)
    row = dict(case=stem, **measure(lines, SHAPES[case[0]][2]))
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps(dict(input=src["gcode_sha256"], fp=fp, data=row)), "utf8")
    tmp.replace(f)
    return row


def build(cache, jobs, partial):
    (cache / "angles").mkdir(exist_ok=True, parents=True)
    cases = [
        c
        for c in list(design()) + list(expanded()) + list(extra())
        if c[0] in ("beam", "thin") and c[-1] == 1
    ]
    if partial:
        cases = [c for c in cases if (cache / (key(c) + ".json")).exists()]
    start = time.monotonic()
    out = []
    with ProcessPoolExecutor(max_workers=jobs) as pool:
        for r in pool.map(calc, ((cache, c) for c in cases), chunksize=5):
            out.append(r)
            if len(out) % 200 == 0:
                print("Angles", len(out), len(cases), round(time.monotonic() - start, 1), flush=True)
    if partial:
        print("Cached", len(out))
    else:
        assert len(out) == 4942
        writecsv(ROOT / "data/slice/angles.csv", out)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--cache", type=Path, required=True)
    p.add_argument("--jobs", type=int, default=1)
    p.add_argument("--partial", action="store_true")
    args = p.parse_args()
    build(args.cache, args.jobs, args.partial)
