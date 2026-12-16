"""Large-block check after ranking. Results never feed the ranking."""

import argparse
import csv
import json
from pathlib import Path
from slice_cases import key, profile, run, ROOT, BASELINES, CONTROL
from paths import writecsv


def selections():
    with (ROOT / "results/feasible.csv").open(encoding="utf8") as f:
        return {
            (r["pool"], r["level"]): (int(r["walls"]), int(r["density"]), r["pattern"])
            for r in csv.DictReader(f)
            if int(r["rank"]) == 1
        }


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--exe", type=Path, required=True)
    p.add_argument("--cache", type=Path, required=True)
    args = p.parse_args()
    args.cache.mkdir(exist_ok=True, parents=True)
    exe = args.exe.resolve()
    cfg = profile(exe)
    selected = selections()
    with (ROOT / "results/feasible.csv").open(encoding="utf8") as f:
        front = [
            (int(r["walls"]), int(r["density"]), r["pattern"])
            for r in csv.DictReader(f)
            if r["pool"] in ("expanded", "full") and r["pareto"] == "1"
        ]
    with (ROOT / "results/joint_feasible.csv").open(encoding="utf8") as f:
        front.extend(
            (int(r["walls"]), int(r["density"]), r["pattern"])
            for r in csv.DictReader(f)
            if r["pareto"] == "1"
        )
    cases = list(dict.fromkeys(BASELINES + CONTROL + list(selected.values()) + front))
    out = []
    for c in cases:
        case = ("block", *c, 1)
        run(exe, args.cache, cfg, case)
        rec = json.loads((args.cache / (key(case) + ".json")).read_text())
        out.append(rec)
    writecsv(ROOT / "data/slice/block_check.csv", out)


if __name__ == "__main__":
    main()
