"""Mesh, position, numerical tolerances, porosity and material assumption study."""

import argparse
import gc
import gzip
import json
import time
from pathlib import Path

import cupy as cp
import numpy as np
from scipy.ndimage import uniform_filter

from build import read
from criterion import compare, measures
from dense_cases import DATA
from elastic import Elastic
from paths import strokes, writecsv
from simulate import MODEL_HASH, TOL
from slice_cases import BASELINES, key, profile, run, sha
from study import HILBERT, SHAPES, STRAIGHT, setting
from voxelize import voxel

ANCHORS = [
    *BASELINES,
    (2, 4, "crosszag"),
    HILBERT,
    STRAIGHT,
    (6, 100, "concentric"),
    (6, 90, "concentric"),
    (6, 25, "grid"),
    (6, 25, "hilbertcurve"),
    (6, 25, "triangles"),
    (6, 30, "gyroid"),
    (6, 99, "grid"),
    (6, 95, "concentric"),
]
CASES = {
    "primary": {},
    "xy06": dict(hxy=0.6),
    "xy03": dict(hxy=0.3),
    "xy02": dict(hxy=0.2),
    "offset_mesh": dict(shift=True),
    "left": dict(center=-40.0),
    "right": dict(center=40.0),
    "short": dict(length=24),
    "stiffer_void": dict(floor=1e-4),
    "softer_void": dict(floor=1e-6),
    "penalty": dict(power=2.0),
    "nu_low": dict(nu=0.33),
    "nu_high": dict(nu=0.42),
    "tight": dict(tol=2e-6),
    "unit_flow": dict(flow=0.94),
    "redistribute": dict(blend=True),
    "unit_blend": dict(flow=0.94, blend=True),
}
FP = sha((MODEL_HASH + Path(__file__).read_text("utf-8-sig")).encode())


def redistribute(rho):
    """Diffuse only overfilled volumes to free volume in neighbouring cells, in plane."""
    v = rho.copy()
    mass = v.sum()
    for radius in (1, 1, 2, 4, 8):
        occupied = np.minimum(v, 1.0)
        spare = 1.0 - occupied
        excess = v - occupied
        size = 2 * radius + 1

        def total(x):
            return uniform_filter(x, size=(1, size, size), mode="constant", cval=0.0) * (size**2)

        cap = total(spare)
        used = np.minimum(excess, np.maximum(0.0, cap))
        share = np.divide(used, cap, out=np.zeros_like(used), where=cap > 1e-11)
        v = v - used + spare * total(share)
    assert abs(v.sum() - mass) < 1.0e-7 * mass
    assert v.min() > -1.0e-7
    return np.maximum(v, 0.0)


def toolpath(orig, root, case, exe, expected=None):
    name = key(case)
    for folder in (orig, root, root / "reslice"):
        f = folder / (name + ".gz")
        if f.exists():
            break
    else:
        folder = root / "reslice"
        folder.mkdir(exist_ok=True, parents=True)
        run(exe, folder, profile(exe), case)
        f = folder / (name + ".gz")
    meta = json.loads((folder / (name + ".json")).read_text("utf8"))
    with gzip.open(f) as g:
        raw = g.read()
    assert meta["gcode_sha256"] == sha(raw)
    lines, _, _, _ = strokes(raw)
    digest = sha(lines.astype("<f8").tobytes())
    if expected is not None:
        assert expected == digest, (case, expected, digest)
    return lines, digest


def dimensions(shape, options):
    h = 12 if shape == "beam" else 6
    step = options.get("hxy", 0.4)
    l = options.get("length", 48)
    nx = round(l / step) + int(options.get("shift", False))
    ny = round(24 / step) + int(options.get("shift", False))
    return (5 * h, ny, nx), (l / nx, 24 / ny, 0.2)


def make_density(lines, shape, options):
    n, step = dimensions(shape, options)
    q, _ = voxel(
        lines,
        length=options.get("length", 48),
        height=n[0] * 0.2,
        px=step[0],
        py=step[1],
        center=options.get("center", 0.0),
        flow=options.get("flow", 1.0),
    )
    assert q.shape == n
    rho = q.astype(float) / 16000
    return redistribute(rho) if options.get("blend", False) else rho


