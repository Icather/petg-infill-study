"""Exercise cost witnesses, strict comparisons, interpolation and interval-censored scoring."""

import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import physical_v2 as phys
from all_patterns import LABELS
from dense_cases import SHAPES
from guard import certify
from matches import match
from onewall import ACCEPTED
from rank import tag
from study import Study, setting_from_label


def toy(cost):
    x = Study.__new__(Study)
    x.n = len(cost)
    x.d = np.array([5, 6, 7, 10, 11, 12, 13, 14, 15])[: x.n]
    x.w = np.full(x.n, 3, dtype=int)
    x.keys = [(int(w), int(d), "zig-zag") for w, d in zip(x.w, x.d)]
    x.loc = {k: i for i, k in enumerate(x.keys)}
    x.cost = np.array(cost, dtype=float)
    x.roof = np.ones(x.n, dtype=bool)
    x.s = np.ones_like(x.cost)
    x.minimum = x.s.min(axis=1)
    x.scores = {c: x.s for c in ("q99", "q95", "q999", "principal", "center", "layer")}
    return x


class Inference(unittest.TestCase):
    def test_identifiers(self):
        for p in LABELS:
            for k in ((1, 3, p), (4, 14, p), (8, 100, p)):
                self.assertEqual(setting_from_label(tag(k)), k)
        self.assertEqual(len(set(ACCEPTED)), 6)
        self.assertEqual(len(LABELS), 22)
        self.assertEqual(SHAPES, ("beam", "thin"))

    def test_interpolates_only_adjacent_integers(self):
        st = toy([[12, 7, 11, 1], [15, 5, 11, 2], [19, 8, 8, 3], [22, 15, 12, 4], [25, 8, 16, 6]])
        idx = np.arange(st.n)
        x = np.array([0.7, 0.9, 0.7, 0.9, 0.93])
        res = match(st, idx, x, 0.8, 0, True)
        self.assertEqual(res["crossings"], 2)
        self.assertAlmostEqual(res["interp_seconds"], 13.5)
        self.assertAlmostEqual(res["interp_density"], 5.5)
        self.assertEqual(res["fast_seconds"], 15)
        self.assertEqual(res["near"], 0)
        self.assertEqual(match(st, idx, x, 1.0, 1, True)["meets"], 0)
        self.assertEqual(match(st, idx, x, 0.8, 1, False)["crossings"], 0)
        st.w[1] = 7
        self.assertEqual(match(st, idx, x, 0.8, 1, True)["crossings"], 0)

    def test_scatter_includes_below_threshold_without_calling_it_a_pass(self):
        st = toy([[21, 4, 27, 7], [25, 3, 18, 8]])
        x = np.array([0.799, 0.801])
        res = match(st, np.arange(2), x, 0.8, 0, True)
        self.assertEqual(res["near"], 2)
        self.assertEqual(res["meets"], 1)
        self.assertEqual(res["fast_name"], tag(st.keys[1]))
        self.assertEqual(res["fast_near_name"], tag(st.keys[0]))

    def test_cost_ties_use_average_then_setting(self):
        st = toy([[10, 13, 10, 13], [12, 13, 10, 10], [12, 13, 10, 10], [18, 10, 15, 14]])
        ordered = st.order(st.roof)
        self.assertEqual([v[0] for v in ordered[:3]], [1, 2, 0])
        self.assertAlmostEqual(ordered[0][1], 0.3)

    def test_witness_certificate_equals_exhaustive_filter(self):
        class Trial:
            op = None

            def __init__(self, valid):
                self.tested = {}
                self.valid = valid

            def eligible(self, l, i):
                self.tested[l, i] = bool(self.valid[i])
                return self.tested[l, i]

        rng = np.random.default_rng(118)
        for _ in range(80):
            st = toy(rng.integers(4, 23, size=(8, 4)))
            valid = rng.uniform(size=8) > 0.55
            st.roof = rng.uniform(size=8) > 0.2
            selected = st.order(valid & st.roof, front=False)
            q = certify(st, 0, Trial(valid))
            if selected:
                self.assertEqual(q["setting"], tag(st.keys[selected[0][0]]))
                self.assertAlmostEqual(q["cost_excess"], selected[0][1])
                for col in ("beam_seconds", "beam_grams", "thin_seconds", "thin_grams"):
                    self.assertTrue(valid[st.loc[setting_from_label(q["witness_" + col])]])
            else:
                self.assertEqual(q["status"], "empty")


class PhysicalPlan(unittest.TestCase):
    def cell(self, lo, hi, state="interval", notes=""):
        return dict(id="A", state=state, last_clear_N=str(lo), first_visible_N=str(hi), notes=notes)

    def test_censoring(self):
        fixed = self.cell(20, 23)
        self.assertEqual(phys.compare(fixed, self.cell(24, "", "right")), "clear_win")
        self.assertEqual(phys.compare(fixed, self.cell(23, 27)), "unclear")
        self.assertEqual(phys.compare(fixed, self.cell(12, 18)), "clear_loss")
        self.assertEqual(phys.compare(fixed, self.cell(0, "", "invalid", "grip")), "unclear")
        self.assertEqual(phys.compare(fixed, self.cell(22, 24), 0.95), "clear_win")

    def test_range_validation(self):
        for row in (
            self.cell("-1", "21"),
            self.cell(10, 2),
            self.cell(20, 21, "right"),
            self.cell("nan", 20),
            self.cell(1, "inf"),
            self.cell(9, 11, "invalid"),
        ):
            with self.assertRaises(ValueError):
                phys.bounds(row)

    def test_strict_and_blind(self):
        arms = {k: phys.QUICK[k] for k in ("comparison", "reference")}
        plan = phys.design(arms, 6)
        self.assertEqual(len(plan), 72)
        form = phys.blank(plan)
        self.assertTrue(all("arm" not in r and "setting" not in r and not r["state"] for r in form))
        groups = {row["id"]: row["arm"] for row in plan}
        for r in form:
            lo = 15 if groups[r["id"]] == "reference" else 20
            r.update(state="interval", last_clear_N=str(lo), first_visible_N=str(lo + 1))
        res = phys.adjudicate(plan, form)
        self.assertEqual(len(res), 12)
        self.assertTrue(all(r["wins"] == 6 and abs(r["p_one_sided"] - 2**-6) < 1e-12 for r in res))
        with self.assertRaises(ValueError):
            phys.adjudicate(plan, form[:-1])
        with self.assertRaises(ValueError):
            phys.adjudicate(plan, form + [form[0]])

    def test_pilot_is_not_confirmation(self):
        quick = phys.design(phys.QUICK, 3, True)
        self.assertEqual(len(quick), 9)
        self.assertTrue(all(r["thickness"] == 6 for r in quick))
        with self.assertRaises(ValueError):
            phys.adjudicate(quick, phys.blank(quick))


if __name__ == "__main__":
    unittest.main()
