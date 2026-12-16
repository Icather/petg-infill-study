"""Irregular coupons. The two L-arm end motions use independently checked guided edges."""

import argparse
import json
import time
from functools import lru_cache
from pathlib import Path

import cupy as cp
import numpy as np
from scipy.sparse.linalg import spsolve

import hex8 as h
from build import read
from coupons import MAIN, extract, grid, solid
from dense_cases import DATA
from directional import Directional
from elastic import Elastic
from opening import RULES, damage_components, stress_field, upper
from paths import writecsv
from slice_cases import ROOT, sha
from study import setting
from texture import WEAK, fabric, transverse
from voxelize import voxel

FP = sha(
    b"".join(
        Path(__file__).with_name(p).read_text("utf-8-sig").encode()
        for p in (
            "coupon_response.py",
            "coupons.py",
            "elastic.cu",
            "elastic.py",
            "directional.py",
            "opening.py",
            "reinforce.cu",
            "hex8.py",
            "texture.py",
            "voxelize.py",
        )
    )
)
TOL = 2.0e-5
EXTRA = {"fine": (0.2, False), "oriented": (0.4, True)}
VARIANTS = {"regular": (0.4, False), **EXTRA}


def arm_bc(shape, step):
    # End nodes on the two 14 mm wide faces. No condition on any other face.
    n = np.array(shape) + 1
    nz, ny, nx = n
    ids = np.arange(n.prod())
    x = ids % nx
    y = ids // nx % ny
    fixed = (y == ny - 1) & (x * step[0] <= 14 + 1e-10)
    guide = (x == nx - 1) & (y * step[1] <= 14 + 1e-10)
    assert not (fixed & guide).any() and guide.sum() == fixed.sum() and guide.any()
    field = np.zeros((2, 3, ids.size))
    field[0, 1, guide] = -1.0
    field[1, 2, guide] = 1.0
    return np.flatnonzero(fixed | guide), field


class Guided:
    def __init__(self, shape, step):
        super().__init__(shape, step)
        ends, field = arm_bc(shape, step)
        self.ends = cp.asarray(ends, dtype=cp.int32)
        self.umat = cp.asarray(field)
        self.endu = self.umat[:, :, self.ends].reshape(2, -1)

    def apply(self, u, out=None, free=True):
        out = super().apply(u, out, False)
        if free:
            out[:, :, self.ends] = 0.0
        return out


class Arm(Guided, Elastic):
    pass


class OrientedArm(Guided, Directional):
    pass


