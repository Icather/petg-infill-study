"""Fresh slices for the four R2 winners on two beams and the closed 160 mm block."""

import argparse
import gzip
import json
from pathlib import Path

from build import read
from finalize import setting
from footprint import diagnose
from paths import extract
from roof import calc
from slice_cases import key, profile, run, sha, ROOT


def verify(exe, cache):
    if cache.is_relative_to(ROOT):
        raise ValueError("Keep the raw Studio cache outside the repository")
    cfg = profile(exe)
    (cache / "roof").mkdir(exist_ok=True, parents=True)
    orig = {
        r["case"]: r
        for name in ["runs", "e2", "fine", "block_check", "footprint", "extra_tops"]
        for r in read("data/slice/" + name + ".csv")
    }
    tops = {
        r["case"]: r for name in ["roof", "fine_roof"] for r in read("data/slice/" + name + ".csv")
    }
    done = 0
    hits = 0
    for r in read("results/final.csv"):
        for shape in ("beam", "thin", "block"):
            c = shape, *setting(r), 1
            stem = key(c)
            if (cache / (stem + ".json")).exists() and (cache / (stem + ".gz")).exists():
                hits += 1
            run(exe, cache, cfg, c)
            o = orig[stem]
            x, _ = extract(cache, c)
            assert x["seconds"] == int(o["seconds"]) and x["grams"] == float(o["grams"])
            assert x["config_sha256"] == o["config_sha256"]
            if shape != "block":
                assert x["paths_sha256"] == o["paths_sha256"]
                for col in ("A0", "A1", "A2", "W0", "W1", "W2", "d99", "dmax"):
                    assert abs(float(o[col]) - x[col]) < 1e-6, (stem, col)
                assert abs(float(tops[stem]["max_gap_mm"]) - calc((cache, c))["max_gap_mm"]) < 1e-5
            else:
                with gzip.open(cache / (stem + ".gz"), "rb") as src:
                    raw = src.read()
                assert (
                    sha(raw)
                    == json.loads((cache / (stem + ".json")).read_text("utf8"))["gcode_sha256"]
                )
                res = diagnose(raw, shape)
                for col in ("D99", "max_gap_mm"):
                    assert abs(float(o[col]) - res[col]) < 1e-5, (stem, col)
            done += 1
    assert done == 12
    print("Verified 12 selected jobs.", done - hits, "fresh.", hits, "cache hits.")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--exe", type=Path, required=True)
    p.add_argument("--cache", type=Path, required=True)
    a = p.parse_args()
    verify(a.exe.resolve(), a.cache.resolve())
