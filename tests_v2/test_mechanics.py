"""Small CPU regression tests with analytic and algebraic oracles. No CUDA required."""

import sys
import unittest
from pathlib import Path

import numpy as np
from numpy.testing import assert_allclose

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import geometry_pack as gp
import hex8
import opening
import slit
import texture
from criterion import compare
from paths import AREA
from voxelize import deposit


class Toolpaths(unittest.TestCase):
    def project(self, lines):
        return deposit(np.array(lines, dtype=np.float64), 8, 8, 2, 0.5, 0.5, 0.2, 0.0, 1.0)

    def test_clipped_volume_and_layer(self):
        lines = [[-3, 0, 3, 0, 6 * 0.4 * 0.2 / AREA, 2]]
        grid, total, retained, fallback = self.project(lines)
        assert_allclose([total, retained, fallback], [0.48, 0.32, 0], atol=1e-12)
        self.assertEqual(grid[0].sum(), 0)
        assert_allclose(grid[1, 3:5], 0.4)
        self.assertAlmostEqual(grid.sum() * 0.5 * 0.5 * 0.2, 0.32)

    def test_reverse_and_rotate(self):
        e = 2 * 0.3 * 0.2 / AREA
        x = self.project([[-1, 0.1, 1, 0.1, e, 1]])[0]
        y = self.project([[0.1, -1, 0.1, 1, e, 1]])[0]
        z = self.project([[1, 0.1, -1, 0.1, e, 1]])[0]
        assert_allclose(x, z, atol=1e-12)
        assert_allclose(y, x.swapaxes(1, 2), atol=1e-12)

    def test_collapsed_endpoint_and_superposed_lines(self):
        point = [0.0, 0.0, 0.0, 0.0, 0.008 / AREA, 1]
        grid, total, retained, fallback = self.project([point])
        assert_allclose([total, retained, fallback, 0.05 * grid.sum()], [0.008] * 4, atol=1e-12)
        road = [-1.0, 0.25, 1.0, 0.25, 0.2 / AREA, 1]
        r = self.project([road, road])[0]
        self.assertAlmostEqual(r.max(), 2.0)
        self.assertEqual(hex8.material(r).max(), 1.0)

    def test_tensor_parallel_plies(self):
        lines = np.array([[-1, 0.25, 1, 0.25, 0.2 / AREA, 1]])
        r = self.project(lines)[0]
        m = texture.fabric(lines, r, (0.5, 0.5, 0.2))
        assert_allclose(m[:, 0, 4, 3], [1, 0, 0, 0, 0], atol=1e-12)
        D = texture.tensor(m[:, 0, 4, 3])
        self.assertGreater(D[0, 0], D[1, 1])
        self.assertGreater(np.linalg.eigvalsh(D).min(), 0.0)

    def test_archives(self):
        rng = np.random.default_rng(27)
        a = rng.integers(0, 65536, size=(2, 12, 7), dtype=np.uint16)
        a[0, 0, :3] = [0, 16000, 65535]
        b = gp.recover(gp.rearrange(a), a.shape)
        self.assertEqual(a.tobytes(), b.tobytes())
        for w in (1, 6, 8):
            rows = list(gp.schedule(w))
            self.assertEqual(len({(r["arm"], r["case"]) for r in rows}), 4566)
            self.assertEqual(sum(r["arm"] == "main" for r in rows), 4368)


