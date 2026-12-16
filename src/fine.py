"""F1 exploratory integer-density audit. Does not overwrite the balanced design."""

import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
import json
from pathlib import Path
import time
from all_patterns import LABELS, DENSITIES, process
from slice_cases import profile, key, ROOT
from paths import writecsv
import angles, roof

CENTERS = [(2, 5), (3, 15), (4, 30), (6, 50)]


def design():
    for w, d in CENTERS:
        for n in range(d - 4, d + 5):
            if n in DENSITIES:
                continue
            for p in LABELS:
                for shape in ["beam", "thin"]:
                    yield shape, w, n, p, 1


def worker(exe, conf, cache, c):
    process(exe, conf, cache, c)
    angles.calc((cache, c))
    roof.calc((cache, c))
    return True


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--exe", type=Path, required=True)
    p.add_argument("--cache", type=Path, required=True)
    p.add_argument("--jobs", type=int, default=1)
    args = p.parse_args()
    cache = args.cache
    for folder in ("indices", "roof", "angles"):
        (cache / folder).mkdir(exist_ok=True, parents=True)
    exe = args.exe.resolve()
    conf = profile(exe)
    start = time.monotonic()
    errors = []
    cases = list(design())
    assert len(cases) == 1364
    with ProcessPoolExecutor(max_workers=args.jobs) as pool:
        tasks = {pool.submit(worker, exe, conf, cache, c): c for c in cases}
        for i, task in enumerate(as_completed(tasks), 1):
            try:
                task.result()
            except Exception as e:
                errors.append(key(tasks[task]))
                print("ERROR", errors[-1], repr(e), flush=True)
            if i % 50 == 0 or i == len(cases):
                print(
                    "Processed",
                    i,
                    "elapsed",
                    round(time.monotonic() - start, 1),
                    "errors",
                    len(errors),
                    flush=True,
                )
    if errors:
        raise SystemExit(str(errors))
    runs = []
    bins = []
    extra = []
    spans = []
    for c in cases:
        stem = key(c)
        r, m = json.loads((cache / "indices" / (stem + ".json")).read_text("utf8"))
        assert r["case"] == stem and len(m) == 12
        runs.append(r)
        for j, t in enumerate(m):
            bins.append(
                dict(
                    case=stem,
                    bin=j,
                    **{k: round(v, 9) for k, v in zip(["V0", "V1", "V2", "C0", "C1", "C2"], t)},
                )
            )
        for name, out in [("angles", extra), ("roof", spans)]:
            data = json.loads((cache / name / (stem + ".json")).read_text("utf8"))
            assert r["gcode_sha256"] == data["input"]
            out.append(data["data"])
    for file, rows in [
        ("fine", runs),
        ("fine_moments", bins),
        ("fine_angles", extra),
        ("fine_roof", spans),
    ]:
        writecsv(ROOT / ("data/slice/" + file + ".csv"), rows)


if __name__ == "__main__":
    main()
