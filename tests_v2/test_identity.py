"""Check geometry equivalence without conflating equal grids and equal manufacturing costs."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from direct_output import header_duration
from identity_v2 import analyze
from lopes_density import BAR, PANEL, load
from lopes_density import analyze as lopes


def fake(lines):
    return {
        (2, d, "concentric"): {
            shape: dict(
                case=f"{d}-{shape}",
                gcode_sha256=f"{d}-{shape}",
                paths_sha256=p,
                encoded_sha256=m,
                seconds=str(s),
                grams="13",
            )
            for shape, (p, m, s) in zip(("beam", "thin"), item, strict=True)
        }
        for d, item in enumerate(lines, 1)
    }


class GeometryChecks(unittest.TestCase):
    def test_print_time_with_days(self):
        for field, seconds in (
            ("4d 7h 49m 28s", 373768),
            ("21h 15s", 75615),
            ("3m", 180),
            ("1d", 86400),
        ):
            self.assertEqual(header_duration("; total estimated time: " + field + "\n"), seconds)
        for bad in ("", "4 days", "1h7", "3x 1s", "1s 2d", "1m 4m"):
            with self.assertRaises(ValueError):
                header_duration("; total estimated time: " + bad + "\n")
        with self.assertRaises(ValueError):
            header_duration("model time: 4d")

    def test_two_shapes_required(self):
        data = fake([[("A", "A", 22), ("B", "B", 18)], [("A", "A", 22), ("C", "C", 18)]])
        tally, rows, _ = analyze(data, "main")
        self.assertEqual(len(rows), 4)
        self.assertTrue(all(r["scope"] == "beam" for r in rows))
        self.assertTrue(all(r["distinct"] == 2 for r in tally if r["scope"] == "pair"))

    def test_costs_can_differ_for_same_mesh(self):
        data = fake([[("A", "A", 22), ("B", "B", 18)], [("A", "A", 22), ("C", "B", 17)]])
        tally, _, _ = analyze(data, "main")
        r = next(x for x in tally if x["scope"] == "pair" and x["stage"] == "mesh")
        self.assertEqual((r["distinct"], r["different_paths"], r["different_seconds"]), (1, 1, 1))

    def test_equality_is_not_an_adjacent_plateau(self):
        a = [("A", "A", 22), ("B", "B", 18)]
        b = [("X", "X", 25), ("Y", "Y", 19)]
        t, _, _ = analyze(fake([a, b, a, a]), "main")
        r = next(x for x in t if x["scope"] == "pair" and x["stage"] == "deposited")
        self.assertEqual((r["adjacent_equal"], r["distinct"], r["max_group"]), (1, 2, 3))

    def test_false_match_with_changed_cost_does_not_pass_silently(self):
        data = fake([[("A", "A", 22), ("B", "B", 18)], [("A", "A", 22), ("B", "B", 17)]])
        with self.assertRaises(AssertionError):
            analyze(data, "main")

    def test_published_endpoints_and_panel_units(self):
        points, time = lopes(load(BAR), load(PANEL))
        self.assertEqual((len(points), len(time)), (20, 36))
        self.assertTrue(all(bool(r["minimum_kN"]) == (r["density"] < 25) for r in points))
        self.assertEqual(sum(float(r["difference_kN"] or 0) < 0 for r in points), 1)
        entries = [r for r in time if r["pattern"] in ("zig-zag", "triangles", "octagramspiral")]
        self.assertEqual(sum(r["strict_between"] for r in entries), 9)


if __name__ == "__main__":
    unittest.main()