def run_case(box, rho, options):
    tol = options.get("tol", TOL)
    u, mix, rec = box.solve(
        rho, power=options.get("power", 1.0), floor=options.get("floor", 1e-5), tol=tol, limit=49152
    )
    assert max(rec["residual_axial"], rec["residual_bending"]) < tol, rec
    rec.update(measures(u.get(), mix, rho, box.step, box.nu))
    return rec


def study_cases(early):
    chosen = list(ANCHORS)
    if not early:
        for pat in ("hilbertcurve", "concentric", "zig-zag"):
            for w in (1, 2, 4, 8):
                if (w, 100, pat) not in chosen:
                    chosen.append((w, 100, pat))
        for table in ("five_levels", "alternatives"):
            for r in read("results/v2/" + table + ".csv"):
                if r["status"] == "eligible" and setting(r) not in chosen:
                    chosen.append(setting(r))
    return chosen


def run_all(orig, root, exe, early=False, only=None):
    chosen = study_cases(early)
    refs = {r["case"]: r["paths_sha256"] for r in read("data/v2/voxel.csv")}
    if not early:
        refs.update(
            {
                r["case"]: r["paths_sha256"]
                for f in ("integer", "one")
                for r in read(f"data/v2/{f}.csv")
            }
        )
    folder = root / "variants"
    folder.mkdir(exist_ok=True, parents=True)
    start = time.monotonic()
    table = []
    for label, options in CASES.items():
        if only and label not in only:
            continue
        for sh in SHAPES:
            shape, step = dimensions(sh, options)
            box = None
            for k in chosen:
                job = (sh, *k, 1)
                name = key(job)
                f = folder / (label + "__" + name + ".json")
                if f.exists():
                    rec = json.loads(f.read_text("utf8"))
                    if rec["fp"] == FP and rec["paths_sha256"] == refs[name]:
                        table.append(rec)
                        continue
                if box is None:
                    box = Elastic(shape, step, options.get("nu", 0.38))
                    base = run_case(box, np.ones(shape), options)
                lines, digest = toolpath(orig, root, job, exe, refs[name])
                rho = make_density(lines, sh, options)
                del lines
                result = run_case(box, rho, options)
                ratios = compare(result, base)
                rec = dict(
                    variant=label,
                    case=name,
                    shape=sh,
                    walls=k[0],
                    density=k[1],
                    pattern=k[2],
                    fp=FP,
                    paths_sha256=digest,
                    nx=shape[2],
                    ny=shape[1],
                    nz=shape[0],
                    dx=step[0],
                    dy=step[1],
                    dz=step[2],
                    rho_mean=float(rho.mean()),
                    occupied=float(np.minimum(1, rho).mean()),
                    iteration=result["iterations"],
                    residual_axial=result["residual_axial"],
                    residual_bending=result["residual_bending"],
                    end_imbalance=result["end_imbalance"],
                    symmetry=result["symmetry"],
                    Ka=result["ax"],
                    Kb=result["bend"],
                    Qa=result["a_q99"],
                    Qb=result["b_q99"],
                    K0a=base["ax"],
                    K0b=base["bend"],
                    Q0a=base["a_q99"],
                    Q0b=base["b_q99"],
                    a_stiffness=ratios["a_stiffness"],
                    b_stiffness=ratios["b_stiffness"],
                    a_q99=ratios["a_q99"],
                    b_q99=ratios["b_q99"],
                )
                tmp = f.with_suffix(".part")
                tmp.write_text(json.dumps(rec, allow_nan=False), encoding="utf8")
                tmp.replace(f)
                table.append(rec)
                del rho
            print(label, sh, len(table), round(time.monotonic() - start, 1), flush=True)
            del box
            gc.collect()
            cp.get_default_memory_pool().free_all_blocks()
    if only or early:
        writecsv(root / "variants_preview.csv", table)
    else:
        assert len(table) == len(chosen) * 2 * len(CASES)
        writecsv(DATA / "variants.csv", table)
    print("Completed", len(table), flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--original", type=Path, required=True)
    p.add_argument("--cache", type=Path, required=True)
    p.add_argument("--exe", type=Path, required=True)
    p.add_argument("--early", action="store_true")
    p.add_argument("--only", action="append")
    a = p.parse_args()
    run_all(a.original.resolve(), a.cache.resolve(), a.exe.resolve(), a.early, a.only)
