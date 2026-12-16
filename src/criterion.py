"""Postprocess node displacements. Local indicators are dimensionless; no fracture law."""

import math

import numpy as np
from numba import njit

from hex8 import NU, percentiles


@njit(cache=True, nogil=True)
def samples(u, mix, shape, step, nu, crop, ratio):
    """Centroid Cauchy stress of the polymer (E=1), before multiplying by fill fraction."""
    nz, ny, nx = shape
    hx, hy, hz = step
    sx = nx + 1
    sxy = sx * (ny + 1)
    mu = 1 / (2 * (1 + nu))
    lam = nu / ((1 + nu) * (1 - 2 * nu))
    nums = np.empty((2, 3, nz, ny, nx - 2 * crop))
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
                    vm2 = 0.5 * ((xx - yy) ** 2 + (yy - zz) ** 2 + (zz - xx) ** 2) + 3 * (
                        xy * xy + xz * xz + yz * yz
                    )
                    nums[mode, 0, z, y, x - crop] = math.sqrt(vm2)
                    nums[mode, 1, z, y, x - crop] = math.sqrt(
                        vm2 + (ratio**2 - 1) * zz**2 + 3 * (ratio - 1) * (xz * xz + yz * yz)
                    )
                    # Largest eigenvalue of a real symmetric 3x3 tensor.
                    mean = (xx + yy + zz) / 3
                    p = math.sqrt(vm2) / 3
                    if p > 1e-15:
                        a0, b0, c0 = xx - mean, yy - mean, zz - mean
                        det = (
                            a0 * b0 * c0
                            + 2 * xy * yz * xz
                            - a0 * yz * yz
                            - b0 * xz * xz
                            - c0 * xy * xy
                        )
                        r = max(-1.0, min(1.0, det / (2 * p**3)))
                        top = mean + 2 * p * math.cos(math.acos(r) / 3)
                    else:
                        top = mean
                    nums[mode, 2, z, y, x - crop] = max(0.0, top)
    return nums


def measures(u, mix, rho, step, nu=NU, crop=None):
    crop = round(rho.shape[2] / 6) if crop is None else crop
    assert 0 <= 2 * crop < rho.shape[2]
    stats = samples(np.ascontiguousarray(u), mix, rho.shape, tuple(step), nu, crop, 51 / 35)
    mask = slice(crop, rho.shape[2] - crop)
    weights = np.clip(rho[:, :, mask], 0, 1)
    mid = round(weights.shape[2] / 4)
    small = slice(mid, weights.shape[2] - mid)
    rec = {"material": float(np.minimum(1, rho).mean()), "interior": float(weights.mean())}
    for j, m in enumerate(("a", "b")):
        vm, layer, tension = stats[j]
        q95, q99, q999 = percentiles(vm, weights)
        rec.update(
            {
                m + "_q95": float(q95),
                m + "_q99": float(q99),
                m + "_q999": float(q999),
                m + "_peak": float(vm[weights > 0].max()),
                m + "_layer": float(percentiles(layer, weights, (0.99,))[0]),
                m + "_principal": float(percentiles(tension, weights, (0.99,))[0]),
                m + "_center": float(
                    percentiles(vm[:, :, small], weights[:, :, small], (0.99,))[0]
                ),
            }
        )
    return rec


def compare(rec, base):
    """Return normalized generalized stiffness and stress-limited load indices."""
    out = {}
    for key, m in (("ax", "a"), ("bend", "b")):
        out[m + "_stiffness"] = rec[key] / base[key]
        for crit in ("q95", "q99", "q999", "peak", "layer", "principal", "center"):
            k = m + "_" + crit
            out[k] = out[m + "_stiffness"] * base[k] / rec[k]
    return out
