"""Optional independent slicer, CPU and mesh sensitivity checks for the four-tier amendment."""

import argparse
import json
from pathlib import Path
from time import monotonic

import numpy as np

from build import read
from dense_cases import DATA
from paths import writecsv
from slice_cases import ROOT, key, profile, run
from voxelize import cached, get

# Include both previous middle settings and the close challenger at 45%.
CASES = [
    (4, 45, "crosszag"),
    (5, 60, "concentric"),
    (2, 4, "crosszag"),
    (6, 100, "concentric"),
    (4, 8, "crosszag"),
    (8, 8, "adaptivecubic"),
    (3, 45, "crosszag"),
]
# After the fine mesh revealed a reversal, expand the GPU check to the top five
# light candidates. Keep the original seven settings for the CPU comparison.
EXTENDED = CASES + [(2, 45, "crosszag"), (8, 10, "2dlattice"), (3, 45, "concentric")]
SHAPES = ("thin", "beam")


def reslice(root, exe):
    ref = {r["case"]: r for r in read("data/v2/voxel.csv")}
    conf = profile(exe)
    folder = root / "reslice"
    folder.mkdir(exist_ok=True)
    (root / "voxel").mkdir(exist_ok=True)
    out = []
    for spec in EXTENDED:
        for shape in SHAPES:
            job = (shape, *spec, 1)
            name = key(job)
            run(exe, folder, conf, job)
            row = json.loads((folder / (name + ".json")).read_text("utf8"))
            check = cached(folder, root, row)
            assert check["case"] == name
            for field in ("seconds", "grams", "paths_sha256", "encoded_sha256", "sparse_layers"):
                assert str(check[field]) == ref[name][field], (
                    name,
                    field,
                    check[field],
                    ref[name][field],
                )
            out.append(
                {
                    k: check[k]
                    for k in (
                        "case",
                        "seconds",
                        "grams",
                        "paths_sha256",
                        "encoded_sha256",
                        "sparse_layers",
                    )
                }
            )
    writecsv(DATA / "spacing_reslice.csv", out)


def cpu(root):
    from matrix_cpu import get_num_threads, set_num_threads, trial
    from verify_full import TOL, VERSION, delta

    set_num_threads(min(6, get_num_threads()))
    raw = {r["case"]: r for r in read("data/v2/snapshot_solve.csv")}
    for r in read("data/v2/snapshot_opening.csv"):
        raw[r["case"]].update(r)
    rows = []
    start = monotonic()
    for spec in CASES:
        for shape in SHAPES:
            name = key((shape, *spec, 1))
            rho, meta = get(root, name)
            assert meta["encoded_sha256"] == raw[name]["encoded_sha256"]
            base = dict(
                case=name, solver=VERSION, encoded_sha256=meta["encoded_sha256"], tolerance=TOL
            )
            file = root / (name + ".cpu.json")
            if file.exists():
                row = json.loads(file.read_text("utf8"))
                assert all(row[k] == v for k, v in base.items())
            else:
                row = dict(**base, **trial(rho, tolerance=TOL))
                file.write_text(json.dumps(row, allow_nan=False), "utf8")
            result = delta(row, raw[name])
            print(name, round(monotonic() - start, 2), result["open_max_rel"], flush=True)
            rows.append(row)
    writecsv(DATA / "spacing_cpu.csv", rows)


def gpu(root):
    """Evaluate 40 channels under each joint change of physical or numerical assumptions."""
    import gc

    import cupy as cp

    from criterion import measures
    from elastic import Elastic
    from fracture import AXES, RULES
    from opening import evaluate
    from slice_cases import sha
    from variants import CASES as variants
    from variants import FP, TOL, dimensions, make_density, toolpath

    fp = sha((FP + Path(__file__).read_text("utf8")).encode())
    hashes = {r["case"]: r["paths_sha256"] for r in read("data/v2/spacing_reslice.csv")}
    rows = []
    start = monotonic()
    for label, options in variants.items():
        limit = options.get("tol", TOL)
        for shape in SHAPES:
            dims, step = dimensions(shape, options)
            box = None
            for spec in [None, *EXTENDED]:
                name = "ideal_" + shape if spec is None else key((shape, *spec, 1))
                path = root / (label + "-" + name + ".audit.json")
                mark = hashes.get(name, "ideal")
                if path.exists():
                    q = json.loads(path.read_text("utf8"))
                    if q["fp"] == fp and q["path"] == mark:
                        rows.append(q)
                        continue
                if box is None:
                    box = Elastic(dims, step, options.get("nu", 0.38))
                if spec is None:
                    rho = np.ones(dims)
                else:
                    job = (shape, *spec, 1)
                    assert (root / "reslice" / (name + ".gz")).is_file()
                    lines, _ = toolpath(root, root, job, None, hashes[name])
                    rho = make_density(lines, shape, options)
                u, mix, res = box.solve(
                    rho,
                    power=options.get("power", 1.0),
                    floor=options.get("floor", 1e-5),
                    tol=limit,
                    limit=49152,
                )
                err = max(res["residual_axial"], res["residual_bending"])
                assert err < limit, (label, name, err)
                dis = u.get()
                del u
                stress = measures(dis, mix, rho, box.step, box.nu)
                opening = evaluate(dis, mix, rho, box.step, box.nu)
                q = dict(
                    variant=label,
                    case=name,
                    fp=fp,
                    path=mark,
                    iterations=res["iterations"],
                    residual=err,
                    tolerance=limit,
                    ax=res["ax"],
                    bend=res["bend"],
                    a_q99=stress["a_q99"],
                    b_q99=stress["b_q99"],
                    **{m + "_" + s: opening[m + "_" + s] for m in AXES for s in RULES},
                )
                del rho, dis
                tmp = path.with_suffix(".part")
                tmp.write_text(json.dumps(q, allow_nan=False), "utf8")
                tmp.replace(path)
                rows.append(q)
            print(label, shape, len(rows), round(monotonic() - start, 1), flush=True)
            del box
            gc.collect()
            cp.get_default_memory_pool().free_all_blocks()
    assert len(rows) == 374
    writecsv(DATA / "spacing_models.csv", rows)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cache", type=Path, required=True)
    p.add_argument("--exe", type=Path)
    p.add_argument("--cpu", action="store_true")
    p.add_argument("--gpu", action="store_true")
    args = p.parse_args()
    root = args.cache.resolve()
    if root.is_relative_to(ROOT):
        p.error("Use a separate working folder")
    root.mkdir(parents=True, exist_ok=True)
    if args.exe:
        reslice(root, args.exe.resolve())
    if args.cpu:
        cpu(root)
    if args.gpu:
        gpu(root)
