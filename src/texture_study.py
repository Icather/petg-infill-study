"""Evaluate the directional perturbation on preselected sweeps, controls and external groups."""

import argparse
import gc
import gzip
import json
import time
from pathlib import Path

import cupy as cp
import numpy as np

from all_patterns import LABELS
from build import read
from dense_cases import DATA, SHAPES
from directional import Directional, compute, reference, relative
from external import groups
from paths import strokes, writecsv
from simulate import MODEL_HASH
from slice_cases import key, sha
from texture import fabric
from variants import study_cases, toolpath
from voxelize import get, voxel

FP = sha(
    (
        MODEL_HASH
        + "".join(
            Path(__file__).with_name(n).read_text("utf-8-sig")
            for n in ("texture.py", "directional.py", "texture_study.py", "reinforce.cu")
        )
    ).encode()
)


def schedule(early):
    full = {r["pattern"] for r in read("data/v2/voxel.csv") if r["density"] == "100"}
    controls = study_cases(early)
    choices = list(controls)
    if not early:
        for p in ("hilbertcurve", "concentric", "zig-zag"):
            for w in range(1, 9):
                if (w, 100, p) not in choices:
                    choices.append((w, 100, p))
    for d in (15, 25, 30, 50, 95, 99, 100):
        for p in LABELS:
            if d == 100 and p not in full:
                continue
            k = (6, d, p)
            if k not in choices:
                choices.append(k)
    return [(shape, *k, 1) for shape in SHAPES for k in choices]


def external(index):
    old = {r["Exp"]: r for r in groups()}
    tasks = []
    for r in read("data/v2/transfer_fea.csv"):
        src = old[r["exp"]]
        pat = {"Grid": "grid", "Cubic": "cubic", "Rectilinear": "zig-zag"}[src["IP"]]
        job = ("ext" + r["exp"], int(src["WL"]), int(round(100 * float(src["ID"]))), pat, 1)
        index[key(job)] = r
        tasks.append(job)
    return sorted(tasks, key=lambda job: (index[key(job)]["ny"], index[key(job)]["nz"], job))


def parameters(job, idx):
    sh = job[0]
    if sh.startswith("ext"):
        return tuple(int(idx["n" + d]) for d in "zyx"), tuple(float(idx["d" + d]) for d in "xyz")
    return (60 if sh == "beam" else 30, 60, 120), (0.4, 0.4, 0.2)


def grid(orig, root, exe, job, expected):
    name = key(job)
    if job[0].startswith("ext"):
        with gzip.open(orig / (name + ".gz"), "rb") as f:
            lines, _, _, _ = strokes(f.read())
        assert sha(lines.astype("<f8").tobytes()) == expected["path_hash"]
        shape, step = parameters(job, expected)
        w = 15 if expected["orientation"] == "X" else 6
        q, meta = voxel(lines, height=shape[0] * step[2], width=w, pz=step[2])
        assert meta["encoded_sha256"] == expected["encoded_sha256"]
        rho = q.astype(float) / 16000
    else:
        lines, _ = toolpath(orig, root, job, exe, expected["paths_sha256"])
        rho, meta = get(root / "one" if job[1] == 1 else root, name)
        assert meta["encoded_sha256"] == expected["encoded_sha256"]
        shape, step = parameters(job, expected)
    assert rho.shape == shape
    M = fabric(lines, rho, step)
    return rho, M


def simulation(orig, root, exe, early=False, foreign=False, limit=None):
    start = time.monotonic()
    idata = {}
    outname = "texture_external" if foreign else "texture"
    if foreign:
        tasks = external(idata)
    else:
        for file in ["voxel"] if early else ["voxel", "integer", "one"]:
            idata.update({r["case"]: r for r in read("data/v2/" + file + ".csv")})
        tasks = schedule(early)
    if limit:
        tasks = tasks[:limit]
    folder = root / "direction"
    folder.mkdir(exist_ok=True, parents=True)
    current = None
    box = None
    rows = []
    for i, job in enumerate(tasks):
        name = key(job)
        meta = idata[name]
        dest = folder / (name + ".json")
        if dest.exists():
            old = json.loads(dest.read_text("utf8"))
            if old["encoded_sha256"] == meta["encoded_sha256"] and old["fp"] == FP:
                rows.append(old)
                continue
        shape, step = parameters(job, meta)
        if current != (shape, step):
            del box
            gc.collect()
            cp.get_default_memory_pool().free_all_blocks()
            box = Directional(shape, step)
            base = reference(box)
            current = shape, step
        rho, M = grid(orig, root, exe, job, meta)
        rec = compute(box, rho, M)
        scores = relative(rec, base)
        weights = np.clip(rho, 0, 1)
        fractions = (M * weights).sum(axis=(1, 2, 3)) / weights.sum()
        assert abs(fractions[0] + fractions[4] + 2 * fractions[2] - 1) < 1e-8
        del rho, M
        result = dict(
            case=name,
            shape=job[0],
            walls=job[1],
            density=job[2],
            pattern=job[3],
            encoded_sha256=meta["encoded_sha256"],
            fp=FP,
            iterations=rec["iterations"],
            residual_axial=rec["residual_axial"],
            residual_bending=rec["residual_bending"],
            symmetry=rec["symmetry"],
            end_imbalance=rec["end_imbalance"],
            **{"m" + str(4 - i) + str(i): v for i, v in enumerate(fractions)},
            **{
                k + "_raw": rec[k]
                for k in ("ax", "bend", "a_vm", "b_vm", "a_mild", "b_mild", "a_severe", "b_severe")
            },
            **{
                k + "_reference": base[k]
                for k in ("ax", "bend", "a_vm", "b_vm", "a_mild", "b_mild", "a_severe", "b_severe")
            },
            **scores,
        )
        tmp = dest.with_suffix(".part")
        tmp.write_text(json.dumps(result, allow_nan=False), encoding="utf8")
        tmp.replace(dest)
        rows.append(result)
        if (i + 1) % 10 == 0 or i < 3:
            print(i + 1, len(tasks), name, round(time.monotonic() - start, 1), flush=True)
    if limit or (early and not foreign):
        writecsv(root / (outname + "_preview.csv"), rows)
    else:
        writecsv(DATA / (outname + ".csv"), rows)
    print("Completed", len(rows), round(time.monotonic() - start, 1), flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--original", type=Path)
    p.add_argument("--external", type=Path)
    p.add_argument("--cache", type=Path, required=True)
    p.add_argument("--exe", type=Path)
    p.add_argument("--early", action="store_true")
    p.add_argument("--limit", type=int)
    a = p.parse_args()
    if bool(a.original) == bool(a.external):
        p.error("pass exactly one of --original or --external")
    simulation(
        (a.external or a.original).resolve(),
        a.cache.resolve(),
        a.exe.resolve() if a.exe else None,
        a.early,
        bool(a.external),
        a.limit,
    )
