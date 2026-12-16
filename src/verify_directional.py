"""Independent element integration and recovery test for the directional perturbation."""

import argparse
import itertools
import math

import numpy as np

import hex8 as h
from dense_cases import DATA
from paths import writecsv
from texture import WEAK, R, indicators, tensor


def explicit(rho, mom, step, u):
    """Aggregate forces via the stress tensor at every Gauss point, CPU only."""
    z, y, x = rho.shape
    sx = x + 1
    sxy = sx * (y + 1)
    off = np.array([(k & 1) + ((k >> 1) & 1) * sx + ((k >> 2) & 1) * sxy for k in range(8)])
    b = [
        h.strain_matrix(step, point)
        for point in itertools.product((-1 / math.sqrt(3), 1 / math.sqrt(3)), repeat=3)
    ]
    center = h.strain_matrix(step)
    f = np.zeros_like(u)
    metrics = np.zeros((2, 3, *rho.shape))
    for i, j, k in np.ndindex(rho.shape):
        ids = i * sxy + j * sx + k + off
        D = tensor(mom[:, i, j, k])
        local = u[:, :, ids].transpose(0, 2, 1).reshape(2, 24)
        force = (
            sum((local @ B.T) @ D @ B for B in b) * (np.prod(step) / 8) * h.material(rho[i, j, k])
        )
        f[:, :, ids] += force.reshape(2, 8, 3).transpose(0, 2, 1)
        stress = local @ center.T @ D
        vm = h.vm(stress)
        angle = 0.5 * np.arctan2(
            2 * (mom[1, i, j, k] + mom[3, i, j, k]), mom[0, i, j, k] - mom[4, i, j, k]
        )
        nx, ny = -math.sin(angle), math.cos(angle)
        perp = nx * nx * stress[:, 0] + ny * ny * stress[:, 1] + 2 * nx * ny * stress[:, 3]
        for m, r in enumerate((1.0, 1.5, WEAK)):
            metrics[:, m, i, j, k] = np.sqrt(vm**2 + (r**2 - 1) * perp**2)
    return f, metrics


def verify(gpu=False):
    shape = (5, 6, 8)
    step = (0.4, 0.4, 0.2)
    rng = np.random.default_rng(236)
    rho = rng.uniform(0.01, 1.2, shape)
    a = rng.random(shape) * np.pi
    M = np.stack([np.cos(a) ** (4 - j) * np.sin(a) ** j for j in range(5)])
    u = rng.normal(size=(2, 3, int(np.prod(np.array(shape) + 1))))
    f, criteria = explicit(rho, M, step, u)
    from texture import transverse

    obs = indicators(u, np.eye(2), M, step, 0, h.NU, transverse(), WEAK)
    err = np.max(np.abs(criteria - obs))
    E = 1 / np.diag(np.linalg.inv(tensor(np.array([1, 0, 0, 0, 0]))))[:3]
    assert np.allclose(E, [1, R, R], atol=1e-13, rtol=0)
    assert err < 1e-11
    record = dict(Ex=float(E[0]), Ey=float(E[1]), Ez=float(E[2]), stress_abs=err)
    if gpu:
        import cupy as cp

        from directional import Directional, reference

        box = Directional(shape, step)
        box.texture = M
        box.init(rho, 1, h.FLOOR)
        for dt, tol in ((np.float64, 1e-12), (np.float32, 2e-6)):
            actual = box.apply(cp.asarray(u, dtype=dt), free=False).get()
            rel = np.linalg.norm(f - actual) / np.linalg.norm(f)
            assert rel < tol, rel
            record[dt.__name__ + "_relative"] = rel
        solid = reference(box)
        ratio = solid["ax"] / h.section_targets(shape, step)[0]
        assert abs(ratio - 1.0) < 1e-9
        record["homogeneous_tension"] = ratio
    return record


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--gpu", action="store_true")
    p.add_argument("--save", action="store_true")
    a = p.parse_args()
    record = verify(a.gpu)
    print(record)
    if a.save:
        assert a.gpu
        writecsv(DATA / "direction_check.csv", [record])
