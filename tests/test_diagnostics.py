"""Independent reconstructions of the comparison and sensitivity tables."""

from collections import Counter
import unittest
import itertools
from pathlib import Path
import sys
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from rank import frontier_flags, assess, BASELINES, LEVELS, dataset, tag
from slice_cases import key
from angles import measure, features
from all_patterns import LABELS, DENSITIES
from roof import unsupported
from build import read
from size_check import design
from directions import load_fields, ratios


class Checks(unittest.TestCase):
    def test_frontier_against_brute_force(self):
        rng = np.random.default_rng(113)
        for n in (1, 4, 50, 130):
            costs = rng.integers(0, 5, size=(n, 4))
            slow = [not np.any((costs <= v).all(axis=1) & (costs < v).any(axis=1)) for v in costs]
            self.assertEqual(frontier_flags(costs), slow)

    def test_bridging_continuity(self):
        under = np.array([[-5, -4, -5, 4], [5, -4, 5, 4]])
        continuous = np.array([[-5, 0, 1, 0], [1, 0, 5, 0]])
        separated = np.array([[-5, 0, 1, 0], [1, 1, 5, 1]])
        self.assertAlmostEqual(unsupported(under, continuous, 0.05)[0], 9.10)
        self.assertAlmostEqual(unsupported(under, separated, 0.05)[0], 5.55)
        self.assertEqual(unsupported(continuous, continuous), (0.0, 0.0, 0.0))

    def test_angles(self):
        # Two equally long orthogonal deposits at the same height.
        lines = np.array([[-5, 0, 5, 0, 1.0, 1], [0, -5, 0, 5, 1.0, 1]])
        out = measure(lines, 0.2)
        results = features(out, 0.2)
        np.testing.assert_allclose(results[0], results[2])
        np.testing.assert_allclose(results[1], results[3])
        self.assertAlmostEqual(results[0, 0, 0] / results[1, 0, 0], 2, places=6)
        self.assertAlmostEqual(results[0, 2, 0] / results[1, 2, 0], 1)

    def test_direction_conservation(self):
        m = read("data/slice/moments.csv") + read("data/slice/e2_moments.csv")
        angles = read("data/slice/angles.csv")
        self.assertEqual(len(angles), 4942)
        self.assertTrue(all(m[12 * i]["case"] == r["case"] for i, r in enumerate(angles)))
        direct = np.array([[float(r[k]) for k in ("V0", "V1", "V2", "C0", "C1", "C2")] for r in m])
        orient = np.array(
            [[float(r[k]) for k in ("V0", "V1", "V2", "x0", "x1", "x2")] for r in angles]
        )
        np.testing.assert_allclose(
            direct.reshape(-1, 12, 6).mean(axis=1) / 24, orient, atol=1e-9, rtol=1e-9
        )
        # Sum of the four cos^4 terms is 3/2 for any direction in the plane.
        self.assertLess(max(float(r["Z0"]) for r in angles), 1e-7)
        for r in angles:
            if int(r["zero_xy"]):
                self.assertIn("lightning", r["case"])
            for i in "012":
                self.assertAlmostEqual(
                    sum(float(r[k + i]) for k in "xpyn"),
                    1.5 * (float(r["V" + i]) - float(r["Z" + i])),
                    places=9,
                )

    def test_baseline_and_sizes(self):
        rows = read("data/slice/size_check.csv")
        self.assertEqual(len(rows), 248)
        self.assertEqual({r["case"] for r in rows}, {key(c) for c in design()})
        allrows = {}
        for ref in ("runs", "e2", "block_check", "open_check", "size_check"):
            for r in read("data/slice/" + ref + ".csv"):
                self.assertEqual(r["warnings"], "not_support_traditional_timelapse")
                if r["case"] in allrows:
                    self.assertEqual(allrows[r["case"]], r["gcode_sha256"])
                allrows[r["case"]] = r["gcode_sha256"]
        self.assertEqual(len(allrows), 4976 + 248 + 3 + len(read("data/slice/block_check.csv")) - 6)
        hollow = {r["shape"]: int(r["seconds"]) for r in rows if r["density"] == "0"}
        for r in rows:
            self.assertEqual(int(r["delta_s"]), int(r["seconds"]) - hollow[r["shape"]])
            self.assertAlmostEqual(
                float(r["s_per_layer"]), float(r["delta_s"]) / int(r["internal_layers"]), places=3
            )
        for shape in ("short40", "short160"):
            self.assertEqual(sum(r["shape"] == shape for r in rows), 89)

    def test_matched_pairs(self):
        self.assertEqual(len(read("results/between.csv")), 224 * 20)
        self.assertEqual(len(read("results/size_between.csv")), 244)
        rows = read("results/between_summary.csv")
        self.assertEqual(len(rows), 20)
        for r in rows:
            self.assertEqual(int(r["n"]), 224)
            self.assertLessEqual(int(r["joint_all"]), int(r["joint_mid"]))
            self.assertLessEqual(int(r["joint_mid"]), int(r["seconds"]))
        self.assertEqual(
            {r["pattern"] for r in read("results/lopes.csv") if r["joint_both"] == "1"},
            {"triangles", "zig-zag"},
        )
        self.assertEqual(len(read("results/pattern_check.csv")), 3 * 14 * 4)

    def test_joint_selection(self):
        _, g = dataset()
        field, span = load_fields(g)
        self.assertEqual(
            set(g),
            set(itertools.product(range(2, 9), DENSITIES, LABELS))
            | {(a, 100, "zig-zag") for a in range(2, 9)},
        )
        d = read("results/directions.csv")
        for i, l in enumerate(LEVELS):
            v = ratios(field, i)
            allowed = {
                k
                for k in g
                if v[k].min() >= 1 - 1e-10 and (span[k] <= span[BASELINES[0]] + 0.2).all()
            }
            score = assess(g, i, candidates=allowed)
            self.assertIn(BASELINES[i], {k for k, s, f in score})
            answer = next(r for r in d if r["level"] == l and r["scenario"] == "joint")
            self.assertEqual(answer["winner"], tag(score[0][0]))
            self.assertEqual(int(answer["feasible"]), len(score))
            self.assertTrue(score[0][2])
            self.assertAlmostEqual(float(answer["score"]), score[0][1], places=7)

    def test_pilot_unmeasured(self):
        from pilot import plans, BLANKS

        p, b = plans()
        self.assertEqual(
            [str(x["setting"]) for x in p], [r["setting"] for r in read("protocols/pilot.csv")]
        )
        self.assertEqual(set(Counter((r["tier"], r["setting"]) for r in p).values()), {3})
        self.assertEqual({x["id"] for x in p}, {x["id"] for x in b})
        self.assertTrue(
            all(not r[k] for r in read("protocols/measurements-blank.csv") for k in BLANKS)
        )


if __name__ == "__main__":
    unittest.main()
