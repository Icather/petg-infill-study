"""Additional 80–100% matrix. Preserve rejected CLI requests as missing cells."""

import argparse
import gzip
import json
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from all_patterns import LABELS
from build import read
from paths import writecsv
from slice_cases import ROOT, key, profile, run, sha

WALLS = (6, 2, 4, 3, 8, 5, 7)
DENSE = (100, 95, 90, 85, 80, 98, 99)
SHAPES = ("beam", "thin")
DATA = ROOT / "data/v2"
OUT = ROOT / "results/v2"


def additional():
    for w in WALLS:
        for d in DENSE:
            for p in LABELS:
                if p == "zig-zag" and d == 100:
                    continue
                for s in SHAPES:
                    yield s, w, d, p, 1


def jobs(executable, cache, workers):
    if cache.is_relative_to(ROOT):
        raise ValueError("Use a private cache outside the repository")
    cache.mkdir(parents=True, exist_ok=True)
    DATA.mkdir(parents=True, exist_ok=True)
    config = profile(executable)
    start = time.monotonic()
    tasks = list(additional())
    assert len(tasks) == 2142

    def one(case):
        stem = key(case)
        rejected = cache / (stem + ".declined")
        if not rejected.exists():
            try:
                run(executable, cache, config, case)
            except RuntimeError as exc:
                code = str(exc).split(":")[0].split()[-1]
                if code not in ("4294967278", "-18", "238") or case[2] != 100:
                    raise
                # Confirm the same unsupported request twice.
                try:
                    run(executable, cache, config, case)
                except RuntimeError as exc2:
                    if str(exc2).split(":")[0].split()[-1] != code:
                        raise
                    rejected.write_text("cli_-18_twice", encoding="utf8")
        if rejected.exists():
            assert not (cache / (stem + ".gz")).exists()
            s, w, d, p, r = case
            return dict(
                case=stem, shape=s, walls=w, density=d, pattern=p, rep=r, status="cli_-18_twice"
            )
        rec = json.loads((cache / (stem + ".json")).read_text(encoding="utf8"))
        assert rec["case"] == stem
        raw = gzip.open(cache / (stem + ".gz"), "rb").read()
        assert sha(raw) == rec["gcode_sha256"]
        assert raw.count(b"; CHANGE_LAYER") == (60 if case[0] == "beam" else 30)
        return {**rec, "status": "ok"}

    saved = []
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for row in pool.map(one, tasks):
            saved.append(row)
            if len(saved) % 50 == 0:
                print(
                    "Progress",
                    len(saved),
                    len(tasks),
                    "t",
                    round(time.monotonic() - start, 2),
                    "declined",
                    sum(r["status"] != "ok" for r in saved),
                    flush=True,
                )
    assert len(saved) == len(tasks)
    writecsv(DATA / "dense.csv", saved)
    print("Complete", len(saved), sum(r["status"] == "ok" for r in saved), flush=True)


def available(include_fine=True):
    sources = ["data/slice/runs.csv", "data/slice/e2.csv"]
    if include_fine:
        sources.append("data/slice/fine.csv")
    for f in sources + ["data/v2/dense.csv"]:
        for row in read(f):
            if row["shape"] in SHAPES and row["rep"] == "1" and row.get("status", "ok") == "ok":
                yield row


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--cache", type=Path, required=True)
    parser.add_argument("--exe", type=Path, required=True)
    parser.add_argument("--jobs", type=int, default=1)
    args = parser.parse_args()
    jobs(args.exe.resolve(), args.cache.resolve(), args.jobs)
