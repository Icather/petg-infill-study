"""Post-selection diagnostics, with 6 identical walls and no roof."""

from pathlib import Path
import argparse
from slice_cases import ROOT, profile, run, key, SHAPES
from paths import writecsv, sha
import gzip
import json

CASES = [
    (0, "grid"),
    (5, "gyroid"),
    (5, "zig-zag"),
    (8, "adaptivecubic"),
    (15, "zig-zag"),
    (25, "grid"),
    (30, "cubic"),
    (50, "cubic"),
]

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--exe", type=Path, required=True)
    p.add_argument("--cache", type=Path, required=True)
    args = p.parse_args()
    args.cache.mkdir(exist_ok=True, parents=True)
    exe = args.exe.resolve()
    base = profile(exe)
    base.update(top_shell_layers="0", bottom_shell_layers="1", top_one_wall_type="not apply")
    SHAPES["open"] = (160, 160, 38.2)
    out = []
    for d, a in CASES:
        case = ("open", 6, d, a, 1)
        run(exe, args.cache, base, case)
        rec = json.loads((args.cache / (key(case) + ".json")).read_text())
        raw = gzip.open(args.cache / (key(case) + ".gz"), "rb").read()
        assert sha(raw) == rec["gcode_sha256"]
        # Use only layer and role markers here to bound memory on large G-code.
        layers = raw.split(b"; CHANGE_LAYER")[1:]
        assert len(layers) == 191
        assert all(b"; FEATURE: Outer wall" in l and b"; FEATURE: Inner wall" in l for l in layers)
        assert sum(b"; FEATURE: Sparse infill" in l for l in layers) == (190 if d else 0)
        if not d:
            ref = rec.copy()
        t = rec["seconds"] - ref["seconds"]
        rec.update(
            delta_s=t, s_per_layer=round(t / 190, 4), delta_g=round(rec["grams"] - ref["grams"], 2)
        )
        out.append(rec)
    writecsv(ROOT / "data/slice/open_check.csv", out)
