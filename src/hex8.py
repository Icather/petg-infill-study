"""Fully integrated Cartesian trilinear elasticity for flat PETG specimens.

Node order is x-fastest, then y, then z. Vectors are (load case, component, node).
Strain and stress order is xx, yy, zz, xy, xz, yz. Engineering shear strains.
Geometry in mm. Solid modulus is one. Load cases have unit axial strain or
unit outer-fibre bending strain. Linear solutions can be rescaled afterwards.
"""

import itertools
import math

import numpy as np

NU = 0.38
FLOOR = 1.0e-5


def hooke(nu=NU):
    mu = 1 / (2 * (1 + nu))
    lam = nu / ((1 + nu) * (1 - 2 * nu))
    d = np.eye(6) * mu
    d[:3, :3] = lam
    d[:3, :3] += np.eye(3) * 2 * mu
    return d


def derivatives(step, loc=(0, 0, 0)):
    signs = np.array([[1 if a & q else -1 for q in (1, 2, 4)] for a in range(8)])
    return np.stack(
        [
            signs[:, i]
            * np.prod(1 + np.delete(signs * np.asarray(loc), i, axis=1), axis=1)
            / (4 * step[i])
            for i in range(3)
        ],
        axis=1,
    )


def strain_matrix(step, loc=(0, 0, 0)):
    g = derivatives(step, loc)
    b = np.zeros((6, 24))
    for i in range(3):
        b[i, i::3] = g[:, i]
    for k, (i, j) in enumerate(((0, 1), (0, 2), (1, 2)), 3):
        b[k, i::3] = g[:, j]
        b[k, j::3] = g[:, i]
    return b


def element(step, nu=NU):
    d = hooke(nu)
    ke = np.zeros((24, 24))
    for loc in itertools.product((-1 / math.sqrt(3), 1 / math.sqrt(3)), repeat=3):
        b = strain_matrix(step, loc)
        ke += b.T @ d @ b * np.prod(step) / 8
    assert np.max(np.abs(ke - ke.T)) < 1e-11
    return ke


def prescribed(shape, step, nu=NU):
    nz, ny, nx = shape
    L, W, H = np.array(step) * [nx, ny, nz]
    x = np.linspace(-L / 2, L / 2, nx + 1)[None, None, :]
    y = np.linspace(-W / 2, W / 2, ny + 1)[None, :, None]
    z = np.linspace(-H / 2, H / 2, nz + 1)[:, None, None]
    v = np.empty((2, 3, nz + 1, ny + 1, nx + 1))
    v[0, 0] = x
    v[0, 1] = -nu * y
    v[0, 2] = -nu * z
    v[1, 0] = 2 * x * z / H
    v[1, 1] = -nu * 2 * y * z / H
    v[1, 2] = (nu * (y * y - z * z) - (x * x - (L / 2) ** 2)) / H
    return v.reshape(2, 3, -1)


def material(rho, power=1.0, floor=FLOOR):
    return floor + (1 - floor) * np.clip(rho, 0, 1) ** power


def assemble_sparse(scale, step, nu=NU):
    """Small-problem independent CPU path. Explicitly assemble the global stiffness."""
    from scipy.sparse import coo_matrix

    nz, ny, nx = scale.shape
    sx = nx + 1
    sy = (ny + 1) * sx
    offs = np.array(
        [int(bool(i & 1)) + (sx if i & 2 else 0) + (sy if i & 4 else 0) for i in range(8)]
    )
    nodes = np.arange((nz + 1) * (ny + 1) * (nx + 1)).reshape(nz + 1, ny + 1, nx + 1)
    conn = nodes[:-1, :-1, :-1].reshape(-1, 1) + offs
    dof = (3 * conn[:, :, None] + np.arange(3)).reshape(-1, 24)
    ke = element(step, nu)
    ii = np.repeat(dof, 24, axis=1).ravel()
    jj = np.tile(dof, (1, 24)).ravel()
    data = (scale.ravel()[:, None] * ke.ravel()).ravel()
    mat = coo_matrix((data, (ii, jj)), shape=(3 * nodes.size,) * 2).tocsr()
    return mat


