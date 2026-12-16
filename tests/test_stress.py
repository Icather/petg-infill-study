"""Independent cost, screening and balance checks for the supplementary exercises."""

from collections import Counter
from itertools import product
from pathlib import Path
import sys
import unittest

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from build import read
from finalize import HOLD, setting
from fine_rank import combined, full_fields
from pilot import matched, BLANKS
from rank import BASELINES, FIELDS, LEVELS, SH, tag
from slice_cases import key
from walls import design


class CostChanges(unittest.TestCase):
    def test_wall_factorial(self):
        original = read("data/slice/size_check.csv")
        x = read("data/slice/walls.csv")
        self.assertEqual(len(x), 102)
        self.assertEqual({r["case"] for r in x}, {key(c) for c in design() if c[1] != 6})
        self.assertTrue({r["case"] for r in x}.isdisjoint(r["case"] for r in original))
        ref = {r["case"]: r for r in original + x}
        out = read("results/walls.csv")
        self.assertEqual(len(out), 128)
        seen = set()
        for row in out:
            w, d, p = setting(row)
            shape = row["shape"]
            seen.add((shape, w, d, p))
            actual = ref[key((shape, w, d, p, 1))]
            base = ref[key((shape, 2, d, p, 1))]
            empty = ref[key((shape, w, 0, "grid", 1))]
            self.assertEqual(int(actual["sparse_layers"]), 50)
            self.assertEqual(int(empty["sparse_layers"]), 0)
            for name, unit in [("seconds", "s"), ("grams", "g")]:
                change = float(actual[name]) - float(base[name])
                self.assertAlmostEqual(change, float(row["total_change_" + unit]))
                self.assertAlmostEqual(
                    change, float(row["hollow_change_" + unit]) + float(row["net_change_" + unit])
                )
                self.assertAlmostEqual(
                    float(actual[name]) - float(empty[name]),
                    50 * float(row["net_" + unit + "_layer"]),
                )
        self.assertEqual(len(seen), 128)
        paired = read("results/wall_pairs.csv")
        self.assertEqual(len(paired), 32)
        for row in paired:
            low, high = sorted([float(row[i + "_s_layer"]) for i in ("grid", "hilbertcurve")])
            for name in ("triangles", "zig-zag"):
                self.assertEqual(
                    low < float(row[name + "_s_layer"]) < high, bool(int(row[name + "_between"]))
                )

    def test_cooling_control(self):
        from cooling import design as cooling_design, no_cooling

        base = {
            r["case"]: r
            for name in ["walls", "size_check"]
            for r in read("data/slice/" + name + ".csv")
        }
        new = {r["case"]: r for r in read("data/slice/cooling.csv")}
        checks = read("results/cooling.csv")
        self.assertEqual(len(new), 48)
        self.assertEqual(len(checks), 48)
        self.assertEqual(set(new), {key(no_cooling(c)) for c in cooling_design()})
        for c, r in zip(cooling_design(), checks):
            a = base[key(c)]
            b = new[key(no_cooling(c))]
            self.assertNotEqual(a["config_sha256"], b["config_sha256"])
            self.assertEqual(int(a["seconds"]) - int(b["seconds"]), int(r["on_minus_off_s"]))
            self.assertAlmostEqual(
                float(a["grams"]) - float(b["grams"]), float(r["on_minus_off_g"])
            )
            self.assertEqual(a["sparse_layers"], b["sparse_layers"])
        matched = read("results/cooling_pairs.csv")
        regular = [r for r in read("results/wall_pairs.csv") if r["density"] == "25"]
        self.assertEqual(len(matched), 8)
        for a, b in zip(matched, regular):
            for p in ("triangles", "zig-zag"):
                self.assertEqual(a["on_" + p + "_between"], b[p + "_between"])

    def test_two_pilot_schedules(self):
        m, b = matched()
        self.assertEqual(len(m), 12)
        self.assertEqual(len(read("protocols/pilot.csv")), 45)
        self.assertEqual(set(Counter(r["setting"] for r in m).values()), {3})
        self.assertEqual({r["id"] for r in b}, {r["id"] for r in m})
        self.assertEqual(
            [x["setting"] for x in m], [r["setting"] for r in read("protocols/matched.csv")]
        )
        self.assertTrue(all(not r[k] for r in read("protocols/matched-blank.csv") for k in BLANKS))
        self.assertTrue(
            {r["id"] for r in b}.isdisjoint(r["id"] for r in read("protocols/pilot.csv"))
        )

    def test_post_selection(self):
        g = combined()
        fields, spans = full_fields(g)
        final = {r["level"]: setting(r) for r in read("results/final.csv")}
        tables = read("results/stress.csv")
        self.assertEqual(len(tables), 18)
        broad = [
            r
            for name in ("footprint", "extra_tops", "stress_tops")
            for r in read("data/slice/" + name + ".csv")
        ]
        self.assertEqual(len(broad), len({r["case"] for r in broad}))
        by_key = {(setting(r), r["shape"]): r for r in broad}
        checked = {setting(r) for r in broad}
        self.assertEqual(len(checked) * 3, len(broad))
        for r in broad:
            ref = by_key[BASELINES[0], r["shape"]]
            self.assertAlmostEqual(float(r["D99_cap"]), float(ref["D99"]) + 0.15)
            self.assertAlmostEqual(float(r["gap_cap"]), float(ref["max_gap_mm"]) + 0.2)
            self.assertEqual(
                bool(int(r["eligible"])),
                float(r["D99"]) <= float(r["D99_cap"])
                and float(r["max_gap_mm"]) <= float(r["gap_cap"]),
            )
        ok = {k for k in checked if all(by_key[k, s]["eligible"] == "1" for s in HOLD)}
        costs = {k: np.array([g[k][s][f] for s in SH for f in FIELDS]) for k in g}
        valid0 = {
            level: {setting(r) for r in read("results/fine_feasible.csv") if r["level"] == level}
            for level in LEVELS
        }
        for r in tables:
            level, scenario = r["level"], r["scenario"]
            i = LEVELS.index(level)
            if scenario.startswith("structure_"):
                scale = float(scenario.split("_")[-1])
                self.assertNotEqual(i, 0)
                ref = BASELINES[i]
                n = 1 if i == 1 else 2
                valid = {
                    k
                    for k in g
                    if (
                        (fields[k][..., :n] + 1e-9 >= fields[ref][..., :n] * scale).all()
                        and (spans[k] <= spans[BASELINES[0]] + 0.2).all()
                        and all(g[k][s]["d99"] <= g[BASELINES[0]][s]["d99"] + 0.15 for s in SH)
                        and all(
                            g[k][s][m + str(j)] + 1e-8 >= g[ref][s][m + str(j)] * scale
                            for s, m, j in product(SH, "AW"[:n], range(3))
                        )
                    )
                }
            else:
                valid = valid0[level].copy()
                if scenario == "exclude_reference":
                    valid.discard(BASELINES[i])
                if scenario == "exclude_winner":
                    valid.discard(final[level])
            self.assertEqual(len(valid), int(r["initial_feasible"]))
            allowed = valid & ok
            prices = np.stack([costs[k] for k in allowed])
            for k in valid - checked:
                self.assertTrue(
                    np.any((prices <= costs[k]).all(axis=1) & (prices < costs[k]).any(axis=1))
                )
            baseline = prices.min(axis=0)

            def rank(k):
                a = costs[k] / baseline - 1
                return a.max(), a.mean(), k

            win = min(allowed, key=rank)
            self.assertEqual(tag(win), r["winner"])
            self.assertAlmostEqual(rank(win)[0], float(r["score"]), places=7)
            if scenario == "baseline":
                self.assertEqual(win, final[level])
                expected = {k for k in valid if (costs[k] <= 1.02 * costs[win] + 1e-9).all()}
                self.assertTrue(expected <= checked)
                near = [q for q in read("results/near.csv") if q["level"] == level]
                self.assertEqual({q["setting"] for q in near}, {tag(k) for k in expected})
                self.assertEqual(
                    {q["setting"] for q in near if q["passed"] == "1"},
                    {tag(k) for k in expected & ok},
                )


if __name__ == "__main__":
    unittest.main()
