"""Matched 2, 4, 6, 8 wall runs. Separate added wall and displaced infill costs."""

import argparse
import itertools
from pathlib import Path

from build import read
from paths import writecsv
from size_check import EDGES, LAYERS, check
from slice_cases import ROOT, SHAPES, key, profile, run

SHAPES_W = ("short40", "short160")
COUNTS = (2, 4, 6, 8)
PROPORTIONS = (15, 25, 30, 50)
STYLES = ("grid", "zig-zag", "triangles", "hilbertcurve")


def design():
    for s, w in itertools.product(SHAPES_W, COUNTS):
        yield s, w, 0, "grid", 1
        for d, p in itertools.product(PROPORTIONS, STYLES):
            yield s, w, d, p, 1


def slice_all(exe, cache):
    base = profile(exe)
    base.update(top_shell_layers="0", bottom_shell_layers="1", top_one_wall_type="not apply")
    cache.mkdir(parents=True, exist_ok=True)
    data = []
    for c in design():
        s, w = c[:2]
        if w == 6:
            continue
        SHAPES[s] = (EDGES[s], EDGES[s], (LAYERS[s] + 1) / 5)
        run(exe, cache, base, c)
        data.append(check(cache, c))
    assert len(data) == 102
    writecsv(ROOT / "data/slice/walls.csv", data)


def analyze():
    data = read("data/slice/size_check.csv") + read("data/slice/walls.csv")
    pool = {r["case"]: r for r in data}
    assert len(data) == len(pool)
    table = {(s, w, d, p): pool[key((s, w, d, p, 1))] for s, w, d, p, _ in design()}
    assert all(int(r["internal_layers"]) == 50 for r in table.values())
    out, pairs = [], []
    for s, w, d, p in itertools.product(SHAPES_W, COUNTS, PROPORTIONS, STYLES):
        a = table[s, w, d, p]
        h = table[s, w, 0, "grid"]
        a0 = table[s, 2, d, p]
        h0 = table[s, 2, 0, "grid"]
        t, b, t0, b0 = (int(r["seconds"]) for r in (a, h, a0, h0))
        m, mb, m0, mb0 = (round(100 * float(r["grams"])) for r in (a, h, a0, h0))
        out.append(
            dict(
                shape=s,
                walls=w,
                density=d,
                pattern=p,
                seconds=t,
                grams=m / 100,
                hollow_s=b,
                hollow_g=mb / 100,
                hollow_pct=round(100 * b / t, 4),
                net_s_layer=(t - b) / 50,
                net_g_layer=(m - mb) / 5000,
                total_change_s=t - t0,
                hollow_change_s=b - b0,
                net_change_s=(t - b) - (t0 - b0),
                total_change_g=(m - m0) / 100,
                hollow_change_g=(mb - mb0) / 100,
                net_change_g=((m - mb) - (m0 - mb0)) / 100,
            )
        )
        if p == "grid":
            times = {q: int(table[s, w, d, q]["seconds"]) for q in STYLES}
            lo, hi = sorted([times["grid"], times["hilbertcurve"]])
            pairs.append(
                dict(
                    shape=s,
                    walls=w,
                    density=d,
                    **{q + "_s_layer": (tq - b) / 50 for q, tq in times.items()},
                    **{q + "_between": int(lo < times[q] < hi) for q in ("zig-zag", "triangles")},
                )
            )
    writecsv(ROOT / "results/walls.csv", out)
    writecsv(ROOT / "results/wall_pairs.csv", pairs)
    for sel in (None, 25):
        subset = [r for r in pairs if sel is None or r["density"] == sel]
        print(
            sel,
            len(subset),
            {k: sum(r[k + "_between"] for r in subset) for k in ("triangles", "zig-zag")},
        )
    for r in out:
        if r["pattern"] == "grid" and r["density"] == 15:
            print(r["shape"], r["walls"], r["seconds"], r["hollow_s"], r["net_change_s"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--exe", type=Path)
    parser.add_argument("--cache", type=Path)
    args = parser.parse_args()
    if bool(args.exe) != bool(args.cache):
        parser.error("Use --exe together with --cache")
    if args.exe:
        slice_all(args.exe.resolve(), args.cache.resolve())
    analyze()
