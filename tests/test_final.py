"""Check both the statistical replay and the R2 partial-enumeration certificate."""

import unittest
import sys
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from build import read
from rank import SH, FIELDS, BASELINES, tag, LEVELS
from finalize import setting, HOLD
from fine import design
from fine_rank import combined, full_fields
from directions import ratios
from slice_cases import key


class Supplemental(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.g = combined()

    def test_local_cases(self):
        f = read("data/slice/fine.csv")
        self.assertEqual([key(c) for c in design()], [r["case"] for r in f])
        self.assertEqual(len(f), 1364)
        self.assertEqual(len(self.g), 3153)
        z = {r["case"] for r in f}
        self.assertTrue(
            z.isdisjoint(r["case"] for r in read("data/slice/e2.csv") + read("data/slice/runs.csv"))
        )
        for path in ("fine_angles", "fine_roof"):
            self.assertEqual(z, {r["case"] for r in read("data/slice/" + path + ".csv")})
        m = read("data/slice/fine_moments.csv")
        self.assertEqual(len(m), 12 * 1364)
        direct = np.array([[float(r[k]) for k in ("V0", "V1", "V2", "C0", "C1", "C2")] for r in m])
        orient = np.array(
            [
                [float(r[k]) for k in ("V0", "V1", "V2", "x0", "x1", "x2")]
                for r in read("data/slice/fine_angles.csv")
            ]
        )
        np.testing.assert_allclose(
            direct.reshape(-1, 12, 6).mean(axis=1) / 24, orient, atol=1e-9, rtol=1e-9
        )

    def test_fine_eligibility(self):
        f = read("results/fine_feasible.csv")
        field, spans = full_fields(self.g)
        for i, l in enumerate(LEVELS):
            ratio = ratios(field, i)
            valid = set()
            for k, v in self.g.items():
                if any(v[s]["d99"] > self.g[BASELINES[0]][s]["d99"] + 0.15 for s in SH):
                    continue
                if not (spans[k] <= spans[BASELINES[0]] + 0.2).all():
                    continue
                if i and ratio[k].min() < 1 - 1e-10:
                    continue
                if i and any(
                    v[s][m + str(j)] < self.g[BASELINES[i]][s][m + str(j)] - 1e-8
                    for s in SH
                    for m in ("A" if i == 1 else "AW")
                    for j in range(3)
                ):
                    continue
                valid.add(k)
            self.assertEqual(valid, {setting(r) for r in f if r["level"] == l})

    def test_verified_frontier_certificate(self):
        tests = read("data/slice/footprint.csv") + read("data/slice/extra_tops.csv")
        known = {}
        for r in tests:
            self.assertEqual(
                int(r["eligible"]),
                int(
                    float(r["D99"]) <= float(r["D99_cap"])
                    and float(r["max_gap_mm"]) <= float(r["gap_cap"])
                ),
            )
            known.setdefault(setting(r), []).append(r)
        self.assertTrue(all(sorted(r["shape"] for r in v) == sorted(HOLD) for v in known.values()))
        verified = {k for k, v in known.items() if all(r["eligible"] == "1" for r in v)}
        rejected = set(known) - verified
        rows = read("results/fine_feasible.csv")
        out = read("results/final.csv")

        def costs(k):
            return np.array([self.g[k][s][m] for s in SH for m in FIELDS])

        for i, l in enumerate(LEVELS):
            valid = {setting(r) for r in rows if r["level"] == l}
            candidates = valid & verified
            self.assertIn(setting(out[i]), candidates)
            prices = np.stack([costs(k) for k in candidates])
            minimum = prices.min(axis=0)
            for k in valid - set(known):
                c = costs(k)
                self.assertTrue(np.any((prices <= c).all(axis=1) & (prices < c).any(axis=1)), k)

            def rank(k):
                x = costs(k) / minimum - 1
                return (x.max(), x.mean(), k)

            winner = min(candidates, key=rank)
            self.assertEqual(tag(winner), out[i]["winner"])
            self.assertAlmostEqual(rank(winner)[0], float(out[i]["score"]), places=7)
            self.assertEqual(len(valid & rejected), int(out[i]["confirmed_rejected"]))

    def test_distinct_slices(self):
        records = {}
        for stem in [
            "runs",
            "e2",
            "fine",
            "open_check",
            "size_check",
            "block_check",
            "footprint",
            "extra_tops",
            "stress_tops",
            "walls",
            "cooling",
        ]:
            for r in read("data/slice/" + stem + ".csv"):
                name = r["case"]
                if name in records:
                    self.assertEqual(records[name], r["gcode_sha256"])
                records[name] = r["gcode_sha256"]
        self.assertEqual(len(records), 6306 + 28 + 401 + 121)
        self.assertEqual(len(read("data/external/reconstructed.csv")), 74)


if __name__ == "__main__":
    unittest.main()