class Mechanics(unittest.TestCase):
    step = (0.4, 0.4, 0.2)
    shape = (4, 4, 8)

    def test_rigid_modes(self):
        eig = np.linalg.eigvalsh(hex8.element(self.step))
        self.assertEqual(np.count_nonzero(np.abs(eig) < 1e-11), 6)
        self.assertGreater(eig[6], 1e-5)
        self.assertGreater(eig.min(), -1e-11)

    def test_constant_stress_and_linear_bending_patch(self):
        u = hex8.prescribed(self.shape, self.step)
        a = hex8.stress_cpu(u, np.eye(2), self.shape, self.step)
        b = opening.stress_field(u, np.eye(2), self.shape, self.step, hex8.NU, 0)
        assert_allclose(a, b, atol=1e-12)
        assert_allclose(a[0, 0], 1.0)
        assert_allclose(a[:, 1:], 0.0, atol=1e-12)
        assert_allclose(a[1, 0, :, 0, 0], [-0.75, -0.25, 0.25, 0.75], atol=1e-12)

    def test_sparse_direct_reactions(self):
        rho = np.ones(self.shape)
        u, force = hex8.solve_cpu(rho, self.step)
        k, r, e, s = hex8.generalized(u, force, self.shape)
        self.assertLess(max(np.max(r), np.max(e), s), 1e-10)
        self.assertAlmostEqual(k[0, 0], hex8.section_targets(self.shape, self.step)[0])
        self.assertAlmostEqual(k[0, 1], 0.0)
        assert_allclose(hex8.stress_cpu(u, np.eye(2), self.shape, self.step)[0, 0], 1.0, atol=1e-12)

    def test_decoupling(self):
        k = np.array([[7.0, 1.0], [1.0, 3.0]])
        a, b = hex8.pressure_modes(k)
        assert_allclose(k @ a.T, np.diag(b), atol=1e-14)
        assert_allclose(b, 1.0 / np.diag(np.linalg.inv(k)))
        with self.assertRaises(AssertionError):
            hex8.pressure_modes(np.array([[1, 2], [2, 1]]))

    def test_hydrostatic_and_layer_tension(self):
        stress = np.array(
            [
                [1.0, -1.0, 0.0, 0.0, 0.0, 0.0],
                [2.0, 2.0, 2.0, 0.0, 0.0, 0.0],
                [0, 0, 0, 0, 1.0, 0],
                [0.0, 0.0, 3.0, 0.0, 0.0, 0.0],
            ]
        ).T
        p, z, op, sh = opening.damage_components(stress, 1.0, 2.0)
        assert_allclose(p, [1, 2, 1, 3], atol=1e-7)
        assert_allclose(z, [1, 4, 2 * 3**0.5, 6], atol=1e-7)
        assert_allclose(op, [0, 2, 0, 3])
        assert_allclose(sh, [0, 0, 1, 0])
        self.assertEqual(opening.damage_components(stress, -1.0, 2.0)[0, 1], 0.0)

    def test_principal_random_rotation(self):
        a = np.random.default_rng(116).normal(size=(100, 3, 3))
        a = a + a.transpose(0, 2, 1)
        s = a[:, [0, 1, 2, 0, 0, 1], [0, 1, 2, 1, 2, 2]].T
        for sign in (-1.0, 1.0):
            p = opening.damage_components(s, sign, 51 / 35)[0]
            assert_allclose(p, np.maximum(np.linalg.eigvalsh(a * sign)[:, -1], 0), atol=1e-11)

    def test_smallest_volume_tail(self):
        vals = np.array([4.0, 19.0, 1.0, 3.0])
        w = np.array([0.8, 0.2, 98.0, 1.0])
        q, r, mean = opening.upper(vals, w, 1.0)
        assert_allclose([q, r, mean], [3.0, 19.0, 7.0])
        self.assertAlmostEqual(opening.upper(vals, w, 0.5)[-1], 10.0)
        with self.assertRaises(AssertionError):
            opening.upper(vals, w, 120.0)

    def test_uniform_occupancy_rescales_load(self):
        r = dict(ax=1.0, bend=1.0)
        for prefix in ("a_", "b_"):
            r.update(
                {
                    prefix + k: 1.0
                    for k in ("q95", "q99", "q999", "peak", "layer", "principal", "center")
                }
            )
        s = dict(r, ax=0.7, bend=0.4, b_principal=2.0)
        out = compare(s, r)
        assert_allclose([out[k] for k in ("a_q99", "b_q99", "b_principal")], [0.7, 0.4, 0.2])

    def test_slit_alignment_and_symmetry(self):
        for s, d, axis in (("top", "base", 0), ("side_a", "side_b", 1)):
            a = slit.interface(self.shape, self.step, s, 0.4)
            b = slit.interface(self.shape, self.step, d, 0.4)
            np.testing.assert_array_equal(a, np.flip(b, axis=axis))
        with self.assertRaises(AssertionError):
            slit.tip(self.shape, self.step, "side_a", 0.3)

    def test_crack_reduces_or_preserves_stiffness(self):
        rho = np.ones(self.shape)
        q = []
        for d in (0.0, 0.2, 0.4):
            _, _, k = slit.solve_direct(rho, self.step, "top", d)
            q.append(k)
        dif = np.diff(np.stack(q), axis=0)
        self.assertLessEqual(dif.max(), 1e-10)
        self.assertGreater(slit.drive(q[0][0], q[-1][0], 0.64), 0)
        self.assertAlmostEqual(slit.drive(4, 2, 2), 0.0625)


if __name__ == "__main__":
    unittest.main()
