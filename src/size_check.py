"""Post hoc open-shell experiments. Compare within a footprint and layer count."""

from pathlib import Path
import argparse
import gzip
import hashlib
import itertools
import json
import re
import time

from slice_cases import ROOT, profile, run, key, SHAPES, PATTERNS
from extend import MORE
from all_patterns import LABELS
from paths import writecsv

LAYERS = {"smallopen": 90, "open": 190, "short40": 50, "short160": 50}
EDGES = {"smallopen": 40, "open": 160, "short40": 40, "short160": 160}


def design():
    # Retried large cases serially with a working-set cap on two child jobs.
    for geo in LAYERS:
        yield geo, 6, 0, "grid", 1
        patterns = list(LABELS) if geo.startswith("short") else PATTERNS + MORE
        for d, p in itertools.product([15, 25, 30, 50], patterns):
            # Extra 25% study to match Lopes Fig. 5, selected after digitization.
            if (
                d == 25
                and not geo.startswith("short")
                and p not in ("grid", "hilbertcurve", "zig-zag", "triangles")
            ):
                continue
            yield geo, 6, d, p, 1


def check(cache, case):
    geo, _, d, _, _ = case
    count = LAYERS[geo]
    record = json.loads((cache / (key(case) + ".json")).read_text())
    digest = hashlib.sha256()
    # Count actual layers with sparse paths. Some algorithms need a roof.
    markers = [
        b"; CHANGE_LAYER",
        b"; FEATURE: Outer wall",
        b"; FEATURE: Inner wall",
        b"; FEATURE: Sparse infill",
    ]
    pattern = re.compile(b"|".join(markers))
    layers = [set(), set(), set(), set()]
    layer = 0
    trailing = b""
    with gzip.open(cache / (key(case) + ".gz"), "rb") as stream:
        while data := stream.read(1 << 20):
            digest.update(data)
            blob = trailing + data
            for m in pattern.finditer(blob):
                if m.end() <= len(trailing):
                    continue
                ix = markers.index(m[0])
                if ix == 0:
                    layer += 1
                layers[ix].add(layer)
            trailing = blob[-64:]
    assert digest.hexdigest() == record["gcode_sha256"]
    assert layer == count + 1 and layers[1] == layers[2] == layers[0], (layer, case)
    assert d or not layers[3]
    record.update(internal_layers=count, sparse_layers=len(layers[3]))
    return record


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--exe", type=Path, required=True)
    p.add_argument("--cache", type=Path, required=True)
    args = p.parse_args()
    args.cache.mkdir(exist_ok=True, parents=True)
    exe = args.exe.resolve()
    base = profile(exe)
    base.update(top_shell_layers="0", bottom_shell_layers="1", top_one_wall_type="not apply")
    for g, n in LAYERS.items():
        SHAPES[g] = (EDGES[g], EDGES[g], (n + 1) / 5)
    out = []
    errors = []
    start = time.monotonic()
    for case in design():
        try:
            run(exe, args.cache, base, case)
            rec = check(args.cache, case)
        except Exception as e:
            if case[2] == 0:
                raise
            errors.append(key(case))
            print("ERROR", key(case), repr(e), flush=True)
            continue
        if case[2] == 0:
            ref = rec.copy()
        t = rec["seconds"] - ref["seconds"]
        rec.update(
            delta_s=t,
            s_per_layer=round(t / rec["internal_layers"], 4),
            delta_g=round(rec["grams"] - ref["grams"], 2),
            baseline_pct=round(100 * ref["seconds"] / rec["seconds"], 3),
        )
        out.append(rec)
        if len(out) % 20 == 0:
            print("Processed", len(out), round(time.monotonic() - start, 1), flush=True)
    if errors:
        raise SystemExit(str(errors))
    writecsv(ROOT / "data/slice/size_check.csv", out)


if __name__ == "__main__":
    main()
