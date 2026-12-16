"""Optional local integrity check of every slicer output. Never execute G-code."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import gzip
import hashlib
import json
import re
from pathlib import Path
from build import read


def check(pair):
    p, ref = pair
    source = json.loads(p.with_suffix(".json").read_text("utf8"))
    h = hashlib.sha256()
    with gzip.open(p, "rb") as f:
        while data := f.read(1 << 20):
            h.update(data)
    assert h.hexdigest() == source["gcode_sha256"], p
    if ref is not None:
        assert source["gcode_sha256"] == ref["gcode_sha256"], p
        assert source["config_sha256"] == ref["config_sha256"]
        assert int(ref["seconds"]) == source["seconds"] and float(ref["grams"]) == source["grams"]
    return source["case"]


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--cache", type=Path, required=True)
    p.add_argument("--transfer", type=Path)
    p.add_argument("--jobs", type=int, default=2)
    args = p.parse_args()
    refs = {}
    for name in [
        "runs",
        "e2",
        "fine",
        "size_check",
        "open_check",
        "block_check",
        "footprint",
        "extra_tops",
        "stress_tops",
        "walls",
        "cooling",
    ]:
        for r in read("data/slice/" + name + ".csv"):
            if r["case"] in refs:
                assert refs[r["case"]]["gcode_sha256"] == r["gcode_sha256"]
            refs[r["case"]] = r
    external = args.transfer or args.cache / "transfer"
    ext = {r["exp"]: r for r in read("data/external/reconstructed.csv")}
    jobs = [(args.cache / (k + ".gz"), v) for k, v in refs.items()]
    additions = {}
    for path in external.glob("ext*.gz"):
        code = re.match(r"ext(\d+)_", path.name)[1]
        assert code in ext and code not in additions
        additions[code] = path
    assert set(additions) == set(ext)
    jobs.extend((path, None) for path in additions.values())
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        ids = list(pool.map(check, jobs))
    assert len(set(ids)) == len(ids) == 6930
    print(
        len(ids), "individually verified raw gzip payloads, including", len(ext), "transfer cases"
    )


if __name__ == "__main__":
    main()
