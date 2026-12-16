"""Full-integration energy per extrusion role and matched-force stress maps."""

import argparse
import gzip
import hashlib
import json
import time
from pathlib import Path

import cupy as cp
import numpy as np

from build import read
from dense_cases import DATA, SHAPES
from elastic import Elastic
from hex8 import FLOOR, NU, percentiles
from opening import damage_components, stress_field
from paths import writecsv
from roles import NAMES, by_feature, labeled
from simulate import CELLS, MODEL_HASH, STEP
from slice_cases import key, profile, run, sha
from slit_run import ORDER, PATTERNS
from study import setting
from voxelize import get

FP = hashlib.sha256(
    (
        MODEL_HASH
        + "".join(
            Path(__file__).with_name(a).read_text("utf-8-sig")
            for a in ("roles_run.py", "roles.py", "opening.py", "texture.py")
        )
    ).encode()
).hexdigest()
MAPS = (
    (1, 100, "hilbertcurve"),
    (6, 100, "hilbertcurve"),
    (6, 100, "concentric"),
    (6, 100, "zig-zag"),
    (6, 25, "hilbertcurve"),
    (6, 25, "grid"),
    (6, 25, "triangles"),
)


def share(box, u, mix, part, result):
    """Compute u'K_role u by applying the full-integrated stiffness restricted to each role."""
    v = cp.ascontiguousarray((cp.asarray(mix) @ u.reshape(2, -1)).reshape(u.shape))
    scale = box.w64
    energy = []
    for subset in [*((1 - FLOOR) * part), np.ones_like(part[0]) * FLOOR]:
        box.w64 = cp.pad(cp.asarray(subset, dtype=cp.float64), 1)
        f = box.apply(v, free=False)
        energy.append(cp.sum(v * f, axis=(1, 2)).get())
    box.w64 = scale
    energy = np.array(energy)
    factor = energy.sum(axis=0) / np.array([result["ax"], result["bend"]])
    assert np.max(abs(factor - 1)) < 1e-5, factor
    return energy / energy.sum(axis=0), factor


def index(path, root, exe, job):
    name = key(job)
    for folder in (path, root, root / "reslice"):
        if (folder / (name + ".gz")).exists():
            break
    else:
        folder = root / "reslice"
        folder.mkdir(exist_ok=True, parents=True)
        run(exe, folder, profile(exe), job)
    meta = json.loads((folder / (name + ".json")).read_text("utf8"))
    with gzip.open(folder / (name + ".gz")) as f:
        raw = f.read()
    assert sha(raw) == meta["gcode_sha256"]
    return labeled(raw)


