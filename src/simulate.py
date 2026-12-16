"""Batch 3-D displacement solves. Keep files with machine paths outside the repository."""

import argparse
import hashlib
import json
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

from build import read
from criterion import measures
from dense_cases import DATA
from elastic import Elastic
from paths import writecsv
from voxelize import get

MODEL_HASH = hashlib.sha256(
    b"".join(
        Path(__file__).with_name(x).read_text("utf-8-sig").encode()
        for x in ("elastic.py", "elastic.cu", "criterion.py", "hex8.py")
    )
).hexdigest()
CELLS = {"beam": (60, 60, 120), "thin": (30, 60, 120)}
STEP = (0.4, 0.4, 0.2)
TOL = 2e-5


def base(shape):
    spec = CELLS[shape]
    solid = np.ones(spec)
    return solid, {
        "case": "ideal_" + shape,
        "shape": shape,
        "encoded_sha256": hashlib.sha256((solid * 16000).astype("<u2").tobytes()).hexdigest(),
    }


def key(r):
    # Fixed-wall curves first. Start with anchors, then density sweeps, then fine points.
    w = int(r["walls"])
    d = int(r["density"])
    anchors = [
        (6, 100, "hilbertcurve"),
        (6, 100, "zig-zag"),
        (4, 30, "cubic"),
        (3, 15, "zig-zag"),
        (2, 4, "crosszag"),
        (6, 50, "cubic"),
        (2, 8, "adaptivecubic"),
        (6, 25, "grid"),
        (6, 25, "hilbertcurve"),
    ]
    a = (w, d, r["pattern"])
    wall = [6, 4, 2, 8, 3, 5, 7, 1].index(w)
    return (
        anchors.index(a) if a in anchors else 100,
        int(d % 5 != 0 and d not in (8, 98, 99)),
        wall,
        -d,
        r["pattern"],
        r["shape"],
    )


def read_cache(folder, row):
    file = folder / (row["case"] + ".json")
    if not file.exists():
        return None
    r = json.loads(file.read_text(encoding="utf8"))
    if (
        r["model"] != MODEL_HASH
        or r["encoded_sha256"] != row["encoded_sha256"]
        or r["case"] != row["case"]
        or not r["converged"]
    ):
        return None
    return r


def finish(folder, row, rho, u, mix, info):
    m = measures(u, mix, rho, STEP)
    out = dict(
        case=row["case"],
        shape=row["shape"],
        encoded_sha256=row["encoded_sha256"],
        model=MODEL_HASH,
        converged=int(max(info["residual_axial"], info["residual_bending"]) < TOL),
        **info,
        **m,
    )
    tmp = folder / (row["case"] + ".part")
    tmp.write_text(json.dumps(out, allow_nan=False), encoding="utf8")
    tmp.replace(tmp.with_suffix(".json"))
    return out


def batch(
    root,
    selected=None,
    previous=False,
    *,
    integer=False,
    pending=False,
    locked=False,
    one=False,
    opening=False,
):
    start = time.monotonic()
    if one:
        assert not integer
        root = root / "one"
    if locked:
        assert not pending and not integer
        root = root / "locked"
    folder = root / "solve"
    folder.mkdir(exist_ok=True, parents=True)
    complete = {}
    if opening:
        from opening import lookup, save

        outdir = root / "opening"
        outdir.mkdir(exist_ok=True, parents=True)

    def finish_case(row, rho, u, mix, info):
        final = finish(folder, row, rho, u, mix, info)
        if opening:
            complete[row["case"]] = save(outdir, final, u, mix, rho, STEP)
        return final

    if pending:
        assert (integer or one) and not previous
        rows = sorted(
            (json.loads(path.read_text("utf8")) for path in (root / "integer").glob("*.json")),
            key=key,
        )
    else:
        stem = "locked" if locked else "integer" if integer else "voxel"
        if one:
            stem = "one_locked" if locked else "one"
        rows = sorted(read("data/v2/" + stem + ".csv"), key=key)
    ideals = [] if (integer or locked or one) else [base(sh)[1] for sh in CELLS]
    if selected:
        rows = [r for r in rows if r["case"] in selected]
        assert len(rows) == len(set(selected))
    work = ideals + rows
    grids = {}
    track = {}
    todo = []
    for row in work:
        cache = read_cache(folder, row)
        if opening and cache:
            op = lookup(outdir, row["case"], cache)
            if op:
                complete[row["case"]] = op
            else:
                cache = None
        if cache is None:
            todo.append(row)
        else:
            track[row["case"]] = cache
    print("Found", len(track), "pending", len(todo), "of", len(work), flush=True)
    if previous:
        assert not todo
    with ThreadPoolExecutor(max_workers=1) as pool:
        future = None
        for i, row in enumerate(todo):
            case, sh = row["case"], row["shape"]
            if (root / "pause.txt").exists():
                raise RuntimeError("Paused by user at " + case)
            if sh not in grids:
                grids[sh] = Elastic(CELLS[sh], STEP)
            rho, meta = base(sh) if case.startswith("ideal_") else get(root, case)
            assert meta["encoded_sha256"] == row["encoded_sha256"]
            u, mix, info = grids[sh].solve(rho, tol=TOL)
            if max(info["residual_axial"], info["residual_bending"]) >= TOL:
                print("Retry", case, info, flush=True)
                u, mix, info = grids[sh].solve(rho, tol=TOL, limit=65536)
            if future:
                done = future.result()
                track[done["case"]] = done
                if not done["converged"]:
                    print("Unconverged", done["case"], flush=True)
            future = pool.submit(finish_case, row, rho, u.get(), mix, info)
            if i < 20 or (i + 1) % 50 == 0:
                print(
                    i + 1,
                    len(todo),
                    case,
                    "iters",
                    info["iterations"],
                    "seconds",
                    round(time.monotonic() - start, 1),
                    flush=True,
                )
        if future:
            done = future.result()
            track[done["case"]] = done
    result = [track[r["case"]] for r in work]
    assert len(result) == len(work) == len(track)
    bad = [r["case"] for r in result if not r["converged"]]
    if bad:
        raise ValueError("Pending convergence: " + str(bad))
    if not selected and not pending:
        sizes = {"voxel": 8226, "integer": 22352, "locked": 1386, "one": 4368, "one_locked": 198}
        assert len(result) == sizes[stem]
        writecsv(DATA / ("fea.csv" if stem == "voxel" else f"fea_{stem}.csv"), result)
        if opening:
            assert len(complete) == len(result)
            outname = "opening.csv" if stem == "voxel" else f"opening_{stem}.csv"
            writecsv(DATA / outname, [complete[r["case"]] for r in work])
    print("Solved", len(result), "seconds", round(time.monotonic() - start, 1), flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--cache", type=Path, required=True)
    p.add_argument("--case", action="append")
    p.add_argument("--read-only", action="store_true")
    p.add_argument(
        "--integer", action="store_true", help="integer extension instead of initial grid"
    )
    p.add_argument(
        "--pending",
        action="store_true",
        help="process the present extension cache, no publication CSV yet",
    )
    p.add_argument("--locked", action="store_true", help="paired skin and skeleton variation")
    p.add_argument("--one", action="store_true", help="user-requested one-wall arm")
    p.add_argument(
        "--opening", action="store_true", help="check both senses of bending and fixed volumes"
    )
    a = p.parse_args()
    batch(
        a.cache,
        a.case,
        a.read_only,
        integer=a.integer,
        pending=a.pending,
        locked=a.locked,
        one=a.one,
        opening=a.opening,
    )
