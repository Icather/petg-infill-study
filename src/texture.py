"""Voxel-averaged orientation tensors and orthotropic perturbation of the constitutive law."""

import math

import numpy as np
from numba import njit

from hex8 import NU, derivatives, percentiles
from paths import AREA
from voxelize import clip, polygon_area

R = 1413.73 / 1889.95
WEAK = 41.68 / 12.26


def transverse(r=R, nu=NU):
    return r * (1 - nu**2) / (1 - r * nu**2)


@njit(cache=True)
def accum(lines, nx, ny, nz, hx, hy, hz):
    """Accumulate the five independent in-plane fourth-order entries on the same polygons."""
    M = np.zeros((5, nz, ny, nx))
    rect = np.zeros((12, 2))
    a = np.zeros_like(rect)
    b = np.zeros_like(rect)
    c = np.zeros_like(rect)
    d = np.zeros_like(rect)
    for k in range(len(lines)):
        x0, y0, x1, y1, e, layer = lines[k]
        x0 += nx * hx * 0.5
        y0 += ny * hy * 0.5
        x1 += nx * hx * 0.5
        y1 += ny * hy * 0.5
        if min(x0, x1) > nx * hx + 1 or max(x0, x1) < -1:
            continue
        vol = e * AREA
        dx, dy = x1 - x0, y1 - y0
        length = math.hypot(dx, dy)
        if length == 0.0:
            length = math.sqrt(vol / hz)
            dx, dy = length, 0.0
            x0 -= length * 0.5
            x1 += length * 0.5
        width = vol / (hz * length)
        if width > 2.0:
            width = 0.4
        mult = vol / (width * length * hz * hx * hy)
        ca, sa = dx / length, dy / length
        ox, oy = -0.5 * width * sa, 0.5 * width * ca
        rect[0, 0], rect[0, 1] = x0 + ox, y0 + oy
        rect[1, 0], rect[1, 1] = x1 + ox, y1 + oy
        rect[2, 0], rect[2, 1] = x1 - ox, y1 - oy
        rect[3, 0], rect[3, 1] = x0 - ox, y0 - oy
        z = int(layer) - 1
        lower = max(0, math.floor((min(x0, x1) - abs(ox)) / hx))
        upper = min(nx, math.ceil((max(x0, x1) + abs(ox)) / hx))
        for x in range(lower, upper):
            na = clip(rect, 4, a, 0, x * hx, 1.0)
            nb = clip(a, na, b, 0, (x + 1) * hx, -1.0)
            if nb < 3:
                continue
            ymin = ymax = b[0, 1]
            for j in range(1, nb):
                ymin = min(ymin, b[j, 1])
                ymax = max(ymax, b[j, 1])
            for y in range(max(0, math.floor(ymin / hy)), min(ny, math.ceil(ymax / hy))):
                nc = clip(b, nb, c, 1, y * hy, 1.0)
                nd = clip(c, nc, d, 1, (y + 1) * hy, -1.0)
                amount = polygon_area(d, nd) * mult
                if amount > 0:
                    M[0, z, y, x] += amount * ca**4
                    M[1, z, y, x] += amount * ca**3 * sa
                    M[2, z, y, x] += amount * ca**2 * sa**2
                    M[3, z, y, x] += amount * ca * sa**3
                    M[4, z, y, x] += amount * sa**4
    return M


def fabric(lines, rho, step):
    M = accum(lines, *rho.shape[::-1], *step)
    volume = M[0] + 2 * M[2] + M[4]
    delta = np.max(np.abs(rho - np.minimum(volume, 65535 / 16000)))
    assert delta <= 1 / 32000 + 1e-8, (delta, step)
    M /= np.where(rho > 0, volume, 1.0)
    M[:, rho <= 0] = 0.0
    return M


def tensor(M, nu=NU):
    """Constitutive matrix for one cell, used in the independent assembly check."""
    from hex8 import hooke

    b = transverse(nu=nu)
    D = hooke(nu) * b
    ii = np.array([0, 1, 3])
    D[np.ix_(ii, ii)] += (1 - b) * M[np.array([[0, 2, 1], [2, 4, 3], [1, 3, 2]])]
    return D