def solve_cpu(rho, step, nu=NU, power=1.0, floor=FLOOR):
    from scipy.sparse.linalg import spsolve

    scale = material(rho, power, floor)
    mat = assemble_sparse(scale, step, nu)
    u0 = prescribed(scale.shape, step, nu)
    applied = u0.transpose(0, 2, 1).reshape(2, -1).T.copy()
    nx = scale.shape[2]
    ix = np.arange(mat.shape[0]) // 3 % (nx + 1)
    free = (ix != 0) & (ix != nx)
    applied[free] = 0.0
    f = -mat @ applied
    applied[free] = spsolve(mat[free][:, free].tocsc(), f[free])
    loads = mat @ applied
    return (
        applied.T.reshape(2, -1, 3).transpose(0, 2, 1),
        loads.T.reshape(2, -1, 3).transpose(0, 2, 1),
    )


def generalized(u0, forces, shape):
    """End reactions, residual norms, and coupled unit-strain stiffness."""
    ix = np.arange(u0.shape[-1]) % (shape[-1] + 1)
    ends = (ix == 0) | (ix == shape[-1])
    kk = u0[:, :, ends].reshape(2, -1) @ forces[:, :, ends].reshape(2, -1).T
    rf = np.linalg.norm(forces[:, :, ends].reshape(2, -1), axis=1)
    res = np.linalg.norm(forces[:, :, ~ends].reshape(2, -1), axis=1) / rf
    xnet = forces[:, :, ends].sum(axis=2)
    imbalance = np.linalg.norm(xnet, axis=1) / np.sum(np.abs(forces[:, :, ends]), axis=(1, 2))
    sym = abs(kk[0, 1] - kk[1, 0]) / np.sqrt(kk[0, 0] * kk[1, 1])
    return (kk + kk.T) * 0.5, res, imbalance, sym


def pressure_modes(kk):
    # Linear combinations cancel the other generalized end resultant.
    assert np.min(np.linalg.eigvalsh(kk)) > 0
    mix = np.array([[1.0, -kk[1, 0] / kk[1, 1]], [-kk[0, 1] / kk[0, 0], 1.0]])
    eff = np.diag(kk @ mix.T)
    return mix, eff


def stress_cpu(u, mix, shape, step, nu=NU):
    nz, ny, nx = shape
    vv = (mix @ u.reshape(2, -1)).reshape((2, 3, nz + 1, ny + 1, nx + 1))
    strain = np.zeros((2, 6, nz, ny, nx))
    b = strain_matrix(step)
    for k in range(8):
        x, y, z = [int(bool(k & v)) for v in (1, 2, 4)]
        a = vv[:, :, z : nz + z, y : ny + y, x : nx + x]
        strain += np.einsum("ij,kjzyx->kizyx", b[:, 3 * k : 3 * k + 3], a)
    return np.einsum("ij,kjzyx->kizyx", hooke(nu), strain)


def vm(stress):
    xx, yy, zz, xy, xz, yz = [stress[:, j] for j in range(6)]
    return np.sqrt(
        0.5 * ((xx - yy) ** 2 + (xx - zz) ** 2 + (yy - zz) ** 2) + 3 * (xy**2 + xz**2 + yz**2)
    )


def percentiles(v, weights, probs=(0.95, 0.99, 0.999)):
    """Weighted inverted CDF, not interpolation across missing material."""
    mask = weights.ravel() > 0
    vals = v.ravel()[mask]
    weights = weights.ravel()[mask]
    order = np.argsort(vals)
    acc = np.cumsum(weights[order], dtype=float)
    return vals[order[np.searchsorted(acc, acc[-1] * np.asarray(probs))]]


def section_targets(shape, step):
    volume = np.prod(shape) * np.prod(step)
    return np.array([volume, volume / 3])
