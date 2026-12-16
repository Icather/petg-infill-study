"""Independent incidence reduction vs projected solver, plus checks on the opening statistics."""

import numpy as np

import hex8 as h
from dense_cases import DATA
from opening import damage_components, stress_field, upper
from paths import writecsv
from slit import FACES, opening_stats, solve_direct
from slit_gpu import Slit


def check_opening():
    shape = (4, 6, 10)
    step = (0.4, 0.4, 0.2)
    rng = np.random.default_rng(37)
    u = rng.normal(size=(2, 3, np.prod(np.array(shape) + 1)))
    mix = np.array([[1.0, 0.3], [-0.1, 1.0]])
    stress = stress_field(u, mix, shape, step, h.NU, 0)
    gold = h.stress_cpu(u, mix, shape, step)
    err = float(np.max(abs(stress - gold)))
    assert err < 1e-12
    idx = np.array([[0, 3, 4], [3, 1, 5], [4, 5, 2]])
    principal = 0.0
    for i, sign in ((0, 1), (1, 1), (1, -1)):
        s = gold[i].reshape(6, -1)
        actual = damage_components(stress[i].reshape(6, -1), sign, 51 / 35)
        expected = np.maximum(0, np.linalg.eigvalsh(sign * s[idx].transpose(2, 0, 1))[:, -1])
        principal = max(principal, float(np.max(abs(expected - actual[0]))))
        assert principal < 1e-11
        assert np.all(actual[1] >= actual[0])
    print("Tensor and eigenvalue max error", err, principal, flush=True)
    np.testing.assert_allclose(
        upper(np.array([3.0, 100.0, 7.0]), np.array([20.0, 0.2, 0.9]), 1.0), [7.0, 100.0, 25.6]
    )
    return err, principal


def verify():
    err, principal = check_opening()
    shape = (6, 8, 12)
    step = (0.4, 0.4, 0.2)
    rng = np.random.default_rng(123)
    q = rng.uniform(0.1, 1.0, size=shape)
    q[3, 2:4, 4:6] = 0
    z = Slit(shape, step)
    checks = []
    for ident, rho in (("ideal", np.ones(shape)), ("mixed", q)):
        for face, depth in [("top", 0.0)] + [
            (f, 0.8 if f.startswith("side") else 0.4) for f in FACES
        ]:
            u, mix, eff = solve_direct(rho, step, face, depth)
            g, t, info = z.split(rho, face, depth, tol=1e-8, displacements=True)
            gap = opening_stats(g, t, shape, step, face, depth)
            duk = np.linalg.norm(g - u) / np.linalg.norm(u)
            dk = np.abs(np.array([info["ax"], info["bend"]]) / eff - 1)
            print(ident, face, depth, np.round(eff, 5), duk, dk.max(), flush=True)
            if depth == 0:
                u0 = h.prescribed(shape, step)
                v, f = h.solve_cpu(rho, step)
                km = h.generalized(u0, f, shape)[0]
                np.testing.assert_allclose(eff, h.pressure_modes(km)[1], rtol=1e-11)
            assert duk < 1e-6 and dk.max() < 1e-6
            assert max(gap["x_tied_error"], gap["b_tied_error"]) < 1e-11
            checks.append(
                dict(
                    material=ident,
                    face=face,
                    depth_mm=depth,
                    kx_direct=eff[0],
                    kb_direct=eff[1],
                    rel_u=duk,
                    rel_kx=dk[0],
                    rel_kb=dk[1],
                    tensor_abs=err,
                    principal_abs=principal,
                    **gap,
                    **info,
                )
            )
    writecsv(DATA / "slit_check.csv", checks)


if __name__ == "__main__":
    verify()
