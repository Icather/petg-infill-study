"""Exploratory transverse probes of existing beam coupons. Does not enter optimisation."""

import argparse
import hashlib
import json
import time
from pathlib import Path

import numpy as np

from all_patterns import LABELS
from build import read
from criterion import measures
from dense_cases import DATA, OUT
from paths import writecsv
from rank import tag
from slice_cases import key
from study import CONTROL, HILBERT, setting
from voxelize import get

DIRECTIONS = {
    "X": ((0, 1, 2), (0.4, 0.4, 0.2)),
    "Y": ((0, 2, 1), (0.4, 0.4, 0.2)),
    "Z": ((2, 1, 0), (0.2, 0.4, 0.4)),
}
SHAPES = {"beam": (60, 60, 120), "thin": (30, 60, 120)}
FP = hashlib.sha256(Path(__file__).read_text("utf-8-sig").encode()).hexdigest()
TOL = 2e-5


def specimens(early=False):
    k = [None, HILBERT, (6, 100, "concentric"), (1, 100, "hilbertcurve"), *CONTROL[:3]]
    k.extend((w, 100, p) for w in range(1, 9) for p in ("concentric", "hilbertcurve", "zig-zag"))
    k.extend((6, d, p) for d in (25, 50, 75, 99) for p in LABELS)
    if not early:
        for f in ("five_levels", "alternatives", "guarded", "resistant"):
            for r in read(f"results/v2/{f}.csv"):
                if r["status"] == "eligible":
                    k.append(setting(r))
    return list(dict.fromkeys(k))


def run(root, early=False):
    from simulate import MODEL_HASH, Elastic

    if root.is_relative_to(DATA.parents[1]):
        raise ValueError("Use an external cache")
    folder = root / "probes"
    folder.mkdir(exist_ok=True, parents=True)
    target = specimens(early)
    start = time.monotonic()
    output = []
    for sh, dims in SHAPES.items():
        for axis, (transpose, step) in DIRECTIONS.items():
            shape = tuple(dims[j] for j in transpose)
            lengths = np.multiply(dims, (0.2, 0.4, 0.4))
            assert np.allclose(np.multiply(shape, step[::-1]), lengths[list(transpose)])
            model = Elastic(shape, step)
            for spec in target:
                name = key((sh, *spec, 1)) if spec else "ideal_" + sh
                path = folder / (name + "_" + axis + ".json")
                if spec is None:
                    rho = np.ones(shape)
                    digest = hashlib.sha256((rho * 16000).astype("<u2").tobytes()).hexdigest()
                else:
                    r, meta = get(root / "one" if spec[0] == 1 else root, name)
                    rho = np.ascontiguousarray(r.transpose(transpose))
                    digest = meta["encoded_sha256"]
                expected = dict(
                    case=name,
                    shape=sh,
                    setting=tag(spec) if spec else "solid",
                    axis=axis,
                    encoded_sha256=digest,
                    solver=MODEL_HASH,
                    probe=FP,
                )
                rec = json.loads(path.read_text("utf8")) if path.is_file() else {}
                if any(rec.get(k) != v for k, v in expected.items()):
                    u, mix, info = model.solve(rho, tol=TOL, limit=65536)
                    assert max(info["residual_axial"], info["residual_bending"]) < TOL
                    stats = measures(u.get(), np.eye(2), rho, step)
                    # Recover the uncondensed element K11 from the reported Schur complement.
                    raw = info["ax"] - info["cross"] * float(mix[0, 1])
                    rec = dict(
                        **expected,
                        K=raw,
                        vm=stats["a_q99"],
                        p=stats["a_principal"],
                        material=stats["material"],
                        residual=info["residual_axial"],
                        iterations=info["iterations"],
                    )
                    tmp = path.with_suffix(".tmp")
                    tmp.write_text(json.dumps(rec, allow_nan=False), encoding="utf8")
                    tmp.replace(path)
                output.append(rec)
                if len(output) % 25 == 0:
                    print(
                        len(output),
                        6 * len(target),
                        sh,
                        axis,
                        round(time.monotonic() - start, 2),
                        flush=True,
                    )
            del model
    writecsv(root / "probe_preview.csv" if early else DATA / "probes.csv", output)


def compare(rows, early=False):
    data = {(r["setting"], r["shape"], r["axis"]): r for r in rows}
    assert len(data) == len(rows) == 6 * len(specimens(early))
    base = {}
    for sh, dims in SHAPES.items():
        for axis in DIRECTIONS:
            a = data["solid", sh, axis]
            assert abs(float(a["K"]) / (np.prod(dims) * 0.4 * 0.4 * 0.2) - 1) < 1e-8
            assert max(abs(float(a[k]) - 1) for k in ("p", "vm")) < 1e-8
            base[sh, axis] = a
    out = []
    for spec in specimens(early):
        if spec is None:
            continue
        name = tag(spec)
        record = dict(setting=name, walls=spec[0], density=spec[1], pattern=spec[2])
        for sh in SHAPES:
            for axis in DIRECTIONS:
                a = data[name, sh, axis]
                h = data[tag(HILBERT), sh, axis]
                b = base[sh, axis]
                assert float(a["residual"]) < TOL and a["probe"] == FP
                prefix = sh + "_" + axis + "_"
                record[prefix + "K"] = float(a["K"]) / float(b["K"])
                record[prefix + "S"] = record[prefix + "K"] * float(b["vm"]) / float(a["vm"])
                record[prefix + "P"] = record[prefix + "K"] * float(b["p"]) / float(a["p"])
                record[prefix + "P_over_H"] = (
                    float(a["K"]) / float(h["K"]) * float(h["p"]) / float(a["p"])
                )
        out.append(record)
    return out


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--cache", type=Path)
    p.add_argument("--early", action="store_true")
    a = p.parse_args()
    if a.early and not a.cache:
        p.error("early calculation requires --cache")
    if a.cache:
        run(a.cache.resolve(), a.early)
    if not a.early:
        rows = compare(read("data/v2/probes.csv"))
        writecsv(OUT / "probes.csv", rows)
        print(len(rows), "uniaxial settings")
