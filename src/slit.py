"""Mesh-aligned surface cracks. CPU solver assembles a reduced stiffness matrix explicitly."""

import numpy as np

import hex8 as h

FACES = ("side_a", "side_b", "top", "base")
DEPTHS = (0.8, 1.6, 3.2)


def tip(shape, step, face, depth):
    """Number of free node rows and leading dimension of a through-front edge crack."""
    nz, ny, nx = shape
    assert nx % 2 == 0 and face in FACES
    normal = int(face.startswith("side"))
    spacing = step[2 - normal]
    layers = round(depth / spacing)
    assert np.isclose(layers * spacing, depth, atol=1e-9)
    assert 0 <= layers < shape[normal]
    return normal, layers, (nz * step[2] if normal else ny * step[1])


def interface(shape, step, face, depth):
    nz, ny, _ = shape
    axis, layers, _ = tip(shape, step, face, depth)
    z, y = np.indices((nz + 1, ny + 1))
    idx = y if axis else z
    if face in ("top", "side_b"):
        idx = shape[axis] - idx
    # Front node displacements are continuous.
    return idx >= layers


def opening_stats(u, mix, shape, step, face, depth):
    nz, ny, nx = shape
    ix = nx // 2
    tied = interface(shape, step, face, depth)
    f = ~tied
    ux = u[:, 0, :].reshape(2, nz + 1, ny + 1, nx + 2)
    du = ux[:, :, :, ix + 1] - ux[:, :, :, ix]
    out = {}
    scale = nx * step[0]
    for k, name in enumerate(("x", "b")):
        jump = (mix[k, 0] * du[0] + mix[k, 1] * du[1]) * (-1 if k and face == "base" else 1)
        out[name + "_tied_error"] = float(abs(jump[tied]).max() / scale)
        if f.any():
            out[name + "_opening_mm"] = float(jump[f].mean())
            out[name + "_min_mm"] = float(jump[f].min())
            out[name + "_contact"] = float((jump[f] < -1e-6 * scale).mean())
    return out


def occupancy(rho, step, face, low, high):
    """Bounds on coincident solid area, not a measurement of adhesive contact."""
    axis, i, length = tip(rho.shape, step, face, low)
    _, j, _ = tip(rho.shape, step, face, high)
    assert j > i
    middle = rho.shape[2] // 2
    edges = np.clip(rho[:, :, middle - 1 : middle + 1], 0, 1)
    if face in ("top", "side_b"):
        edges = np.flip(edges, axis)
    a, b = np.moveaxis(np.swapaxes(edges, 0, axis)[i:j], -1, 0)
    assert abs(a.size * step[1] * step[2] - length * (high - low)) < 1e-7
    return (
        float(np.maximum(0, a + b - 1).mean()),
        float((a * b).mean()),
        float(np.minimum(a, b).mean()),
    )


def solve_direct(rho, step, face, depth, nu=h.NU):
    """Reference only. Add the cut explicitly to the element DOF incidence matrix."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.linalg import spsolve

    nz, ny, nx = rho.shape
    mid = nx // 2
    tied = interface(rho.shape, step, face, depth)
    q = np.arange((nz + 1) * (ny + 1) * (nx + 1)).reshape(nz + 1, ny + 1, nx + 1)
    base = q[:, :, mid]
    new = base.copy()
    new[~tied] = q.size + np.arange((~tied).sum())
    n = q.size + (~tied).sum()
    conn = []
    for k in range(8):
        x, y, z = [int(bool(k & flag)) for flag in (1, 2, 4)]
        a = q[z : z + nz, y : y + ny, x : x + nx].copy()
        if x == 0:
            a[:, :, mid] = new[z : z + nz, y : y + ny]
        conn.append(a.ravel())
    dof = (3 * np.stack(conn, axis=1)[:, :, None] + np.arange(3)).reshape(-1, 24)
    row = np.repeat(dof, 24, axis=1).ravel()
    col = np.tile(dof, (1, 24)).ravel()
    scale = h.material(rho).ravel()
    values = (scale[:, None] * h.element(step, nu).ravel()).ravel()
    k = coo_matrix((values, (row, col)), shape=(3 * n, 3 * n)).tocsr()
    u0 = h.prescribed(rho.shape, step, nu)
    applied = np.zeros((3 * n, 2))
    prescribed = u0.transpose(0, 2, 1).reshape(2, -1).T.copy()
    applied[: q.size * 3] = prescribed
    free = np.ones(3 * n, bool)
    free[: q.size * 3] = ~np.isin(np.arange(q.size * 3) // 3 % (nx + 1), (0, nx))
    applied[free] = 0
    rhs = -k @ applied
    applied[free] = spsolve(k[free][:, free].tocsc(), rhs[free])
    forces = (k @ applied)[: 3 * q.size]
    eff = prescribed[~free[: 3 * q.size]].T @ forces[~free[: 3 * q.size]]
    mixing, response = h.pressure_modes((eff + eff.T) / 2)
    padded = np.concatenate((q[:, :, : mid + 1], new[:, :, None], q[:, :, mid + 1 :]), axis=2)
    u = applied.reshape(n, 3, 2)[padded.ravel()].transpose(2, 1, 0)
    return u, mixing, response


def drive(k1, k2, area):
    """Projected energy change per unit squared GENERALIZED load (conjugate to normalized strain)."""
    assert area > 0 and k1 > 0 and k2 > 0
    return (1 / k2 - 1 / k1) / (2 * area)
