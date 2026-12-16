"""Verify and pack E2 results, retaining the original phase as separate tables."""

import argparse
import json
from pathlib import Path
from all_patterns import extra, extract_one
from slice_cases import key, ROOT
import paths


def assemble(cache):
    rows = []
    moments = []
    (cache / "indices").mkdir(exist_ok=True, parents=True)
    for case in extra():
        name = key(case)
        extract_one(cache, case)
        row, m = json.loads((cache / "indices" / (name + ".json")).read_text("utf8"))
        assert row["case"] == name and len(m) == 12
        rows.append(row)
        for ix, moment in enumerate(m):
            moments.append(
                dict(
                    case=name,
                    bin=ix,
                    **{k: round(v, 9) for k, v in zip(["V0", "V1", "V2", "C0", "C1", "C2"], moment)},
                )
            )
    assert len(rows) == 3508
    paths.writecsv(ROOT / "data/slice/e2.csv", rows)
    paths.writecsv(ROOT / "data/slice/e2_moments.csv", moments)
    print("E2", len(rows), "cases", len(moments), "bins")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--cache", type=Path, required=True)
    assemble(p.parse_args().cache)
