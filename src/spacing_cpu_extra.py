"""Complete CPU cross-checks for the extra three light candidates after the mesh reversal."""

import argparse
import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from matrix_cpu import get_num_threads, set_num_threads, trial
from paths import writecsv
from slice_cases import ROOT, key
from spacing_check import CASES, EXTENDED, SHAPES
from verify_full import TOL, VERSION
from voxelize import get


def run(job):
    folder, name = job
    set_num_threads(min(4, get_num_threads()))
    density, info = get(folder, name)
    base = dict(case=name, solver=VERSION, encoded_sha256=info["encoded_sha256"], tolerance=TOL)
    dest = folder / (name + ".cpu.json")
    if dest.exists():
        record = json.loads(dest.read_text("utf8"))
        assert all(record[k] == v for k, v in base.items())
    else:
        record = dict(**base, **trial(density, tolerance=TOL))
        dest.write_text(json.dumps(record, allow_nan=False), "utf8")
    assert record["residual"] < TOL
    print(name, record["residual"], flush=True)
    return record


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cache", type=Path, required=True)
    p.add_argument("--workers", type=int, default=1)
    args = p.parse_args()
    folder = args.cache.resolve()
    if folder.is_relative_to(ROOT):
        p.error("Use the external directory prepared by spacing_check.py")
    jobs = [
        (folder, key((shape, *spec, 1)))
        for spec in reversed(EXTENDED[len(CASES) :])
        for shape in SHAPES
    ]
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        records = list(pool.map(run, jobs))
    writecsv(ROOT / "data/v2/spacing_cpu_extra.csv", records)