def check_arm():
    dims = (3, 9, 9)
    step = (4.0, 4.0, 2.0)
    ends, u = arm_bc(dims, step)
    rho = np.zeros(dims)
    rho[:, :4, :] = 0.9
    rho[:, :, :4] = 0.87
    rho[1:3, :2, 5] = 0.1
    mat = h.assemble_sparse(h.material(rho), step)
    prescribed = u.transpose(2, 1, 0).copy().reshape(-1, 2)
    free = ~np.isin(np.arange(mat.shape[0]) // 3, ends)
    rhs = -(mat @ prescribed)
    prescribed[free] = spsolve(mat[free][:, free].tocsc(), rhs[free])
    result = mat @ prescribed
    model = Arm(dims, step)
    v, _, info = model.solve(rho, tol=1e-9)
    gpu = model.apply(v, free=False).get().transpose(2, 1, 0).reshape(-1, 2)
    du = float(
        np.linalg.norm(v.get().transpose(2, 1, 0).reshape(-1, 2) - prescribed)
        / np.linalg.norm(prescribed)
    )
    df = float(np.linalg.norm(gpu - result) / np.linalg.norm(result))
    assert max(du, df) < 1e-6
    print("elbow direct errors", du, df, flush=True)
    return dict(
        elements=int(np.prod(dims)),
        displacement_relative=du,
        forces_relative=df,
        res_a=info["residual_axial"],
        res_b=info["residual_bending"],
    )


@lru_cache(maxsize=3)
def box(shape, step, arm, oriented):
    cls = (OrientedArm if arm else Directional) if oriented else (Arm if arm else Elastic)
    return cls(shape, step)


def correct(stress, mom):
    """Replace constant E0 with the same effective tensor as the direction solver."""
    A, B, C, D, F = mom
    xx, yy, zz, xy, xz, yz = stress
    b = transverse()
    ex = xx - h.NU * (yy + zz)
    ey = yy - h.NU * (xx + zz)
    g = 2 * (1 + h.NU) * xy
    stress *= b
    xx += (1 - b) * (A * ex + C * ey + B * g)
    yy += (1 - b) * (C * ex + F * ey + D * g)
    xy += (1 - b) * (B * ex + D * ey + C * g)
    weak2 = np.maximum(
        0, F * xx**2 + A * yy**2 + 2 * C * (xx * yy + 2 * xy * xy) - 4 * xy * (D * xx + B * yy)
    )
    return weak2


def evaluate(u, mix, geometry, step, rho, mom=None):
    nz, ny, nx = rho.shape
    arm = geometry == "elbow"
    crop = 0 if arm else round(nx / 6)
    stress = stress_field(np.ascontiguousarray(u), mix, rho.shape, step, h.NU, crop)
    vol = np.clip(rho[:, :, crop : nx - crop], 0, 1) * np.prod(step)
    if arm:
        assert abs(4 / step[0] - round(4 / step[0])) < 1e-6
        vol[:, :, -round(4 / step[0]) :] = 0.0
        vol[:, -round(4 / step[1]) :, :] = 0.0
    ix = np.flatnonzero(vol)
    weights = vol.ravel()[ix]
    if mom is not None:
        moments = mom[:, :, :, crop : nx - crop].reshape(5, -1)[:, ix]
    summary = {}
    modes = (("open", "close"), ("up", "down")) if arm else (("x",), ("top", "base"))
    for i, labels in enumerate(modes):
        t = stress[i].reshape(6, -1)[:, ix].copy()
        weak2 = correct(t, moments) if mom is not None else 0.0
        xx, yy, zz, xy, xz, yz = t
        vm2 = 0.5 * ((xx - yy) ** 2 + (xx - zz) ** 2 + (yy - zz) ** 2) + 3 * (xy**2 + xz**2 + yz**2)
        v = h.percentiles(np.sqrt(vm2), weights, (0.99,))[0]
        penalty = h.percentiles(np.sqrt(vm2 + (WEAK**2 - 1) * weak2), weights, (0.99,))[0]
        for j, m in enumerate(labels):
            a = damage_components(t, 1.0 if j == 0 else -1.0, 51 / 35)
            vals = (*upper(a[0], weights, 1.0), *upper(a[1], weights, 1.0))
            summary[m] = {"component": i, "vm": v, "across": penalty, **dict(zip(RULES, vals))}
    return summary


def respond(geometry, rho, step, mom=None):
    arm = geometry == "elbow"
    model = box(rho.shape, tuple(step), arm, mom is not None)
    if mom is not None:
        model.texture = mom
    u, mix, info = model.solve(rho, tol=TOL, limit=65536)
    if mom is not None:
        del model.texture
    assert max(info["residual_axial"], info["residual_bending"]) < TOL, info
    if arm:
        # Forces at the guided end. Both displacement vectors are imposed separately.
        _, kk, _, _, _ = model.solution_info(u)
        K = np.diag(kk)
        mix = np.eye(2)
    else:
        K = (info["ax"], info["bend"])
    scores = evaluate(u.get(), mix, geometry, step, rho, mom)
    result = []
    for mode, stats in scores.items():
        ix = stats.pop("component")
        result.append(
            dict(
                mode=mode,
                stiffness=float(K[ix]),
                **stats,
                iterations=info["iterations"],
                residual=info[("residual_axial", "residual_bending")[ix]],
                imbalance=info["end_imbalance"],
                symmetry=info["symmetry"],
            )
        )
    return result


def one(root, kind, height, variant, rec=None):
    xy, orient = VARIANTS[variant]
    assert not (orient and rec is None)
    base = rec is None
    name = f"solid_{kind}{height}" if base else rec["case"]
    header = dict(
        case=name,
        geometry=kind,
        height=height,
        variant=variant,
        paths_sha256="ideal" if base else rec["paths_sha256"],
        model=FP,
    )
    cache = root / "coupon_results" / (name + "_" + variant + ".json")
    if cache.exists():
        records = json.loads(cache.read_text())
        if all(records[0].get(k) == v for k, v in header.items()):
            return records
    shape, step = grid(kind, height, xy)
    if base:
        rho = solid(kind, height, xy)
        mom = None
    else:
        lines = extract(root / "coupons", rec)[0]
        q, meta = voxel(
            lines, length=shape[2] * step[0], width=shape[1] * step[1], height=height, px=xy, py=xy
        )
        assert tuple(q.shape) == shape
        rho = q.astype(float) / 16000
        mom = fabric(lines, rho, step) if orient else None
    header.update(
        encoded_sha256=sha(np.rint(rho * 16000).astype("<u2").tobytes()),
        occupancy=float(np.minimum(1, rho).mean()),
    )
    result = [dict(**header, **r) for r in respond(kind, rho, step, mom)]
    tmp = cache.with_suffix(".tmp")
    tmp.write_text(json.dumps(result, allow_nan=False), encoding="utf8")
    tmp.replace(cache)
    return result


def run(root, early=False, limit=0):
    if root.is_relative_to(ROOT):
        raise ValueError("Use an external cache")
    (root / "coupon_results").mkdir(parents=True, exist_ok=True)
    samples = read(root / "coupons_preview.csv" if early else DATA / "coupons.csv")
    t0 = time.monotonic()
    control = check_arm()
    if limit:
        samples = samples[:limit]
    out = []
    for variant in VARIANTS:
        for kind in ("hole", "waist", "slot", "elbow"):
            for height in (6, 12):
                subset = [
                    r for r in samples if r["geometry"] == kind and int(r["height"]) == height
                ]
                if not subset:
                    continue
                if variant != "oriented":
                    out.extend(one(root, kind, height, variant))
                for rec in subset:
                    w, d, p = setting(rec)
                    if variant in EXTRA and not (d == 100 and w == 6 and p in MAIN):
                        continue
                    out.extend(one(root, kind, height, variant, rec))
                print(
                    variant,
                    kind,
                    height,
                    len(out),
                    "seconds",
                    round(time.monotonic() - t0, 2),
                    flush=True,
                )
                box.cache_clear()
                cp.get_default_memory_pool().free_all_blocks()
    trial = early or bool(limit)
    if not trial:
        writecsv(DATA / "arm_check.csv", [control])
    writecsv(root / "coupon_output_preview.csv" if trial else DATA / "coupon_response.csv", out)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--cache", type=Path, required=True)
    p.add_argument("--early", action="store_true")
    p.add_argument("--limit", type=int, default=0)
    args = p.parse_args()
    run(args.cache.resolve(), args.early, args.limit)
