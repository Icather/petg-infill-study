"""Directional constitutive sensitivity. Shares the isotropic Jacobi preconditioner."""

from pathlib import Path

import cupy as cp
import numpy as np

import hex8 as h
import texture
from elastic import Elastic


class Directional(Elastic):
    def __init__(self, shape, step=(0.4, 0.4, 0.2), nu=h.NU):
        super().__init__(shape, step, nu)
        self.b = texture.transverse(nu=nu)
        self.extra = cp.RawModule(
            code=Path(__file__).with_name("reinforce.cu").read_text("utf-8-sig"),
            options=("-std=c++17",),
        )
        self.add32 = self.extra.get_function("plus32")
        self.add64 = self.extra.get_function("plus64")

    def init(self, rho, power, floor):
        super().init(rho, power, floor)
        G = texture.geometry(self.step)
        for name, dt in (("GD", cp.float64), ("GF", cp.float32)):
            view = cp.ndarray(G.shape, dtype=dt, memptr=self.extra.get_global(name))
            view.set(G.astype(dt))
        moments = cp.asarray(self.texture, cp.float64)
        assert moments.shape == (5, *self.shape)
        self.mod64 = cp.pad(moments, ((0, 0), (1, 1), (1, 1), (1, 1)))
        self.mod64 *= (1 - self.b) * self.w64
        self.mod32 = self.mod64.astype(cp.float32)
        self.stride = np.int32(self.w64.size)

    def apply(self, u, out=None, free=True):
        out = super().apply(u, out, free)
        if u.dtype == cp.float64:
            k, m, b = self.add64, self.mod64, np.float64(self.b)
        else:
            k, m, b = self.add32, self.mod32, np.float32(self.b)
        k(*self.launch, (u, m, out, *self.params, np.int32(free), self.stride, b))
        return out

    def evaluate(self, rho, mom, **kwargs):
        self.texture = mom
        u, mix, info = self.solve(rho, **kwargs)
        info.update(texture.post(u.get(), mix, mom, rho, self.step, self.nu))
        return info


def compute(box, rho, mom, tol=2e-5):
    info = box.evaluate(rho, mom, tol=tol, limit=32768)
    assert max(info[k] for k in ("residual_axial", "residual_bending")) < tol
    return info


def reference(box):
    solid = np.ones(box.shape)
    mom = np.zeros((5, *box.shape))
    mom[0] = 1.0
    return compute(box, solid, mom, tol=2e-6)


def relative(rec, base):
    out = {}
    for key, m in (("ax", "a"), ("bend", "b")):
        out[m + "_K"] = rec[key] / base[key]
        for case in ("vm", "mild", "severe"):
            k = m + "_" + case
            out[k] = out[m + "_K"] * base[k] / rec[k]
    return out
