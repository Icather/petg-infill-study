"""Requested one-wall extension. Keep the earlier 2–8 wall arms unchanged."""

import argparse
import time
from pathlib import Path

from all_patterns import LABELS
from dense_cases import DATA, SHAPES
from integer import prepare_worker, task
from locked import one
from paths import writecsv
from slice_cases import ROOT, key, profile, run

ACCEPTED = {
    "zig-zag",
    "concentric",
    "archimedeanchords",
    "alignedrectilinear",
    "hilbertcurve",
    "octagramspiral",
}


def verify_rejection(exe, path, cfg, spec):
    flag = path / (key(spec) + ".declined")
    if not flag.exists():
        for _ in range(2):
            try:
                run(exe, path, cfg, spec)
            except RuntimeError as exc:
                if str(exc).split(":")[0].split()[-1] not in ("4294967278", "-18", "238"):
                    raise
            else:
                raise ValueError(f"Unexpected success: {spec}, revisit 100% rule")
        flag.write_text("cli_-18_twice", encoding="utf8")
    return dict(
        case=key(spec),
        shape=spec[0],
        walls=1,
        density=100,
        pattern=spec[3],
        rep=1,
        status=flag.read_text("utf8"),
    )


def slice_arm(exe, cache, smoke, extra):
    if cache.is_relative_to(ROOT):
        raise ValueError("Use an external cache")
    root = cache / "one"
    for d in ("integer", "voxel", "transient", "locked/index", "locked/voxel", "rejections"):
        (root / d).mkdir(parents=True, exist_ok=True)
    cfg = profile(exe)
    start = time.monotonic()
    records = []
    if extra:
        for d in range(1, 100):
            for s in SHAPES:
                rec = one(exe, root / "locked", cfg, (s, 1, d, "lockedzag", 1))
                records.append(rec)
        assert len(records) == 198
        writecsv(DATA / "one_locked.csv", records)
        print("One-wall locked extension", len(records), time.monotonic() - start, flush=True)
        return
    prepare_worker(exe, root)
    failed = []
    pats = sorted(LABELS, key=lambda p: (p != "hilbertcurve", p not in ACCEPTED, p))
    for d in [100] if smoke else range(100, 0, -1):
        for p in pats:
            for s in SHAPES:
                case = (s, 1, d, p, 1)
                if d == 100 and p not in ACCEPTED:
                    if not smoke:
                        failed.append(verify_rejection(exe, root / "rejections", cfg, case))
                    continue
                r = task(case)
                if "error" in r:
                    raise ValueError(r)
                records.append(r)
                if len(records) % 100 == 0 or len(records) == 12:
                    print("Progress", len(records), round(time.monotonic() - start, 2), flush=True)
    if not smoke:
        assert len(records) == 4368 and len(failed) == 32
        writecsv(DATA / "one_rejected.csv", failed)
        writecsv(DATA / "one.csv", records)
    print("Complete", len(records), time.monotonic() - start, flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--exe", type=Path, required=True)
    p.add_argument("--cache", type=Path, required=True)
    p.add_argument("--smoke", action="store_true")
    p.add_argument("--locked", action="store_true")
    a = p.parse_args()
    slice_arm(a.exe.resolve(), a.cache.resolve(), a.smoke, a.locked)
