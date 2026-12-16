"""Double-precision, element-by-element CPU check of individual full-size cases.

The CUDA implementation gathers neighbouring element blocks into each nodal row.
This solver multiplies full element vectors and scatters forces by slab. Colouring
by even/odd z ensures disjoint writes. PCG works with one right-hand side at a time.
"""

import argparse
import os
import time
from pathlib import Path

for lib in ("OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "OMP_NUM_THREADS"):
    os.environ[lib] = "1"

import numpy as np
from numba import get_num_threads, njit, prange, set_num_threads

import hex8 as h
from criterion import measures
from opening import evaluate
from voxelize import get

STEP = (0.4, 0.4, 0.2)


@njit(cache=True, parallel=True)
def apply(u, scale, ke, offsets):
    nz, ny, nx = scale.shape
    sx = nx + 1
    sy = (ny + 1) * sx
    out = np.zeros_like(u)
    for color in range(2):
        for iz in prange((nz + 1 - color) // 2):
            z = 2 * iz + color
            v = np.empty((24, ny * nx))
            for a in range(8):
                for d in range(3):
                    for y in range(ny):
                        j = offsets[a] + y * sx + z * sy
                        for x in range(nx):
                            v[3 * a + d, y * nx + x] = u[d, j + x]
            f = ke @ v
            for a in range(8):
                for d in range(3):
                    for y in range(ny):
                        j = offsets[a] + y * sx + z * sy
                        for x in range(nx):
                            out[d, j + x] += scale[z, y, x] * f[3 * a + d, y * nx + x]
    return out


def setup(rho, step):
    scale = h.material(rho)
    nz, ny, nx = scale.shape
    sx = nx + 1
    sy = (ny + 1) * sx
    offsets = np.array([(a & 1) + ((a >> 1) & 1) * sx + ((a >> 2) & 1) * sy for a in range(8)])
    ke = h.element(step)
    diagonal = np.zeros((3, nz + 1, ny + 1, nx + 1))
    for a in range(8):
        x, y, z = [int(bool(a & v)) for v in (1, 2, 4)]
        block = np.diag(ke)[3 * a : 3 * a + 3]
        diagonal[:, z : z + nz, y : y + ny, x : x + nx] += scale[None] * block[:, None, None, None]
    inv = 1 / diagonal
    inv[:, :, :, [0, -1]] = 0
    return (scale, ke, offsets), inv.reshape(3, -1)


@njit(cache=True, parallel=True)
def update(x, r, p, ap, inv, alpha):
    gamma = 0.0
    norm2 = 0.0
    for j in prange(r.shape[1]):
        for c in range(3):
            x[c, j] += alpha * p[c, j]
            value = r[c, j] - alpha * ap[c, j]
            r[c, j] = value
            norm2 += value * value
            gamma += value * value * inv[c, j]
    return gamma, norm2


@njit(cache=True, parallel=True)
def change(p, r, inv, beta):
    for j in prange(r.shape[1]):
        for c in range(3):
            p[c, j] = beta * p[c, j] + inv[c, j] * r[c, j]


def solve(rho, step=STEP, tolerance=2e-6, limit=65536):
    operator, inv = setup(rho, step)
    u = h.prescribed(rho.shape, step)
    forces = np.empty_like(u)
    free = inv[0] > 0
    iterations = []
    for m in range(2):
        v = u[m]
        it = 0
        while True:
            forces[m] = apply(v, *operator)
            r = -forces[m]
            ref = np.linalg.norm(r[:, ~free])
            r[:, ~free] = 0.0
            if np.linalg.norm(r) < tolerance * ref:
                break
            if it >= limit:
                raise ArithmeticError("Failed to reach the CPU target")
            p = inv * r
            gamma = p.ravel() @ r.ravel()
            for _ in range(min(limit - it, 4096)):
                ap = apply(p, *operator)
                ap[:, ~free] = 0.0
                denom = p.ravel() @ ap.ravel()
                if denom <= 0 or not np.isfinite(denom):
                    raise ArithmeticError("PCG lost positive definiteness")
                new, rr = update(v, r, p, ap, inv, gamma / denom)
                it += 1
                if rr <= (0.96 * tolerance * ref) ** 2:
                    break
                change(p, r, inv, new / gamma)
                gamma = new
        iterations.append(it)
    stiff, res, net, sym = h.generalized(h.prescribed(rho.shape, step), forces, rho.shape)
    mix, eff = h.pressure_modes(stiff)
    assert res.max() < tolerance
    return (
        u,
        forces,
        mix,
        dict(
            ax=float(eff[0]),
            bend=float(eff[1]),
            iterations_a=iterations[0],
            iterations_b=iterations[1],
            residual=float(res.max()),
            end_imbalance=float(net.max()),
            symmetry=float(sym),
        ),
    )


def trial(rho, step=STEP, tolerance=2e-6):
    u, _, mix, result = solve(rho, step, tolerance)
    result.update(measures(u, mix, rho, step))
    result.update(evaluate(u, mix, rho, step))
    return result


def tiny_check():
    from verify_hex import test_body

    rho, step = test_body()
    u, f = h.solve_cpu(rho, step)
    test, g, _, record = solve(rho, step, tolerance=1.0e-10)
    err = np.linalg.norm(u - test) / np.linalg.norm(u)
    ferr = np.linalg.norm(f - g) / np.linalg.norm(f)
    assert max(err, ferr) < 1e-7
    print("tiny direct vs CPU PCG", err, ferr, record, flush=True)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--threads", type=int, default=min(4, get_num_threads()))
    p.add_argument("--cache", type=Path, help="parent of voxel/ for the requested case")
    p.add_argument("--case", action="append", help="case name, e.g. thin_w6_d100_concentric_r1")
    p.add_argument("--tolerance", type=float, default=2e-6)
    a = p.parse_args()
    if bool(a.cache) != bool(a.case):
        p.error("Supply both --cache and --case, or neither")
    set_num_threads(a.threads)
    if not a.case:
        tiny_check()
    for case in a.case or []:
        if Path(case).name != case:
            p.error("Invalid case")
        rho, rec = get(a.cache, case)
        start = time.perf_counter()
        stats = trial(rho, tolerance=a.tolerance)
        print(
            case,
            rec["encoded_sha256"],
            stats,
            round(time.perf_counter() - start, 2),
            "s",
            flush=True,
        )


if __name__ == "__main__":
    main()
