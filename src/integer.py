"""Complete the integer-density matrix without retaining executable printer files."""

import argparse
import gzip
import json
import re
import shutil
import tempfile
import time
import traceback
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

from all_patterns import LABELS
from build import read
from dense_cases import DATA, SHAPES
from paths import AREA, strokes, support, writecsv
from roof import unsupported
from slice_cases import ROOT, key, profile, run, sha
from voxelize import voxel

EXTRACTOR = sha(
    b"".join(
        Path(__file__).with_name(f).read_text("utf-8-sig").encode()
        for f in ("integer.py", "voxelize.py", "paths.py", "roof.py")
    )
)


def pool_cases():
    known = {r["case"] for r in read("data/v2/voxel.csv")}
    assert len(known) == 8224
    todo = []
    for w in (6, 4, 2, 8, 3, 5, 7):
        for d in range(99, 0, -1):
            for pat in LABELS:
                for s in SHAPES:
                    case = (s, w, d, pat, 1)
                    if key(case) not in known:
                        todo.append(case)
    assert len(todo) == 22352
    return todo


def extract(root, rec):
    with gzip.open(root / (rec["case"] + ".gz"), "rb") as f:
        raw = f.read()
    assert rec["gcode_sha256"] == sha(raw)
    height = 12 if rec["shape"] == "beam" else 6
    lines, roles, n, ns = strokes(raw)
    assert n == height * 5
    below = lines[lines[:, 5] == n - 5, :4]
    above = lines[lines[:, 5] == n - 4, :4]
    assert len(below) and len(above)
    d99, dmax = support(below)
    span, p99, ratio = unsupported(below, above)
    q, stats = voxel(lines, height=height)
    total = float(re.search(rb"total filament length .*? : ([\d.]+)", raw)[1])
    rec.update(
        sparse_layers=ns,
        paths_sha256=sha(lines.astype("<f8").tobytes()),
        extractor=EXTRACTOR,
        **stats,
        model_filament_mm=round(total, 3),
        extra_mm=round(total - sum(roles.values()), 4),
        sparse_g=round(roles[b"Sparse infill"] * AREA * 0.00125, 5),
        wall_g=round((roles[b"Outer wall"] + roles[b"Inner wall"]) * AREA * 0.00125, 5),
        d99=round(d99, 6),
        dmax=round(dmax, 6),
        max_gap_mm=round(span, 5),
        p99_gap_mm=round(p99, 5),
        free_fraction=round(ratio, 6),
    )
    return q, rec


def prepare_worker(executable, cache):
    global EXE, ROOTCACHE, CONF
    EXE, ROOTCACHE = executable, cache
    CONF = profile(executable)


def task(case):
    try:
        name = key(case)
        f = ROOTCACHE / "integer" / (name + ".json")
        target = ROOTCACHE / "voxel" / (name + ".npz")
        if f.exists() and target.exists():
            meta = json.loads(f.read_text("utf8"))
            if meta["extractor"] == EXTRACTOR and meta["case"] == name:
                return meta
        if (ROOTCACHE / "pause-integer.txt").exists() or shutil.disk_usage(
            ROOTCACHE
        ).free < 3 * 2**30:
            raise InterruptedError("Pause flag or insufficient disk for temporary slices")
        with tempfile.TemporaryDirectory(dir=ROOTCACHE / "transient") as work:
            root = Path(work)
            run(EXE, root, CONF, case)
            rec = json.loads((root / (name + ".json")).read_text("utf8"))
            q, rec = extract(root, rec)
            part = root / "mesh.npz"
            with part.open("wb") as stream:
                np.savez_compressed(stream, q=q, meta=json.dumps(rec))
            part.replace(target)
            meta = root / "index.json"
            meta.write_text(json.dumps(rec, allow_nan=False), encoding="utf8")
            meta.replace(f)
        return rec
    except (MemoryError, RuntimeError, OSError, AssertionError, ValueError) as e:
        if isinstance(e, InterruptedError):
            raise
        print("Issue", case, traceback.format_exc()[-900:], flush=True)
        return dict(case=key(case), error=str(e)[:200])


def main(exe, root, jobs, only=None, limit=None):
    start = time.monotonic()
    if root.is_relative_to(ROOT):
        raise ValueError("Use an external cache")
    for d in ("integer", "voxel", "transient"):
        (root / d).mkdir(exist_ok=True, parents=True)
    cases = pool_cases()
    if only:
        cases = [case for case in cases if key(case) in only]
        assert len(cases) == len(set(only))
    if limit:
        cases = cases[:limit]
    issues = []
    rows = []
    with ProcessPoolExecutor(
        max_workers=jobs, initializer=prepare_worker, initargs=(exe, root)
    ) as pool:
        for r in pool.map(task, cases, chunksize=2):
            rows.append(r)
            if "error" in r:
                issues.append(r)
            if len(rows) % 100 == 0:
                print(
                    "Progress",
                    len(rows),
                    len(cases),
                    round(time.monotonic() - start, 2),
                    "issues",
                    len(issues),
                    flush=True,
                )
    if issues:
        (root / "integer-errors.json").write_text(json.dumps(issues, indent=2), encoding="utf8")
        raise ValueError(f"{len(issues)} pending jobs. Rerun with the same cache.")
    if not only and not limit:
        writecsv(DATA / "integer.csv", rows)
    print("Complete", len(rows), round(time.monotonic() - start, 1), flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--exe", type=Path, required=True)
    p.add_argument("--cache", type=Path, required=True)
    p.add_argument("--jobs", type=int, default=2)
    p.add_argument("--case", action="append")
    p.add_argument("--limit", type=int)
    a = p.parse_args()
    main(a.exe.resolve(), a.cache.resolve(), a.jobs, a.case, a.limit)
