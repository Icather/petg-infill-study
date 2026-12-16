"""Surface cracks along four faces. Cache nonlinear-in-geometry, linear-elastic compliance tests."""

import argparse
import gc
import hashlib
import json
import time
from pathlib import Path

import cupy as cp
import numpy as np

from all_patterns import LABELS
from build import read
from dense_cases import DATA, SHAPES
from paths import writecsv
from simulate import MODEL_HASH
from slice_cases import BASELINES, key
from slit import DEPTHS, FACES, occupancy
from slit_gpu import Slit
from study import setting
from variants import dimensions, make_density, toolpath
from voxelize import get

FP = hashlib.sha256(
    (
        MODEL_HASH
        + "".join(
            Path(__file__).with_name(a).read_text("utf-8-sig")
            for a in ("slit.py", "slit_gpu.py", "slit_run.py", "variants.py")
        )
    ).encode()
).hexdigest()
PATTERNS = ("hilbertcurve", "concentric", "zig-zag")
ORDER = (6, 1, 2, 3, 4, 5, 7, 8)


def selection(early, fine):
    if fine:
        return [
            None,
            *[(w, 100, p) for p in ("hilbertcurve", "concentric") for w in (6, 1)],
            (6, 25, "grid"),
            (6, 25, "hilbertcurve"),
            (6, 100, "zig-zag"),
        ]
    keys = [
        None,
        *[(w, 100, p) for p in PATTERNS for w in ORDER],
        *[(6, d, p) for d in (25, 50) for p in LABELS],
        *BASELINES,
        (6, 90, "concentric"),
        (6, 95, "concentric"),
        (6, 99, "grid"),
    ]
    if not early:
        for table in ("five_levels", "alternatives", "guarded", "resistant"):
            for row in read(f"results/v2/{table}.csv"):
                if row["status"] == "eligible":
                    keys.append(setting(row))
    return list(dict.fromkeys(keys))


def inputs(root, original, exe, sh, k, options):
    shape, step = dimensions(sh, options)
    if k is None:
        return np.ones(shape), "ideal_" + sh, "ideal", "ideal"
    job = (sh, *k, 1)
    name = key(job)
    rho, rec = get(root / "one" if k[0] == 1 else root, name)
    if options:
        lines, digest = toolpath(original, root, job, exe, rec["paths_sha256"])
        rho = make_density(lines, sh, options)
        assert digest == rec["paths_sha256"]
    assert rho.shape == shape
    encoded = hashlib.sha256(np.rint(16000 * rho).astype("<u2").tobytes()).hexdigest()
    if not options:
        assert rec["encoded_sha256"] == encoded
    return rho, name, rec["paths_sha256"], encoded


def collect(root, original, exe, early, fine, count):
    options = {"hxy": 0.2} if fine else {}
    target = "slit_fine" if fine else "slit"
    folder = root / target
    folder.mkdir(parents=True, exist_ok=True)
    keys = selection(early, fine)[:count]
    t0 = time.monotonic()
    total = len(keys) * len(FACES) * len(DEPTHS) * 2
    rows = []
    for sh in SHAPES:
        shape, step = dimensions(sh, options)
        solver = None
        for k in keys:
            rho, name, path, digest = inputs(root, original, exe, sh, k, options)
            for face in FACES:
                for low, depth in zip((0, *DEPTHS[:-1]), DEPTHS):
                    f = folder / (name + "_" + face + "_" + str(depth) + ".json")
                    if f.exists():
                        old = json.loads(f.read_text("utf8"))
                        if (
                            old["encoded_sha256"] == digest
                            and old["fp"] == FP
                            and old["paths_sha256"] == path
                        ):
                            rows.append(old)
                            continue
                    if (root / "pause-slit.txt").exists():
                        raise RuntimeError("Slit study paused")
                    if solver is None:
                        solver = Slit(shape, step)
                    before, product, upper = occupancy(rho, step, face, low, depth)
                    rec = solver.split(rho, face, depth)
                    assert max(rec["residual_axial"], rec["residual_bending"]) < 2e-6
                    base = k if k else (0, 100, "ideal")
                    out = dict(
                        case=name,
                        shape=sh,
                        walls=base[0],
                        density=base[1],
                        pattern=base[2],
                        face=face,
                        depth_mm=depth,
                        previous_mm=low,
                        xy_mm=step[0],
                        z_mm=step[2],
                        area_lower=before,
                        area_product=product,
                        area_upper=upper,
                        fp=FP,
                        paths_sha256=path,
                        encoded_sha256=digest,
                        **rec,
                    )
                    tmp = f.with_suffix(".tmp")
                    tmp.write_text(json.dumps(out, allow_nan=False), encoding="utf8")
                    tmp.replace(f)
                    rows.append(out)
            print(
                target,
                len(rows),
                total,
                name,
                "seconds",
                round(time.monotonic() - t0, 1),
                flush=True,
            )
        del solver
        gc.collect()
        cp.get_default_memory_pool().free_all_blocks()
    assert len(rows) == total
    table = root / (target + "_preview.csv") if early or count else DATA / (target + ".csv")
    writecsv(table, rows)
    print("Finished", len(rows), round(time.monotonic() - t0, 1), flush=True)


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("--early", action="store_true")
    a.add_argument("--fine", action="store_true")
    a.add_argument("--cache", required=True, type=Path)
    a.add_argument("--original", required=True, type=Path)
    a.add_argument("--exe", required=True, type=Path)
    a.add_argument("--first", type=int)
    v = a.parse_args()
    collect(v.cache.resolve(), v.original.resolve(), v.exe.resolve(), v.early, v.fine, v.first)
