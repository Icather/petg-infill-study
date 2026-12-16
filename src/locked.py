"""Locked Zag controls its own skin and skeleton density. Sweep both in a separate arm."""

import argparse
import json
import tempfile
import time
from pathlib import Path

import numpy as np

from dense_cases import DATA, SHAPES
from integer import EXTRACTOR, extract
from paths import writecsv
from slice_cases import ROOT, key, profile, run, sha

FP = sha((EXTRACTOR + Path(__file__).read_text("utf-8-sig")).encode())


def one(exe, folder, base, case):
    name = key(case)
    i = folder / "index" / (name + ".json")
    v = folder / "voxel" / (name + ".npz")
    level = f"{case[2]}%"
    cfg = dict(base, skin_infill_density=level, skeleton_infill_density=level)
    if i.exists() and v.exists():
        r = json.loads(i.read_text("utf8"))
        if r.get("extractor") == FP:
            return r
    with tempfile.TemporaryDirectory(dir=folder) as path:
        root = Path(path)
        run(exe, root, cfg, case)
        meta = json.loads((root / (name + ".json")).read_text("utf8"))
        q, r = extract(root, meta)
        r.update(skin=case[2], skeleton=case[2], extractor=FP)
        part = root / "q.npz"
        np.savez_compressed(part, q=q, meta=json.dumps(r))
        part.replace(v)
        f = root / "index.json"
        f.write_text(json.dumps(r, allow_nan=False), encoding="utf8")
        f.replace(i)
    return r


def main(exe, cache, smoke=False):
    if cache.is_relative_to(ROOT):
        raise ValueError("use an external cache")
    folder = cache / "locked"
    for d in ("index", "voxel"):
        (folder / d).mkdir(exist_ok=True, parents=True)
    cfg = profile(exe)
    start = time.monotonic()
    out = []
    for w in [6] if smoke else (6, 4, 2, 8, 3, 5, 7):
        for d in [1, 30, 95] if smoke else range(1, 100):
            for sh in SHAPES:
                out.append(one(exe, folder, cfg, (sh, w, d, "lockedzag", 1)))
                if len(out) % 50 == 0:
                    print("Progress", len(out), round(time.monotonic() - start, 2), flush=True)
    if not smoke:
        assert len(out) == 1386
        writecsv(DATA / "locked.csv", out)
    else:
        print([(r["density"], r["grams"]) for r in out])
    print("Complete", len(out), round(time.monotonic() - start, 1), flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--exe", type=Path, required=True)
    p.add_argument("--cache", type=Path, required=True)
    p.add_argument("--smoke", action="store_true")
    a = p.parse_args()
    main(a.exe.resolve(), a.cache.resolve(), a.smoke)