def decompose(job, paths, tags, rho, box, baseline, plot):
    part, moment = by_feature(paths, tags, rho, STEP)
    del paths, tags
    u, mix, info = box.solve(rho, tol=2e-6, limit=65536)
    assert max(info["residual_axial"], info["residual_bending"]) < 2e-6
    fractions, err = share(box, u, mix, part, info)
    stress = stress_field(u.get(), mix, rho.shape, STEP, NU, 20)
    nd = stress.shape[2:]
    seconds = []
    details = []
    section_slot = slice(20, -20)
    for m, case in enumerate(("x", "top", "base")):
        j = int(m > 0)
        sign = 1 if m < 2 else -1
        component = "ax" if j == 0 else "bend"
        ratio = info[component] / baseline[component]
        ss = stress[j].reshape(6, -1) * sign / ratio
        principal, _, z_open, shear = damage_components(ss, 1.0, 51 / 35)
        profile = np.minimum(1, rho[:, :, section_slot]).ravel()
        if m == 0 and plot:
            # Cell-centred slice at z=+0.1 mm, plus transverse plane at x=+0.2 mm.
            for name, t in (("fraction", profile), ("sigma1", principal), ("sigma_x", ss[0])):
                full = t.reshape(nd)
                for section, array in [("xy", full[nd[0] // 2]), ("yz", full[:, :, nd[2] // 2])]:
                    for row, data in enumerate(array):
                        details.append(
                            dict(
                                case=key(job),
                                variable=name,
                                plane=section,
                                row=row,
                                **{f"v{k}": round(float(a), 6) for k, a in enumerate(data)},
                            )
                        )
        total = profile.sum()
        for i, role in enumerate(NAMES):
            mass = part[i, :, :, section_slot].ravel()
            if mass.sum() < 1e-9:
                continue
            weight = part[i].sum() / part.sum()
            ca2, casa = moment[i, :, :, :, section_slot].reshape(2, -1)
            along = ca2 * ss[0] + (1 - ca2) * ss[1] + 2 * casa * ss[3]
            across = (1 - ca2) * ss[0] + ca2 * ss[1] - 2 * casa * ss[3]
            record = dict(
                case=key(job),
                shape=job[0],
                walls=job[1],
                density=job[2],
                pattern=job[3],
                mode=case,
                role=role,
                fp=FP,
                preclip_direction_cos2_mean=float(np.average(ca2, weights=mass)),
                material_share=weight,
                energy_share=fractions[i, j],
                energy_per_volume_rel=fractions[i, j] / weight,
                ghost_share=fractions[3, j],
                energy_relative_error=abs(err[j] - 1),
                active_volume_share=mass.sum() / total,
                stiffness=ratio,
                residual=info["residual_axial" if j == 0 else "residual_bending"],
            )
            for a, x in (
                ("sigma1", principal),
                ("along", np.maximum(0, along)),
                ("across", np.maximum(0, across)),
                ("z_open", z_open),
                ("z_shear", shear),
            ):
                value = percentiles(x, mass, (0.99,))[0]
                record[a + "_q99"] = float(value)
            seconds.append(record)
    return seconds, details


def main(root, path, exe, early=False):
    start = time.monotonic()
    jobs = [(w, 100, p) for p in PATTERNS for w in ORDER]
    jobs.extend(
        (w, d, p)
        for p in ("grid", "hilbertcurve", "triangles", "concentric")
        for w in (1, 6)
        for d in (25, 50)
        if w == 6 or not early
    )
    if not early:
        for name in ("five_levels", "guarded", "resistant", "alternatives"):
            for r in read("results/v2/" + name + ".csv"):
                if r["status"] == "eligible" and setting(r) not in jobs:
                    jobs.append(setting(r))
    dest = root / "roles"
    dest.mkdir(exist_ok=True, parents=True)
    summary = []
    maps = []
    for sh in SHAPES:
        solver = Elastic(CELLS[sh])
        base = solver.solve(np.ones(CELLS[sh]), tol=2e-6, limit=32768)[2]
        for k in jobs:
            job = (sh, *k, 1)
            name = key(job)
            rho, rec = get(root / "one" if k[0] == 1 else root, name)
            out = dest / (name + ".json")
            if out.exists():
                item = json.loads(out.read_text("utf8"))
                if item["fp"] == FP and item["paths"] == rec["paths_sha256"]:
                    summary.extend(item["stats"])
                    maps.extend(item["maps"])
                    continue
            paths, kinds = index(path, root, exe, job)
            digest = sha(paths.astype("<f8").tobytes())
            assert digest == rec["paths_sha256"]
            details, values = decompose(job, paths, kinds, rho, solver, base, k in MAPS)
            del paths, kinds, rho
            tmp = out.with_suffix(".part")
            tmp.write_text(
                json.dumps(dict(fp=FP, paths=digest, stats=details, maps=values), allow_nan=False),
                encoding="utf8",
            )
            tmp.replace(out)
            summary.extend(details)
            maps.extend(values)
            print(name, len(summary), len(maps), round(time.monotonic() - start, 1), flush=True)
    writecsv(root / "roles_preview.csv" if early else DATA / "roles.csv", summary)
    writecsv(root / "fields_preview.csv" if early else DATA / "fields.csv", maps)
    print("Done", len(summary), len(maps), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    for field in ("cache", "original", "exe"):
        parser.add_argument("--" + field, required=True, type=Path)
    parser.add_argument("--early", action="store_true")
    a = parser.parse_args()
    main(a.cache.resolve(), a.original.resolve(), a.exe.resolve(), a.early)
