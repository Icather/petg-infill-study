"""A small, real-geometry, CPU-only replication without a slicer or downloaded release assets."""

import argparse
import io
import json
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

import numpy as np

from build import read
from dense_cases import DATA
from slice_cases import sha

DEMOS = (
    "thin_w6_d100_concentric_r1",
    "beam_w6_d100_concentric_r1",
    "thin_w6_d100_hilbertcurve_r1",
    "beam_w6_d100_hilbertcurve_r1",
    "thin_w6_d025_grid_r1",
    "beam_w6_d025_grid_r1",
)
OUT = DATA / "sample" / "voxel"


def make(folder):
    OUT.mkdir(exist_ok=True, parents=True)
    for name in DEMOS:
        with np.load(folder / "voxel" / (name + ".npz"), allow_pickle=False) as z:
            q = z["q"]
            meta = json.loads(str(z["meta"]))
            assert sha(q.tobytes()) == meta["encoded_sha256"]
        keep = {k: meta[k] for k in ("case", "shape", "encoded_sha256", "paths_sha256")}
        with ZipFile(OUT / (name + ".npz"), "w", compression=ZIP_DEFLATED) as bundle:
            for label, arr in (("q", q), ("meta", np.array(json.dumps(keep)))):
                data = io.BytesIO()
                np.save(data, arr, allow_pickle=False)
                info = ZipInfo(label + ".npy", (2026, 12, 16, 0, 0, 0))
                info.create_system = 3
                info.external_attr = 0o100644 << 16
                info.compress_type = ZIP_DEFLATED
                bundle.writestr(info, data.getvalue())


def check():
    ids = set(DEMOS)
    for r in read("data/v2/voxel.csv"):
        if r["case"] not in ids:
            continue
        ids.remove(r["case"])
        with np.load(OUT / (r["case"] + ".npz"), allow_pickle=False) as obj:
            q = obj["q"]
            assert sha(q.tobytes()) == r["encoded_sha256"]
            assert q.shape == ((30, 60, 120) if r["shape"] == "thin" else (60, 60, 120))
            meta = json.loads(str(obj["meta"]))
            assert set(meta) == {"case", "shape", "encoded_sha256", "paths_sha256"}
            assert all(r[k] == v for k, v in meta.items())
    assert not ids
    print("Sample hashes and dimensions passed", len(DEMOS), flush=True)


def replicate(names, threads):
    import time

    from criterion import compare
    from matrix_cpu import get_num_threads, set_num_threads, trial
    from voxelize import get

    set_num_threads(min(threads, get_num_threads()))
    scores = {r["case"]: r for r in read("data/v2/fea.csv")}
    bases = {}
    for name in names:
        t = time.monotonic()
        a, meta = get(OUT.parent, name)
        sh = meta["shape"]
        if sh not in bases:
            bases[sh] = trial(np.ones_like(a))
        out = trial(a)
        result = compare(out, bases[sh])
        other = scores[name]
        print(name, round(time.monotonic() - t, 2), "s", flush=True)
        print("CPU residual", out["residual"])
        for field in ("ax", "bend", "a_q99", "b_q99", "a_principal", "b_principal"):
            err = abs(out[field] / float(other[field]) - 1)
            print(
                field, "CPU", out[field], "archived GPU", other[field], "relative difference", err
            )
            if err > 0.005:
                raise ArithmeticError(f"Over 0.5% discrepancy in {name} {field}")
        print(
            "CPU normalized response",
            {k: round(result[k], 7) for k in ("a_q99", "b_q99", "a_principal", "b_principal")},
            flush=True,
        )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--make", type=Path)
    p.add_argument("--check-only", action="store_true")
    p.add_argument("--threads", type=int, default=4)
    choice = p.add_mutually_exclusive_group()
    choice.add_argument("--case", choices=DEMOS, action="append")
    choice.add_argument("--all", action="store_true", help="recompute all six supplied examples")
    args = p.parse_args()
    if args.threads < 1 or not __debug__:
        p.error("Use at least one thread, with assertions enabled")
    if args.make:
        make(args.make)
    check()
    if not args.check_only:
        replicate(DEMOS if args.all else (args.case or [DEMOS[0]]), args.threads)
