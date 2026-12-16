"""Opening-sensitive statistics. Reverse the moment to put each face into tension."""

import hashlib
import json
import math
from pathlib import Path

import numpy as np
from numba import njit

from hex8 import NU

FP = hashlib.sha256(Path(__file__).read_text("utf-8-sig").encode()).hexdigest()
AXES = ("x", "top", "base")
RULES = ("p99", "p999", "ptail", "z99", "z999", "ztail")


@njit(cache=True, nogil=True)
def stress_field(u, mix, shape, step, nu, crop):
    """Centroid Cauchy stress of the polymer (E=1), before multiplying by fill fraction."""
    nz, ny, nx = shape
    hx, hy, hz = step
    sx = nx + 1
    sxy = sx * (ny + 1)
    mu = 1 / (2 * (1 + nu))
    lam = nu / ((1 + nu) * (1 - 2 * nu))
    nums = np.empty((2, 6, nz, ny, nx - 2 * crop))
    strain = np.zeros((2, 6))
    for z in range(nz):
        for y in range(ny):
            for x in range(crop, nx - crop):
                root = x + y * sx + z * sxy
                for load in range(2):
                    for j in range(6):
                        strain[load, j] = 0
                    for i in range(8):
                        a, b, c = i & 1, (i >> 1) & 1, (i >> 2) & 1
                        node = root + a + b * sx + c * sxy
                        dx, dy, dz = (
                            (2 * a - 1) / (4 * hx),
                            (2 * b - 1) / (4 * hy),
                            (2 * c - 1) / (4 * hz),
                        )
                        vx, vy, vz = u[load, 0, node], u[load, 1, node], u[load, 2, node]
                        strain[load, 0] += dx * vx
                        strain[load, 1] += dy * vy
                        strain[load, 2] += dz * vz
                        strain[load, 3] += dy * vx + dx * vy
                        strain[load, 4] += dz * vx + dx * vz
                        strain[load, 5] += dz * vy + dy * vz
                for mode in range(2):
                    e0 = mix[mode, 0] * strain[0, 0] + mix[mode, 1] * strain[1, 0]
                    e1 = mix[mode, 0] * strain[0, 1] + mix[mode, 1] * strain[1, 1]
                    e2 = mix[mode, 0] * strain[0, 2] + mix[mode, 1] * strain[1, 2]
                    q = lam * (e0 + e1 + e2)
                    xx, yy, zz = q + 2 * mu * e0, q + 2 * mu * e1, q + 2 * mu * e2
                    xy = mu * (mix[mode, 0] * strain[0, 3] + mix[mode, 1] * strain[1, 3])
                    xz = mu * (mix[mode, 0] * strain[0, 4] + mix[mode, 1] * strain[1, 4])
                    yz = mu * (mix[mode, 0] * strain[0, 5] + mix[mode, 1] * strain[1, 5])
                    nums[mode, 0, z, y, x - crop] = xx
                    nums[mode, 1, z, y, x - crop] = yy
                    nums[mode, 2, z, y, x - crop] = zz
                    nums[mode, 3, z, y, x - crop] = xy
                    nums[mode, 4, z, y, x - crop] = xz
                    nums[mode, 5, z, y, x - crop] = yz
    return nums


@njit(cache=True, nogil=True)
def damage_components(stress, sign, ratio):
    """Tensile part of largest principal stress, layer/interface proxy, z opening, z shear."""
    n = stress.shape[1]
    out = np.empty((4, n))
    for i in range(n):
        xx, yy, zz = sign * stress[0, i], sign * stress[1, i], sign * stress[2, i]
        xy, xz, yz = sign * stress[3, i], sign * stress[4, i], sign * stress[5, i]
        mean = (xx + yy + zz) / 3
        a, b, c = xx - mean, yy - mean, zz - mean
        rad = math.sqrt((a * a + b * b + c * c + 2 * (xy * xy + xz * xz + yz * yz)) / 6)
        top = mean
        if rad > 1e-15:
            det = a * b * c + 2 * xy * yz * xz - a * yz * yz - b * xz * xz - c * xy * xy
            theta = math.acos(max(-1.0, min(1.0, det / (2 * rad**3)))) / 3
            top = mean + 2 * rad * math.cos(theta)
        zp = max(zz, 0.0)
        sh2 = xz * xz + yz * yz
        layer = ratio * math.sqrt(zp * zp + 3 * sh2)
        out[0, i] = max(0.0, top)
        out[1, i] = max(out[0, i], layer)
        out[2, i] = zp
        out[3, i] = math.sqrt(sh2)
    return out


def upper(values, weights, size):
    """Two weighted quantiles and the mean over exactly size mm^3 at the upper tail."""
    i = np.argsort(values)
    v = values[i]
    w = weights[i]
    total = np.cumsum(w, dtype=float)
    q, r = v[np.searchsorted(total, total[-1] * np.array([0.99, 0.999]))]
    assert size > 0 and total[-1] >= size
    j = int(np.searchsorted(total, total[-1] - size, side="right"))
    portion = total[j] - (total[-1] - size)
    average = (portion * v[j] + np.dot(v[j + 1 :], w[j + 1 :])) / size
    return float(q), float(r), float(average)


def evaluate(u, mix, rho, step, nu=NU, ratio=51 / 35, tail=1.0):
    crop = round(rho.shape[2] / 6)
    field = stress_field(np.ascontiguousarray(u), mix, rho.shape, tuple(step), nu, crop)
    vol = np.clip(rho[:, :, crop : rho.shape[2] - crop], 0, 1).ravel() * np.prod(step)
    ix = np.flatnonzero(vol)
    w = vol[ix]
    out = {}
    for j, m in enumerate(AXES):
        stress = field[int(j > 0)].reshape(6, -1)
        signed = damage_components(stress, -1.0 if j == 2 else 1.0, ratio)
        values = (*upper(signed[0, ix], w, tail), *upper(signed[1, ix], w, tail))
        for z, value in zip(RULES, values):
            out[m + "_" + z] = value
        out[m + "_zopen999"] = upper(signed[2, ix], w, tail)[1]
        out[m + "_zshear999"] = upper(signed[3, ix], w, tail)[1]
        out[m + "_peak"] = float(signed[0, ix].max())
    return out


def lookup(folder, case, base):
    file = folder / (case + ".json")
    if base is None or not file.exists():
        return None
    row = json.loads(file.read_text("utf8"))
    if row.get("opening_model") != FP or any(
        row.get(k) != base[k] for k in ("model", "encoded_sha256", "case", "ax", "bend")
    ):
        return None
    return row


def save(folder, base, u, mix, rho, step):
    info = evaluate(u, mix, rho, step)
    for d, m in (("x", "a"), ("top", "b")):
        np.testing.assert_allclose(info[d + "_p99"], base[m + "_principal"], rtol=1e-7, atol=1e-9)
    rec = dict(
        case=base["case"],
        shape=base["shape"],
        model=base["model"],
        encoded_sha256=base["encoded_sha256"],
        opening_model=FP,
        ax=base["ax"],
        bend=base["bend"],
        **info,
    )
    tmp = folder / (base["case"] + ".part")
    tmp.write_text(json.dumps(rec, allow_nan=False), encoding="utf8")
    tmp.replace(tmp.with_suffix(".json"))
    return rec
