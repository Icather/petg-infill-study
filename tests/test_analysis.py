"""Invariants for the archived experiment. Run from repository root with unittest."""

import csv
from collections import Counter
import math
import sys
from pathlib import Path
import unittest
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from slice_cases import design, key, BASELINES
from extend import expanded
from all_patterns import extra
from paths import indices, sections, support
from rank import dataset, assess, tag, LEVELS
from external import groups


def read(p):
    with (ROOT / p).open(encoding="utf8") as stream:
        return list(csv.DictReader(stream))


class Geometry(unittest.TestCase):
    def test_angles_and_boundary(self):
        # Filament length chosen to deposit 120 mm³ across 120 mm.
        e = 120 / (math.pi * 1.75**2 / 4)
        stroke = np.array([[-60, 0, 60, 0, e, 1]])
        m = sections(stroke, 0.2, 1)
        a, w = indices(m, 0, 0.2)
        self.assertAlmostEqual(a, 1)
        self.assertAlmostEqual(w, 0.2 / 6)
        np.testing.assert_allclose(m[:, :3], m[:, 3:])
        rev = sections(np.array([[60, 0, -60, 0, e, 1]]), 0.2, 1)
        np.testing.assert_allclose(m, rev)
        cross = sections(np.array([[0, -0.4, 0, 0.4, e, 1]]), 0.2, 1)
        self.assertAlmostEqual(cross[:, 0].sum() * 10, 120)
        self.assertAlmostEqual(cross[:, 3].sum(), 0)
        self.assertEqual(np.count_nonzero(cross[:, 0]), 1)

    def test_solid_rectangle(self):
        pitch = 0.2
        width = 24
        h = 12
        z = np.arange(60) * pitch + pitch / 2 - h / 2
        v = width * pitch
        a = np.array([v * 60, v * z.sum(), v * ((z * z).sum() + 60 * pitch**2 / 12)])
        m = np.tile(np.r_[a, a], (12, 1))
        for e in [0, 0.5, 1]:
            area, mod = indices(m, e, h)
            self.assertAlmostEqual(area, width * h)
            self.assertAlmostEqual(mod, width * h**2 / 6)

    def test_support(self):
        lines = np.array([[-60, y, 60, y] for y in range(-10, 11, 2)])
        q, m = support(lines)
        self.assertTrue(0.86 < q <= m < 0.9)


class Study(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.runs, cls.g = dataset()
        cls.u = {r["case"]: r for r in cls.runs}

    def test_full_enumeration(self):
        cases = list(design()) + list(expanded()) + list(extra())
        self.assertEqual(len(cases), 4976)
        self.assertEqual(len(self.runs), len(self.u))
        self.assertEqual(set(self.u), set(key(c) for c in cases))
        self.assertEqual(len(self.g), 2471)
        for c in cases:
            r = self.u[key(c)]
            self.assertEqual(
                (r["shape"], int(r["walls"]), int(r["density"]), r["pattern"], int(r["rep"])), c
            )
            self.assertLess(
                abs(float(r["grams"]) - float(r["model_filament_mm"]) * math.pi * 1.75**2 / 4 * 0.00125),
                0.011,
            )
            self.assertIn(r["warnings"], ("not_support_traditional_timelapse", ""))
            if c[0] == "block":
                continue
            self.assertEqual(int(r["sparse_layers"]), 50 if c[0] == "beam" else 20)
            self.assertLess(abs(float(r["extra_mm"]) - 21.743), 0.03)
            self.assertGreater(float(r["A0"]), 0)
            self.assertLessEqual(float(r["A0"]), float(r["A2"]))

    def test_repeatability(self):
        reps = read("results/repeatability.csv")
        self.assertEqual(len(reps), 28)
        for r in reps:
            self.assertEqual(int(r["dt_s"]), 0)
            self.assertEqual(float(r["dm_g"]), 0)
            self.assertEqual(int(r["same_paths"]), 1)

    def test_archived_moments(self):
        m = read("data/slice/moments.csv") + read("data/slice/e2_moments.csv")
        self.assertEqual(len(m), 12 * 4942)
        for i in range(0, len(m), 12):
            subset = m[i : i + 12]
            r = self.u[subset[0]["case"]]
            self.assertEqual([int(row["bin"]) for row in subset], list(range(12)))
            self.assertEqual(len(set(row["case"] for row in subset)), 1)
            moments = np.array(
                [[float(row[k]) for k in ["V0", "V1", "V2", "C0", "C1", "C2"]] for row in subset]
            )
            for j, e in enumerate([0, 0.5, 1]):
                a, s = indices(moments, e, 12 if r["shape"] == "beam" else 6)
                self.assertAlmostEqual(a, float(r["A" + str(j)]), places=5)
                self.assertAlmostEqual(s, float(r["W" + str(j)]), places=5)

    def test_ranking(self):
        sensitivity = read("results/sensitivity.csv")
        for i, l in enumerate(LEVELS):
            a = assess(self.g, i)
            self.assertIn(BASELINES[i], [t[0] for t in a])
            self.assertTrue(a[0][2])
            r = next(
                x
                for x in sensitivity
                if x["pool"] == "full" and x["scenario"] == "primary" and x["level"] == l
            )
            self.assertEqual(tag(a[0][0]), r["winner"])
            self.assertEqual(len(a), int(r["feasible"]))

    def test_external(self):
        rows = groups()
        self.assertEqual(Counter(t["OR"] for t in rows), {"X": 37, "Y": 37, "Z": 37})
        for o, y in zip("XYZ", [22.20, 32.91, 29.58]):
            self.assertAlmostEqual(np.mean([r["UTS"] for r in rows if r["OR"] == o]), y, places=2)
        self.assertEqual(len(read("data/external/reconstructed.csv")), 74)


if __name__ == "__main__":
    unittest.main()
