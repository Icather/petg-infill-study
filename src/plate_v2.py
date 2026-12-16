"""Test the base-cost confound with closed square plates at fixed height (12 mm)."""

import argparse
import gzip
import hashlib
import json
import re
from pathlib import Path

from build import read
from dense_cases import DATA, OUT
from paths import writecsv
from slice_cases import ROOT, SHAPES, key, profile, run

SIDES = (40, 80, 120, 160)
DESIGN = (
    (0, "grid"),
    (25, "grid"),
    (25, "octagramspiral"),
    (25, "hilbertcurve"),
    (100, "zig-zag"),
    (100, "concentric"),
    (100, "hilbertcurve"),
)


def record(folder, job, side):
    f = folder / key(job)
    r = json.loads(f.with_suffix(".json").read_text("utf8"))
    digest = hashlib.sha256()
    search = re.compile(b"; CHANGE_LAYER|; FEATURE: Sparse infill")
    total = 0
    sparse = set()
    tail = b""
    with gzip.open(f.with_suffix(".gz"), "rb") as stream:
        while data := stream.read(1 << 20):
            digest.update(data)
            block = tail + data
            for match in search.finditer(block):
                if match.end() <= len(tail):
                    continue
                if match[0] == b"; CHANGE_LAYER":
                    total += 1
                else:
                    sparse.add(total)
            tail = block[-64:]
    assert r["gcode_sha256"] == digest.hexdigest() and total == 60
    assert bool(sparse) == bool(job[2])
    r.update(
        case=key((f"plate{side}", *job[1:])),
        shape=f"plate{side}",
        edge_mm=side,
        height_mm=12,
        layers=total,
        sparse_layers=len(sparse),
        status="ok",
    )
    return r


def produce(cache, exe, maximum=160):
    if cache.is_relative_to(ROOT):
        raise ValueError("Keep local files out of the published tree")
    conf = profile(exe)
    old = SHAPES["block"]
    rows = []
    try:
        # Reuse the existing memory-limited CLI branch. Separate subfolders
        # ensure 12-mm plates never collide with the 40-mm-tall block.
        for side in SIDES:
            if side > maximum:
                break
            folder = cache / "plates" / f"side-{side}-height-12"
            folder.mkdir(exist_ok=True, parents=True)
            SHAPES["block"] = (side, side, 12)
            for w in (6, 1):
                for density, pat in DESIGN:
                    case = ("block", w, density, pat, 1)
                    try:
                        run(exe, folder, conf, case)
                    except RuntimeError as exc:
                        if str(exc) != "Memory or time threshold":
                            raise
                        print("Resource cap", side, w, density, pat, flush=True)
                        rows.append(
                            dict(
                                case=key((f"plate{side}", *case[1:])),
                                shape=f"plate{side}",
                                edge_mm=side,
                                height_mm=12,
                                walls=w,
                                density=density,
                                pattern=pat,
                                status="resource_cap",
                            )
                        )
                        continue
                    rows.append(record(folder, case, side))
            print("Verified", side, len(rows), flush=True)
    finally:
        SHAPES["block"] = old
    writecsv(DATA / "plates.csv" if maximum == 160 else cache / "plates_preview.csv", rows)
    return rows


def analyze(rows):
    allkeys = {
        (int(r["edge_mm"]), int(r["walls"]), int(r["density"]), r["pattern"]): r for r in rows
    }
    assert len(allkeys) == len(rows) == 56
    out = []
    for (side, w, d, p), r in allkeys.items():
        if not d or r["status"] != "ok":
            continue
        base = allkeys[side, w, 0, "grid"]
        if base["status"] != "ok":
            continue
        t, t0 = int(r["seconds"]), int(base["seconds"])
        m, m0 = float(r["grams"]), float(base["grams"])
        out.append(
            dict(
                case=r["case"],
                edge_mm=side,
                walls=w,
                density=d,
                pattern=p,
                seconds=t,
                grams=m,
                empty_s=t0,
                empty_g=m0,
                empty_pct=round(100 * t0 / t, 4),
                delta_seconds=t - t0,
                delta_grams=round(m - m0, 2),
                increment_per_layer_s=(t - t0) / 50,
                sparse_layers=int(r["sparse_layers"]),
            )
        )
    writecsv(OUT / "plates.csv", out)
    print(len(out), "closed versus empty plates")


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("--cache", type=Path)
    a.add_argument("--exe", type=Path)
    a.add_argument("--max-side", type=int, choices=SIDES, default=160)
    v = a.parse_args()
    if bool(v.exe) != bool(v.cache):
        a.error("use --exe and --cache together")
    rows = (
        produce(v.cache.resolve(), v.exe.resolve(), v.max_side)
        if v.exe
        else read("data/v2/plates.csv")
    )
    if v.max_side == 160:
        analyze(rows)
