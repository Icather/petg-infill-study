"""Regression checks for fixed-endpoint spacing. The exhaustive witness uses scalar Python."""

import csv
import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import spacing as s


def read_table(name):
    with (s.OUT / name).open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


class Spacing(unittest.TestCase):
    def test_progress_has_no_clipping(self):
        x = np.array([[2.0, 5.0], [1.0, 9.0], [4.0, 7.0]])
        np.testing.assert_allclose(s.progress(x, 0, 2), [[0, 0], [-0.5, 2], [1, 1]])
        for upper in ([2, 7], [4, 4], [4, np.nan]):
            with self.assertRaises(ValueError):
                s.progress(np.array([[2, 5], upper]), 0, 1)

    def test_invalid_inputs(self):
        with self.assertRaises(ValueError):
            s.unique([dict(case="duplicate")] * 2)
        with self.assertRaises(ValueError):
            s.ranking(np.array([[1 / 3]]), np.array([False]), 1 / 3)

    def test_mask_minimax_ties(self):
        u = np.array([[0.3, 0.4], [0.25, 0.25], [0.25, 0.25], [0.35, 0.35]])
        # Target .25, perfect observations excluded. .3/.4 loses on the worse coordinate.
        self.assertEqual(s.ranking(u, np.array([1, 0, 0, 1], bool), 0.25)[0][1], 3)
        self.assertEqual([i for loss, i in s.ranking(u, [True] * 4, 0.25)], [1, 2, 3, 0])

    def test_scalar_rebuild_every_rank(self):
        table = read_table("screen_pairs.csv")
        scores = read_table("spacing_ranking.csv")
        dct = {r["setting"]: r for r in table}
        fields = [
            k
            for k in table[0]
            if k.startswith(("beam_", "thin_"))
            and k.rsplit("_", 1)[-1] in {"a", "b", "p99", "p999", "ptail", "z99", "z999", "ztail"}
        ]
        self.assertEqual(len(fields), 40)
        low = dct["2w-04-crosszag"]
        high = dct["6w-100-concentric"]

        def scalar(r, t):
            return max(
                abs((float(r[k]) - float(low[k])) / (float(high[k]) - float(low[k])) - t)
                for k in fields
            )

        for tier, flag, expected in (
            (2, "pass_light", "4w-45-crosszag"),
            (3, "pass_general", "5w-60-concentric"),
        ):
            ranks = sorted(
                (scalar(r, (tier - 1) / 3), i, r["setting"])
                for i, r in enumerate(table)
                if int(r[flag])
            )
            self.assertEqual(ranks[0][2], expected)
            stored = [r for r in scores if int(r["tier"]) == tier]
            self.assertEqual(len(ranks), len(stored))
            for j, r in enumerate(stored):
                self.assertEqual(int(r["rank"]), j + 1)
                self.assertAlmostEqual(float(r["max_error"]), ranks[j][0], places=11)
                self.assertAlmostEqual(
                    scalar(dct[r["setting"]], (tier - 1) / 3), ranks[j][0], places=11
                )
            self.assertEqual({z[2] for z in ranks}, {r["setting"] for r in stored})

    def test_reversals_are_disclosed(self):
        def scan(t, m):
            return [r for r in read_table(t) if r["plan"] == m]

        self.assertEqual(sum(int(r["increasing"]) for r in scan("spacing_metrics.csv", "cost")), 38)
        self.assertEqual(
            sum(int(r["increasing"]) for r in scan("spacing_metrics.csv", "spacing")), 40
        )
        variants = scan("spacing_sensitivity.csv", "spacing")
        self.assertEqual(len(variants), 17)
        reversals = scan("spacing_exceptions.csv", "spacing")
        self.assertEqual(
            {(r["variant"], r["metric"]) for r in reversals},
            {
                ("xy02", "thin_" + face + "_" + tail)
                for face in ("x", "top")
                for tail in ("ptail", "ztail")
            },
        )
        self.assertTrue(all(int(r["increasing_p99"]) == 6 for r in variants))

    def test_released_ordering_and_diagnostic(self):
        rows = [r for r in read_table("spacing_sensitivity.csv") if r["plan"] == "checked"]
        self.assertEqual({r["variant"] for r in rows}, set(s.MODELS))
        self.assertTrue(all(int(r["increasing"]) == 40 for r in rows))
        self.assertTrue(all(float(r["min_ratio"]) > 1 for r in rows))
        self.assertEqual(min(rows, key=lambda r: float(r["min_ratio"]))["variant"], "penalty")
        self.assertEqual({r["light"] for r in rows}, {"3w-45-concentric"})
        self.assertEqual({r["general"] for r in rows}, {"5w-60-concentric"})

    def test_released_presets(self):
        import json

        from spacing_profiles import make

        for name, expected in zip(make().values(), s.FINAL, strict=True):
            cfg = json.loads(name)
            w, d, p = expected.split("-", 2)
            self.assertEqual(
                (cfg["wall_loops"], cfg["sparse_infill_density"], cfg["sparse_infill_pattern"]),
                (w[:-1], str(int(d)) + "%", p),
            )
            self.assertEqual(cfg["enable_support"], "0")
            self.assertEqual(cfg["type"], "process")
            self.assertEqual(cfg["compatible_printers"], ["Bambu Lab A1 0.4 nozzle"])


if __name__ == "__main__":
    unittest.main()
