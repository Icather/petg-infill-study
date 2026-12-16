"""Re-solve selected 216k/432k element meshes with full-element CPU PCG and compare to GPU results."""

import argparse
import hashlib
import json
import math
import time
from pathlib import Path

from build import read
from dense_cases import DATA, OUT
from matrix_cpu import get_num_threads, set_num_threads, trial
from paths import writecsv
from slice_cases import key
from study import CONTROL, feed, setting
from voxelize import get

FIXED = (
    *CONTROL[:4],
    (1, 100, "hilbertcurve"),
    (1, 100, "concentric"),
    (6, 100, "concentric"),
    (6, 100, "zig-zag"),
    (6, 25, "grid"),
    (6, 25, "hilbertcurve"),
    (6, 25, "octagramspiral"),
)
TOL = 2.0e-6
VERSION = hashlib.sha256(
    b"".join(
        Path(__file__).with_name(f).read_text("utf-8-sig").encode()
        for f in ("matrix_cpu.py", "hex8.py", "criterion.py", "opening.py")
    )
).hexdigest()


def jobs(early=False):
    cases = list(FIXED)
    if not early:
        for f in ("resistant", "five_levels", "alternatives"):
            for row in read(f"results/v2/{f}.csv"):
                if row["status"] == "eligible":
                    cases.append(setting(row))
    return [key((s, *spec, 1)) for spec in dict.fromkeys(cases) for s in ("thin", "beam")]


def compute(root, early=False):
    if root.is_relative_to(DATA.parents[1]):
        raise ValueError("Use an external working directory")
    folder = root / "cpu"
    folder.mkdir(exist_ok=True, parents=True)
    rows = []
    t0 = time.monotonic()
    names = jobs(early)
    for i, name in enumerate(names):
        dest = folder / (name + ".json")
        rho, r = get(root / "one" if "_w1_" in name else root, name)
        base = dict(case=name, solver=VERSION, encoded_sha256=r["encoded_sha256"], tolerance=TOL)
        row = json.loads(dest.read_text("utf8")) if dest.is_file() else {}
        if any(row.get(k) != v for k, v in base.items()):
            row = dict(**base, **trial(rho, tolerance=TOL))
            tmp = dest.with_suffix(".tmp")
            tmp.write_text(json.dumps(row, allow_nan=False), encoding="utf8")
            tmp.replace(dest)
        assert row["residual"] < TOL
        rows.append(row)
        print(i + 1, len(names), name, "seconds", round(time.monotonic() - t0, 1), flush=True)
    writecsv(root / "cpu_preview.csv" if early else DATA / "cpu.csv", rows)


def delta(row, gpu):
    assert row["encoded_sha256"] == gpu["encoded_sha256"]
    assert float(row["residual"]) < TOL and row["solver"] == VERSION
    record = dict(case=row["case"], residual=float(row["residual"]))
    for label, keys in (
        ("K", ("ax", "bend")),
        ("Q", ("a_q99", "b_q99", "a_principal", "b_principal")),
        (
            "open",
            tuple(
                f"{m}_{s}"
                for m in ("x", "top", "base")
                for s in ("p99", "p999", "ptail", "z99", "z999", "ztail")
            ),
        ),
    ):
        rel = {k: abs(float(row[k]) / float(gpu[k]) - 1) for k in keys}
        record[label + "_max_rel"] = max(rel.values())
        record[label + "_field"] = max(rel, key=rel.get)
        assert math.isfinite(record[label + "_max_rel"])
    return record


def compare():
    cpu = read("data/v2/cpu.csv")
    assert [r["case"] for r in cpu] == jobs()
    names = set(jobs())
    raw = {}
    for stem in ("fea", "opening"):
        for end in ("", "_integer", "_one"):
            for r in feed("data/v2/" + stem + end + ".csv"):
                if r["case"] in names:
                    raw.setdefault(r["case"], {}).update(r)
    assert set(raw) == names
    out = [delta(r, raw[r["case"]]) for r in cpu]
    writecsv(OUT / "cpu_comparison.csv", out)
    print(
        "Max CPU / GPU discrepancies",
        len(out),
        {k: max(r[k] for r in out) for k in out[0] if k.endswith("_rel")},
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--cache", type=Path)
    p.add_argument("--threads", type=int, default=min(4, get_num_threads()))
    p.add_argument("--early", action="store_true")
    a = p.parse_args()
    if a.early and a.cache is None:
        p.error("early calculation requires --cache")
    if a.cache:
        set_num_threads(a.threads)
        compute(a.cache.resolve(), a.early)
    if not a.early:
        compare()
