"""Exploratory first-roof continuity test. Geometric proxy only. No bridge allowable."""

import argparse
import gzip
import json
from pathlib import Path
import time
from concurrent.futures import ProcessPoolExecutor
import numpy as np
from scipy.spatial import cKDTree
from paths import strokes, writecsv
from slice_cases import design, key, sha, ROOT
from extend import expanded
from all_patterns import extra


def samples(segments, pitch, mid):
    delta = segments[:, 2:4] - segments[:, :2]
    length = np.linalg.norm(delta, axis=1)
    n = np.maximum(1, np.ceil(length / pitch).astype(int))
    count = n + int(not mid)
    ix = np.repeat(np.arange(len(segments)), count)
    offsets = np.cumsum(count) - count
    local = np.arange(len(ix)) - offsets[ix]
    coords = segments[ix, :2] + delta[ix, :] * ((local + (0.5 if mid else 0)) / n[ix])[:, None]
    return coords, length[ix] / n[ix], offsets


def unsupported(below, above, pitch=0.1, contact=0.45):
    # Nearest samples on lower-layer paths. Restrict to central 120 by 20 mm.
    lower = samples(below, pitch, False)[0]
    points, step, offsets = samples(above, pitch, True)
    central = (np.abs(points[:, 0]) <= 60) & (np.abs(points[:, 1]) <= 10)
    d = cKDTree(lower).query(points[central], distance_upper_bound=contact + 1e-9)[0]
    free = np.zeros(len(points), bool)
    free[central] = d > contact
    split = np.zeros(len(points), bool)
    split[0] = True
    split[offsets[1:]] = np.linalg.norm(above[1:, :2] - above[:-1, 2:4], axis=1) > 1e-5
    start = np.flatnonzero(split | np.r_[True, np.diff(free)])
    lengths = np.add.reduceat(step * free, start)
    positive = np.sort(lengths[lengths > 1e-7])
    total = step[central].sum()
    if not len(positive):
        return 0.0, 0.0, 0.0
    return (
        positive[-1],
        positive[np.searchsorted(np.cumsum(positive), positive.sum() * 0.99)],
        positive.sum() / total,
    )


def calc(task):
    cache, case = task
    stem = key(case)
    f = cache / "roof" / (stem + ".json")
    src = json.loads((cache / (stem + ".json")).read_text("utf8"))
    fp = sha(Path(__file__).read_bytes())
    if f.exists():
        row = json.loads(f.read_text("utf8"))
        if row["input"] == src["gcode_sha256"] and row["fp"] == fp:
            return row["data"]
    data = gzip.open(cache / (stem + ".gz"), "rb").read()
    assert sha(data) == src["gcode_sha256"]
    lines, _, n, _ = strokes(data)
    below = lines[lines[:, 5] == n - 5, :4]
    above = lines[lines[:, 5] == n - 4, :4]
    assert len(above) and len(below)
    span, p99, ratio = unsupported(below, above)
    row = dict(
        case=stem, max_gap_mm=round(span, 5), p99_gap_mm=round(p99, 5), free_fraction=round(ratio, 6)
    )
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps(dict(input=src["gcode_sha256"], fp=fp, data=row)), "utf8")
    tmp.replace(f)
    return row


def build(cache, jobs, partial):
    (cache / "roof").mkdir(exist_ok=True, parents=True)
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
        for r in pool.map(calc, ((cache, c) for c in cases), chunksize=8):
            out.append(r)
            if len(out) % 100 == 0:
                print("Roof", len(out), len(cases), round(time.monotonic() - start, 1), flush=True)
    if partial:
        print("Cached", len(out))
    else:
        assert len(out) == 4942
        writecsv(ROOT / "data/slice/roof.csv", out)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--cache", type=Path, required=True)
    p.add_argument("--jobs", type=int, default=1)
    p.add_argument("--partial", action="store_true")
    args = p.parse_args()
    build(args.cache, args.jobs, args.partial)
