"""Check six-wall solid-pattern references on three closed, unequal-height footprints.

The 160 x 160 x 40 mm Hilbert case has a different CLI export route.
No coupon response is inferred from these panel costs.
"""

import argparse
import gzip
import json
import re
from pathlib import Path

from block_reference import SPEC, check
from build import read
from dense_cases import DATA, OUT
from direct_output import header_duration
from footprint import diagnose
from paths import writecsv
from slice_cases import BASELINES, SHAPES, key, profile, run, sha

SHAPES.update(small=(40, 40, 20), panel=(160, 80, 12))
FORMS = ("small", "panel", "block")
PATS = ("zig-zag", "concentric", "hilbertcurve")
FILE = DATA / "blocks_high.csv"


def generate(exe, cache):
    root = cache / "extra"
    check(exe, root, True)
    cfg = profile(exe)
    old = read("data/slice/footprint.csv")
    for s in FORMS:
        base = next(r for r in old if r["case"] == key((s, *BASELINES[0], 1)))
        for p in PATS:
            case = (s, 6, 100, p, 1)
            run(exe, root, cfg, case)
            path = root / key(case)
            item = json.loads(path.with_suffix(".json").read_text("utf8"))
            with gzip.open(path.with_suffix(".gz"), "rb") as f:
                raw = f.read()
            assert item["gcode_sha256"] == sha(raw)
            header = raw[:650].decode("utf8", "replace")
            assert header_duration(header) == item["seconds"]
            assert (
                float(re.search(r"total filament weight \[g\] : ([0-9.]+)", header)[1])
                == item["grams"]
            )
            assert item["transport"] == "direct_gcode" if case == SPEC else "transport" not in item
            item.update(diagnose(raw, s))
            del raw
            item.update(D99_cap=float(base["D99_cap"]), gap_cap=float(base["gap_cap"]))
            item.update(
                eligible=int(
                    item["D99"] <= item["D99_cap"] and item["max_gap_mm"] <= item["gap_cap"]
                )
            )
            print(
                item["case"],
                item["seconds"],
                item["grams"],
                item["D99"],
                item["max_gap_mm"],
                item["eligible"],
                flush=True,
            )
            yield item


def study(rows):
    assert len(rows) == 9
    data = {(r["shape"], r["pattern"]): r for r in rows}
    out = []
    for s in FORMS:
        x, y, z = SHAPES[s]
        h = data[s, "hilbertcurve"]
        for p in PATS:
            r = data[s, p]
            assert r["case"] == key((s, 6, 100, p, 1))
            assert r["shape"] == s and int(r["walls"]) == 6 and int(r["density"]) == 100
            assert (r["transport"] == "direct_gcode") == ((s, 6, 100, p, 1) == SPEC)
            sec = int(r["seconds"])
            grams = float(r["grams"])
            assert int(r["eligible"]) == int(
                float(r["D99"]) <= float(r["D99_cap"])
                and float(r["max_gap_mm"]) <= float(r["gap_cap"])
            )
            out.append(
                dict(
                    shape=s,
                    pattern=p,
                    length_mm=x,
                    width_mm=y,
                    height_mm=z,
                    seconds=sec,
                    grams=grams,
                    saved_s=int(h["seconds"]) - sec,
                    more_g=round(grams - float(h["grams"]), 2),
                    fraction_saved=1 - sec / int(h["seconds"]),
                    roof_ok=r["eligible"],
                )
            )
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--exe", type=Path)
    p.add_argument("--cache", type=Path)
    a = p.parse_args()
    if bool(a.exe) != bool(a.cache):
        p.error("Supply both --exe and --cache to regenerate")
    if a.exe:
        if a.cache.resolve().is_relative_to(DATA.parents[1]):
            p.error("Use an external cache")
        writecsv(FILE, list(generate(a.exe.resolve(), a.cache.resolve())))
    rows = study(read("data/v2/blocks_high.csv"))
    writecsv(OUT / "blocks_high.csv", rows)
    print("Nine solid infill controls", len(rows))


if __name__ == "__main__":
    main()
