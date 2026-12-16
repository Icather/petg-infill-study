"""Matrix-free slit solver. Use orthogonal projection for equal-DOF pairs only."""

import cupy as cp
import numpy as np

import hex8 as h
from elastic import Elastic
from slit import interface, opening_stats

PROJECT = r"""
extern "C" __global__ void project(REAL* f, const unsigned char* paired, int sx, int layers, int first){
    int j=blockDim.x*blockIdx.x+threadIdx.x;
    if (j>=layers || !paired[j]) return;
    int i=first+j*sx;
    #pragma unroll
    for (int k=0; k<6; k++){
        int t=i+k*layers*sx;
        REAL v=REAL(0.5)*(f[t]+f[t+1]);
        f[t]=v;
        f[t+1]=v;
    }
}
"""


class Slit(Elastic):
    """Duplicate the centre nodes. A zero-stiffness spacer has no physical thickness."""

    def __init__(self, physical, step=(0.4, 0.4, 0.2), nu=h.NU):
        self.physical = physical
        nz, ny, nx = physical
        mid = self.mid = nx // 2
        assert nx % 2 == 0
        super().__init__((nz, ny, nx + 1), step, nu)
        field = h.prescribed(physical, step, nu).reshape(2, 3, nz + 1, ny + 1, nx + 1)
        field = np.concatenate((field[..., : mid + 1], field[..., mid:]), axis=-1)
        self.umat = cp.asarray(np.ascontiguousarray(field.reshape(2, 3, self.n)))
        self.endu = self.umat[:, :, self.ends].reshape(2, -1)
        self.proj = {
            dt: cp.RawKernel(PROJECT.replace("REAL", c), "project")
            for dt, c in ((cp.float32, "float"), (cp.float64, "double"))
        }
        m = (ny + 1) * (nz + 1)
        self.kw = (np.int32(nx + 2), np.int32(m), np.int32(mid))
        self.slots = (((m + 127) // 128,), (128,))

    def init(self, rho, power, floor):
        super().init(rho, power, floor)
        # Remove the numerical void modulus of the artificial column as well.
        self.w64[:, :, self.mid + 1] = 0
        self.w32[:, :, self.mid + 1] = 0
        diag = cp.zeros(self.grid, dtype=cp.float32)
        for i in range(8):
            x, y, z = [int(bool(i & k)) for k in (1, 2, 4)]
            diag += self.w32[z : z + self.grid[0], y : y + self.grid[1], x : x + self.grid[2]]
        l = diag[:, :, self.mid]
        r = diag[:, :, self.mid + 1]
        mean = (l + r) * 0.5
        tied = self.tied.reshape(self.grid[:2]).astype(cp.bool_)
        l[:] = cp.where(tied, mean, l)
        r[:] = cp.where(tied, mean, r)
        self.inv = 1 / (
            diag.reshape(1, 1, -1) * cp.asarray(np.diag(self.ke)[:3].reshape(1, 3, 1), cp.float32)
        )
        assert bool(cp.all(cp.isfinite(self.inv)))

    def apply(self, u, out=None, free=True):
        out = super().apply(u, out, free)
        self.proj[out.dtype.type](*self.slots, (out, self.tied, *self.kw))
        return out

    def split(self, rho, face, depth, tol=2e-6, displacements=False):
        assert rho.shape == self.physical
        self.tied = cp.asarray(
            np.ascontiguousarray(interface(rho.shape, self.step, face, depth), dtype=np.uint8)
        )
        index = np.r_[0 : self.mid, self.mid, self.mid : self.physical[2]]
        padded = np.ascontiguousarray(rho[:, :, index])
        padded[:, :, self.mid] = 0
        u, mix, info = self.solve(padded, tol=tol, limit=49152)
        assert max(info[k] for k in ("residual_axial", "residual_bending")) < tol, (
            face,
            depth,
            info,
        )
        if displacements:
            return u.get(), mix, info
        # Copy only two coincident planes back for opening diagnostics.
        du = u[:, 0].reshape(2, *self.grid)[:, :, :, self.mid : self.mid + 2].get()
        # Avoid obtaining all 6 fields for large grids.
        trial = np.zeros((2, 1, self.n))
        trial[:, 0].reshape(2, *self.grid)[:, :, :, self.mid : self.mid + 2] = du
        info.update(opening_stats(trial, mix, self.physical, self.step, face, depth))
        assert max(info[k + "_tied_error"] for k in ("x", "b")) < 1e-11
        return info
