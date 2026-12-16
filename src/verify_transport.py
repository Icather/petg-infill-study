"""Cross-check CLI transportation against ordinary packaged controls."""

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from dense_cases import DATA
from direct_output import DIRECT, output
from integer import extract
from paths import writecsv
from slice_cases import ROOT, key, profile, run

SAMPLES = [
    ("thin", 3, 8, "3dhoneycomb", 1),
    ("thin", 3, 10, "3dhoneycomb", 1),
    ("beam", 3, 9, "3dhoneycomb", 1),
    ("thin", 8, 1, "grid", 1),
    ("thin", 6, 1, "2dlattice", 1),
    ("thin", 8, 2, "2dlattice", 1),
    ("beam", 8, 1, "2dlattice", 1),
    ("thin", 8, 50, "2dlattice", 1),
    ("beam", 6, 100, "concentric", 1),
]


def test(exe, cache):
    cfg = profile(exe)
    out = []
    for case in SAMPLES + sorted(DIRECT):
        name = key(case)
        s, w, d, p, rep = case
        alt = dict(cfg, wall_loops=str(w), sparse_infill_density=f"{d}%", sparse_infill_pattern=p)
        with TemporaryDirectory(dir=cache) as temp:
            folders = [Path(temp) / str(i) for i in range(2)]
            for y in folders:
                y.mkdir()
            if case in DIRECT:
                output(exe, folders[0], alt, case)
            else:
                run(exe, folders[0], cfg, case)
            output(exe, folders[1], alt, case)
            a, b = [
                extract(z, json.loads((z / (name + ".json")).read_text("utf8")))[1] for z in folders
            ]
            row = dict(
                case=name, comparison="direct_repeat" if case in DIRECT else "pack_vs_direct"
            )
            for k in (
                "seconds",
                "grams",
                "config_sha256",
                "sparse_layers",
                "paths_sha256",
                "encoded_sha256",
            ):
                assert a[k] == b[k], (name, k, a[k], b[k])
                row[k] = a[k]
            row["first_warnings"] = a["warnings"]
            row["direct_warnings"] = b["warnings"]
            row["whole_gcode_equal"] = int(a["gcode_sha256"] == b["gcode_sha256"])
            out.append(row)
            print(name, row["comparison"], row["seconds"], row["grams"], flush=True)
    writecsv(DATA / "transport.csv", out)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--exe", type=Path, required=True)
    p.add_argument("--cache", type=Path, required=True)
    a = p.parse_args()
    if a.cache.resolve().is_relative_to(ROOT):
        p.error("Use an external cache")
    test(a.exe.resolve(), a.cache.resolve())