def geometry(step):
    import itertools

    g = np.zeros((8, 8, 3))
    for x in itertools.product((-1 / math.sqrt(3), 1 / math.sqrt(3)), repeat=3):
        dx, dy, _ = derivatives(step, x).T
        g[:, :, 0] += np.outer(dx, dx)
        g[:, :, 1] += np.outer(dx, dy) + np.outer(dy, dx)
        g[:, :, 2] += np.outer(dy, dy)
    return g * (np.prod(step) / 8)


@njit(cache=True, nogil=True)
def indicators(u, mix, M, step, crop, nu, b, weak):
    _, nz, ny, nx = M.shape
    hx, hy, hz = step
    sx = nx + 1
    sy = sx * (ny + 1)
    mu = b / (2 * (1 + nu))
    lam = b * nu / ((1 + nu) * (1 - 2 * nu))
    out = np.empty((2, 3, nz, ny, nx - 2 * crop))
    for z in range(nz):
        for y in range(ny):
            for x in range(crop, nx - crop):
                start = x + y * sx + z * sy
                A, B, C, D, F = M[:, z, y, x]
                for m in range(2):
                    ex = ey = ez = gxy = gxz = gyz = 0.0
                    for k in range(8):
                        i, j, l = k & 1, (k >> 1) & 1, (k >> 2) & 1
                        node = start + i + j * sx + l * sy
                        dx, dy, dz = (
                            (2 * i - 1) / (4 * hx),
                            (2 * j - 1) / (4 * hy),
                            (2 * l - 1) / (4 * hz),
                        )
                        vx = u[0, 0, node] * mix[m, 0] + u[1, 0, node] * mix[m, 1]
                        vy = u[0, 1, node] * mix[m, 0] + u[1, 1, node] * mix[m, 1]
                        vz = u[0, 2, node] * mix[m, 0] + u[1, 2, node] * mix[m, 1]
                        ex += dx * vx
                        ey += dy * vy
                        ez += dz * vz
                        gxy += dx * vy + dy * vx
                        gxz += dx * vz + dz * vx
                        gyz += dy * vz + dz * vy
                    p = lam * (ex + ey + ez)
                    xx = p + 2 * mu * ex + (1 - b) * (A * ex + C * ey + B * gxy)
                    yy = p + 2 * mu * ey + (1 - b) * (C * ex + F * ey + D * gxy)
                    zz = p + 2 * mu * ez
                    xy = mu * gxy + (1 - b) * (B * ex + D * ey + C * gxy)
                    xz = mu * gxz
                    yz = mu * gyz
                    vm2 = 0.5 * ((xx - yy) ** 2 + (yy - zz) ** 2 + (zz - xx) ** 2) + 3 * (
                        xy * xy + xz * xz + yz * yz
                    )
                    weak2 = max(
                        0.0,
                        F * xx * xx
                        + A * yy * yy
                        + 2 * C * (xx * yy + 2 * xy * xy)
                        - 4 * xy * (D * xx + B * yy),
                    )
                    out[m, 0, z, y, x - crop] = math.sqrt(vm2)
                    out[m, 1, z, y, x - crop] = math.sqrt(vm2 + (1.5**2 - 1.0) * weak2)
                    out[m, 2, z, y, x - crop] = math.sqrt(vm2 + (weak**2 - 1.0) * weak2)
    return out


def post(u, mix, M, rho, step, nu=NU):
    crop = round(rho.shape[-1] / 6)
    scores = indicators(u, mix, M, step, crop, nu, transverse(nu=nu), WEAK)
    weight = np.minimum(rho[:, :, crop : rho.shape[-1] - crop], 1.0)
    result = {}
    for j, m in enumerate(("a", "b")):
        for i, criterion in enumerate(("vm", "mild", "severe")):
            result[m + "_" + criterion] = float(percentiles(scores[j, i], weight, (0.99,))[0])
    return result
