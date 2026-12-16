"""Paired, offline-only cooling slowdown ablation. Keep production settings unchanged."""

import argparse
from itertools import product
from pathlib import Path
from build import read
from paths import writecsv
from size_check import EDGES, LAYERS, check
from slice_cases import ROOT, SHAPES, key, profile, run
from walls import SHAPES_W, COUNTS, STYLES


def design():
    for s, w in product(SHAPES_W, COUNTS):
        yield s, w, 0, "grid", 1
        yield s, w, 15, "grid", 1
        for p in STYLES:
            yield s, w, 25, p, 1


def no_cooling(c):
    return (c[0].replace("short", "cool"), *c[1:])


def slice_all(exe, cache):
    base = profile(exe)
    assert base["slow_down_for_layer_cooling"] == ["1"]
    assert base["slow_down_layer_time"] == ["12"] and base["slow_down_min_speed"] == ["10"]
    base.update(
        top_shell_layers="0",
        bottom_shell_layers="1",
        top_one_wall_type="not apply",
        slow_down_for_layer_cooling=["0"],
    )
    cache.mkdir(parents=True, exist_ok=True)
    out = []
    for c in design():
        off = no_cooling(c)
        s = off[0]
        e = EDGES[c[0]]
        LAYERS[s] = 50
        SHAPES[s] = (e, e, 10.2)
        run(exe, cache, base, off)
        out.append(check(cache, off))
    writecsv(ROOT / "data/slice/cooling.csv", out)


def analyze():
    src = {
        r["case"]: r
        for fn in ["size_check", "walls", "cooling"]
        for r in read("data/slice/" + fn + ".csv")
    }
    paired = []
    patterns = []
    for c in design():
        on, off = src[key(c)], src[key(no_cooling(c))]
        assert on["config_sha256"] != off["config_sha256"]
        assert int(on["internal_layers"]) == int(off["internal_layers"]) == 50
        assert on["sparse_layers"] == off["sparse_layers"]
        sec, secs = int(on["seconds"]), int(off["seconds"])
        assert all(on[k] == off[k] for k in ("walls", "density", "pattern"))
        s, w, d, p, _ = c
        paired.append(
            dict(
                shape=s,
                walls=w,
                density=d,
                pattern=p,
                on_s=sec,
                off_s=secs,
                on_minus_off_s=sec - secs,
                on_g=on["grams"],
                off_g=off["grams"],
                on_minus_off_g=round(float(on["grams"]) - float(off["grams"]), 2),
            )
        )
    for s, w in product(SHAPES_W, COUNTS):
        sel = {
            r["pattern"]: r
            for r in paired
            if r["shape"] == s and r["walls"] == w and r["density"] == 25
        }
        x = dict(shape=s, walls=w, density=25)
        for option in ("on", "off"):
            col = option + "_s"
            t = {p: int(sel[p][col]) for p in STYLES}
            for p in ("triangles", "zig-zag"):
                x[option + "_" + p + "_minus_grid_s"] = t[p] - t["grid"]
                a, b = sorted([t["grid"], t["hilbertcurve"]])
                x[option + "_" + p + "_between"] = int(a < t[p] < b)
        patterns.append(x)
    assert len(paired) == 48
    writecsv(ROOT / "results/cooling.csv", paired)
    writecsv(ROOT / "results/cooling_pairs.csv", patterns)
    for s in SHAPES_W:
        v = [r["on_minus_off_s"] for r in paired if r["shape"] == s]
        print(s, min(v), max(v), sum(x != 0 for x in v))
    print("max |grams difference|", max(abs(r["on_minus_off_g"]) for r in paired))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--exe", type=Path)
    parser.add_argument("--cache", type=Path)
    args = parser.parse_args()
    if bool(args.exe) != bool(args.cache):
        parser.error("Use --exe and --cache together")
    if args.exe:
        slice_all(args.exe.resolve(), args.cache.resolve())
    analyze()
