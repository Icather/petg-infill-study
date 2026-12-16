"""GPU solver for two displacement-controlled load cases. See also hex8.py."""

import math
import time
from pathlib import Path

import cupy as cp
import numpy as np

import hex8 as h


class Elastic:
    """One Cartesian mesh. Element factors may change between calls."""

    def __init__(self, shape, step=(0.4, 0.4, 0.2), nu=h.NU):
        self.shape = tuple(shape)
        self.step = tuple(step)
        self.nu = nu
        self.grid = tuple(s + 1 for s in shape)
        n = self.n = math.prod(self.grid)
        self.params = tuple(np.int32(v) for v in (self.grid[2], self.grid[1], n))
        self.launch = (((n + 127) // 128,), (128,))
        self.mod = cp.RawModule(
            path=None,
            code=Path(__file__).with_suffix(".cu").read_text("utf-8-sig"),
            options=("-std=c++17",),
        )
        self.k32 = self.mod.get_function("kmat32")
        self.k64 = self.mod.get_function("kmat64")
        self.ke = h.element(self.step, nu)
        self.umat = cp.asarray(h.prescribed(self.shape, self.step, nu))
        self.ends = cp.arange(self.n, dtype=cp.int32) % self.grid[2]
        self.ends = cp.where((self.ends == 0) | (self.ends == shape[2]))[0]
        self.endu = self.umat[:, :, self.ends].reshape(2, -1)

    def init(self, rho, power, floor):
        # Constant memory belongs to the device module. Refresh on switching grids.
        blocks = self.ke.reshape(8, 3, 8, 3).transpose(0, 2, 1, 3).copy()
        for name, dt in (("KD", cp.float64), ("KF", cp.float32)):
            arr = cp.ndarray((8, 8, 3, 3), dtype=dt, memptr=self.mod.get_global(name))
            arr.set(blocks.astype(dt))
        assert tuple(rho.shape) == self.shape
        self.w64 = cp.pad(cp.asarray(h.material(rho, power, floor), cp.float64), 1)
        self.w32 = self.w64.astype(cp.float32)
        diag = cp.zeros(self.grid, dtype=cp.float32)
        for i in range(8):
            x, y, z = [int(bool(i & k)) for k in (1, 2, 4)]
            diag += self.w32[z : z + self.grid[0], y : y + self.grid[1], x : x + self.grid[2]]
        self.inv = 1 / (
            diag.reshape(1, 1, -1) * cp.asarray(np.diag(self.ke)[:3].reshape(1, 3, 1), cp.float32)
        )

    def apply(self, u, out=None, free=True):
        assert u.shape == (2, 3, self.n) and u.flags.c_contiguous
        if out is None:
            out = cp.empty_like(u)
        is64 = u.dtype == cp.float64
        k, w = (self.k64, self.w64) if is64 else (self.k32, self.w32)
        k(*self.launch, (u, w, out, *self.params, np.int32(free)))
        return out

    def solution_info(self, u):
        f = self.apply(u, free=False)
        end = f[:, :, self.ends]
        kk = (self.endu @ end.reshape(2, -1).T).get()
        f[:, :, self.ends] = 0.0
        res = cp.sqrt((f * f).sum(axis=(1, 2)) / (end * end).sum(axis=(1, 2))).get()
        net = (cp.linalg.norm(end.sum(axis=2), axis=1) / cp.abs(end).sum(axis=(1, 2))).get()
        sym = abs(kk[0, 1] - kk[1, 0]) / math.sqrt(kk[0, 0] * kk[1, 1])
        return -f, (kk + kk.T) * 0.5, res, net, float(sym)

    def solve(self, rho, power=1.0, floor=h.FLOOR, tol=2e-5, limit=16384, check=32, verbose=False):
        start = time.perf_counter()
        self.init(rho, power, floor)
        u = self.umat.copy()
        steps = 0
        history = []
        ap = cp.empty_like(u, dtype=cp.float32)
        while True:
            rr, kk, res, net, sym = self.solution_info(u)
            history.append((steps, res.tolist()))
            if verbose:
                print(steps, res, net, sym, time.perf_counter() - start, flush=True)
            if not np.isfinite(res).all():
                raise ArithmeticError("Non-finite residual")
            if max(res) < tol or steps >= limit:
                break
            # Iterative refinement. Each restart restores exact double residuals.
            r = rr.astype(cp.float32)
            r[cp.asarray(res < tol)] = 0.0
            x = cp.zeros_like(r)
            p = r * self.inv
            gamma = (p * r).sum(axis=(1, 2), keepdims=True)
            r0 = cp.asnumpy((r * r).sum(axis=(1, 2)))
            target = np.maximum(1e-31, r0 * (0.6 * tol / np.maximum(res, 1e-30)) ** 2)
            for k in range(min(2048, limit - steps)):
                steps += 1
                self.apply(p, ap)
                alpha = gamma / cp.maximum((p * ap).sum(axis=(1, 2), keepdims=True), 1e-32)
                x += alpha * p
                r -= alpha * ap
                z = self.inv * r
                new = (z * r).sum(axis=(1, 2), keepdims=True)
                beta = new / cp.maximum(gamma, 1e-32)
                gamma = new
                p = z + beta * p
                if (k + 1) % check == 0:
                    if np.all(cp.asnumpy((r * r).sum(axis=(1, 2))) <= target):
                        break
            u += x
        mix, eff = h.pressure_modes(kk)
        info = dict(
            iterations=steps,
            restarts=max(0, len(history) - 2),
            residual_axial=float(res[0]),
            residual_bending=float(res[1]),
            end_imbalance=float(max(net)),
            symmetry=sym,
            ax=float(eff[0]),
            bend=float(eff[1]),
            cross=float(kk[0, 1]),
            curvature_per_axial=float(mix[0, 1]),
            axial_per_curvature=float(mix[1, 0]),
        )
        return u, mix, info
