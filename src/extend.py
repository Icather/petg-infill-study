"""Exploratory expansion separate from the original factorial and repeatability sets."""

import argparse
import itertools
from pathlib import Path
from slice_cases import DENSITY, PATTERNS, WALLS, profile, run, key

MORE = ["triangles", "honeycomb", "crosshatch", "3dhoneycomb", "hilbertcurve"]


def expanded():
    for s in ("beam", "thin"):
        for w, d, a in itertools.product(range(2, 9), sorted({8, *range(5, 76, 5)}), PATTERNS):
            if w not in WALLS or d not in DENSITY:
                yield s, w, d, a, 1
        for w in (7, 8):
            yield s, w, 100, "zig-zag", 1
        for w, d, a in itertools.product(WALLS, DENSITY, MORE):
            yield s, w, d, a, 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--exe", type=Path, required=True)
    ap.add_argument("--cache", type=Path, required=True)
    ap.add_argument("--shard", type=int, default=0)
    ap.add_argument("--parts", type=int, default=1)
    args = ap.parse_args()
    assert 0 <= args.shard < args.parts
    pool = list(expanded())[args.shard :: args.parts]
    print(len(pool), "cases", flush=True)
    args.cache.mkdir(exist_ok=True, parents=True)
    cfg = profile(args.exe.resolve())
    failed = []
    for c in pool:
        try:
            run(args.exe.resolve(), args.cache, cfg, c)
        except Exception as e:
            print("ERROR", key(c), repr(e), flush=True)
            failed.append(key(c))
    if failed:
        raise SystemExit(str(failed))


if __name__ == "__main__":
    main()
