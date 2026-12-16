"""Recreate a small mixed-density case in CalculiX and compare independent solutions."""

import argparse
import re
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

import hex8 as h
from criterion import samples
from dense_cases import DATA
from paths import writecsv


def test_body():
    z, y, x = np.indices((6, 8, 12))
    rho = np.ones_like(x, dtype=float)
    rho[(y >= 2) & (y <= 5) & (z >= 1) & (z <= 4)] = 0
    rho[(x + 2 * y == 12) & (z == 2)] = 0.35
    rho[(x == 7) & (y < 5) & (z >= 2)] = 0.73
    rho[(x == 2) & (z == 5) & (y < 3)] = 0
    return rho, (0.4, 0.4, 0.2)


def deck(rho, step, disp):
    nz, ny, nx = rho.shape
    sx = nx + 1
    sxy = sx * (ny + 1)
    # Right-handed conventional brick order with counterclockwise bottom/top faces.
    off = np.array([0, 1, sx + 1, sx, sxy, sxy + 1, sxy + sx + 1, sxy + sx])
    lines = [
        "*HEADING",
        "Elastic patch with a channel, discontinuities and mixed cells",
        "*NODE,NSET=ALLN",
    ]
    bc = []
    for z, y, x in np.ndindex(nz + 1, ny + 1, nx + 1):
        i = 1 + x + sx * y + sxy * z
        lines.append(f"{i},{x * step[0]:.12g},{y * step[1]:.12g},{z * step[2]:.12g}")
        if x in (0, nx):
            for j in range(3):
                bc.append(f"{i},{j + 1},{j + 1},{disp[j, i - 1]:.14g}")
    values = h.material(rho)
    for q, value in enumerate(np.unique(values)):
        name = "R" + str(q)
        lines.append(f"*ELEMENT,TYPE=C3D8,ELSET={name}")
        for z, y, x in np.argwhere(values == value):
            i = 1 + x + sx * y + sxy * z
            el = 1 + x + nx * (y + ny * z)
            lines.append(",".join(map(str, [el, *(i + off)])))
        lines.extend(
            [
                f"*MATERIAL,NAME=M{name}",
                "*ELASTIC",
                f"{value:.12g},{h.NU}",
                f"*SOLID SECTION,ELSET={name},MATERIAL=M{name}",
            ]
        )
    lines.extend(
        ["*STEP", "*STATIC", "*BOUNDARY", *bc, "*NODE PRINT,NSET=ALLN", "U,RF", "*END STEP"]
    )
    return "\n".join(lines) + "\n"


def read_dat(path, n):
    rows = []
    for line in path.read_text(encoding="ascii").splitlines():
        if re.match(r"^\s*\d+\s+[-+\d.]", line):
            fields = line.split()
            if len(fields) == 4:
                rows.append([int(fields[0]), *map(float, fields[1:])])
    assert len(rows) == 2 * n, (len(rows), n)
    x = np.array(rows).reshape(2, n, 4)
    assert (x[:, :, 0] == np.arange(n) + 1).all()
    return x[:, :, 1:].transpose(0, 2, 1)


def run_ccx(exe, folder):
    rho, step = test_body()
    u0 = h.prescribed(rho.shape, step)
    outputs = []
    for j, tag in enumerate(("axial", "bending")):
        (folder / (tag + ".inp")).write_text(deck(rho, step, u0[j]), encoding="ascii")
        r = subprocess.run([str(exe), "-i", tag], cwd=folder, capture_output=True)
        assert r.returncode == 0 and b"Job finished" in r.stdout, (r.stdout[-700:], r.stderr[-300:])
        outputs.append(read_dat(folder / (tag + ".dat"), u0.shape[-1]))
    return [np.stack(d) for d in zip(*outputs)]


def rel(a, b):
    return float(np.linalg.norm(a - b) / np.linalg.norm(b))


def check(exe, gpu, folder):
    rho, step = test_body()
    u0 = h.prescribed(rho.shape, step)
    cpu = h.solve_cpu(rho, step)
    cases = [("scipy", cpu)]
    if exe:
        cases.append(("ccx_2.23", run_ccx(exe, folder)))
    if gpu:
        from elastic import Elastic

        box = Elastic(rho.shape, step)
        u, _, _ = box.solve(rho, tol=1e-9)
        cases.append(("gpu", (u.get(), box.apply(u, free=False).get())))
    rows = []
    for name, (u, f) in cases:
        kk, res, net, sym = h.generalized(u0, f, rho.shape)
        mix, eff = h.pressure_modes(kk)
        stress = h.stress_cpu(u, mix, rho.shape, step)
        samples_ref = h.vm(stress)
        err = float(
            np.max(np.abs(samples_ref - samples(u, mix, rho.shape, step, h.NU, 0, 51 / 35)[:, 0]))
        )
        assert err < 1e-11
        for i, mode in enumerate(("axial", "bending")):
            du, df = rel(u[i], cpu[0][i]), rel(f[i], cpu[1][i])
            print(name, mode, "relative L2 errors", du, df, "K", eff[i])
            assert max(du, df) < 1e-6
            rows.append(
                dict(
                    solver=name,
                    load=mode,
                    elements=rho.size,
                    nodes=u.shape[-1],
                    K=float(eff[i]),
                    disp_relative=du,
                    force_relative=df,
                    free_residual=res[i],
                    imbalance=net[i],
                    symmetry=sym,
                    indicator_abs_error=err,
                )
            )
    return rows


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--ccx", type=Path)
    p.add_argument("--gpu", action="store_true")
    p.add_argument("--save", action="store_true")
    a = p.parse_args()
    with TemporaryDirectory() as x:
        items = check(a.ccx.resolve() if a.ccx else None, a.gpu, Path(x))
    if a.save:
        assert a.ccx and a.gpu
        writecsv(DATA / "solver_check.csv", items)
