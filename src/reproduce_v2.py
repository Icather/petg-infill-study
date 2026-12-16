"""Rebuild the analysis locally. Full slicing and GPU runs are opt-in.

Default mode uses the committed raw tables. The full run keeps all raw machine
files outside the repository. Every step can be resumed by name after inspection.
"""

import argparse
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ARMS = {
    "base": (),
    "integer": ("--integer",),
    "one": ("--one",),
    "locked": ("--locked",),
    "one-locked": ("--one", "--locked"),
}


def plan(a):
    def step(label, script=None, *args):
        return label, (f"src/{script or label}.py", *args)

    full = a.mode == "full"
    raw = a.cache or Path("CACHE")
    prev = a.original or raw / "raw-v1"
    ext = a.external or prev / "transfer"
    jobs = ("--jobs", str(a.jobs))
    cache = ("--cache", raw)
    both = ("--exe", a.exe or Path("STUDIO"), *cache) if full else ()
    original = (*both, "--original", prev) if full else ()
    if not a.no_v1 and a.mode != "mesh":
        v1 = ("--exe", a.exe, "--cache", prev, *jobs) if full else ()
        yield step("v1", "reproduce", *v1)
    if full:
        yield step("dense_cases", None, *both, *jobs)
        yield step("dense_roof", None, *cache, *jobs)
        yield step("voxelize", None, *cache, "--original", prev, *jobs)
        yield step("empty_beams", None, *both)
        yield step("verify_transport", None, *both)
        yield step("integer", None, *both, *jobs)
        yield step("locked", None, *both)
        yield step("onewall", None, *both)
        yield step("onewall-locked", "onewall", *both, "--locked")
        yield step("verify_hex", None, "--gpu", "--ccx", a.ccx, "--save")
        yield step("verify_directional", None, "--gpu", "--save")
        yield step("verify_slit")
        yield step("transfer_fea", None, *cache, "--external", ext)
        yield step("external-texture", "texture_study", *cache, "--external", ext)
    if a.mode == "mesh":
        yield step("unpack", "geometry_pack", a.archives, "--restore", raw)
    if a.mode != "offline":
        for label, flags in ARMS.items():
            yield step("simulate-" + label, "simulate", *cache, "--opening", *flags)
    yield step("study")
    yield step("block_study", None, *both)
    yield step("select_v2", None, *both)
    for name in ("ablate_v2", "matches", "fracture", "bracket_v2"):
        yield step(name)
    if full:
        yield step("variants", None, *original)
        yield step("texture_study", None, *original)
    yield step("guard", None, *original)
    if full:
        yield step("slit_run", None, *original)
        yield step("slit-fine", "slit_run", *original, "--fine")
        yield step("roles_run", None, *original)
        yield step("coupons", None, *both)
        yield step("coupon_response", None, *cache)
    yield step("slit_results")
    yield step("probes", None, *(cache if full else ()))
    yield step("verify_full", None, *(cache if full else ()))
    yield step("plate_v2", None, *both)
    for name in (
        "transfer_stats",
        "evidence_v2",
        "physical_v2",
        "liu",
        "lopes_density",
        "diagnostics_v2",
        "identity_v2",
        "figures_v2",
        "equal_response",
        "coupon_summary",
        "maps_v2",
        "explorer_v2",
        "summary_v2",
        "audit_v2",
    ):
        yield step(name)
    yield "tests", ("-m", "unittest", "discover", "-s", "tests_v2")
    if a.demo:
        yield step("demo_v2", None, "--all")
    if a.render:
        ch = ("--channel", a.channel) if a.channel else ()
        yield step("paper_v2", None, *ch)
        yield step("browser_v2", None, *ch)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--mode", choices=("offline", "mesh", "full"), default="offline")
    p.add_argument("--exe", type=Path, help="path to Bambu Studio (full only)")
    p.add_argument("--ccx", type=Path, help="path to CalculiX (full only)")
    p.add_argument("--cache", type=Path, help="raw cache outside the checkout (mesh or full)")
    p.add_argument(
        "--archives", type=Path, help="directory containing all eight voxel packs (mesh only)"
    )
    p.add_argument("--original", type=Path, help="optional external v1 cache for full run")
    p.add_argument(
        "--external", type=Path, help="optional v1 experimental G-code directory for full run"
    )
    p.add_argument("--jobs", type=int, default=2)
    p.add_argument("--render", action="store_true", help="print the paper and run browser checks")
    p.add_argument("--channel", default="msedge")
    p.add_argument("--demo", action="store_true", help="also re-solve six examples on CPU")
    p.add_argument("--no-v1", action="store_true", help="reuse v1 raw inputs and published results")
    p.add_argument("--plan", action="store_true", help="list actions and exit")
    p.add_argument("--start", help="inclusive step name")
    p.add_argument("--through", help="inclusive step name")
    a = p.parse_args()
    if not __debug__ or a.jobs < 1:
        p.error("Need assertions enabled and at least one worker")
    required = {"full": ("cache", "exe", "ccx"), "mesh": ("cache", "archives"), "offline": ()}[
        a.mode
    ]
    for k in required:
        if getattr(a, k) is None:
            if not a.plan:
                p.error("need --" + k)
            setattr(a, k, Path(k.upper()))
    for k in ("cache", "original", "external", "exe", "archives", "ccx"):
        x = getattr(a, k)
        if x is None:
            continue
        if k not in required and not (a.mode == "full" and k in ("original", "external")):
            p.error(f"--{k} is unused in {a.mode} mode")
        if a.plan:
            continue
        x = x.resolve()
        if k in ("exe", "ccx") and not x.is_file():
            p.error(f"missing {k}")
        if k in ("archives", "external") and not x.is_dir():
            p.error(f"missing {k}")
        if k not in ("ccx", "exe") and x.is_relative_to(ROOT):
            p.error("keep raw data outside the checkout")
        setattr(a, k, x)
    queue = dict(plan(a))
    labels = list(queue)
    if any(s is not None and s not in labels for s in (a.start, a.through)):
        p.error("Unknown step, check --plan")
    first = labels.index(a.start) if a.start else 0
    stop = labels.index(a.through) + 1 if a.through else len(labels)
    if stop <= first:
        p.error("empty stage range")
    if a.plan:
        for k in labels[first:stop]:
            print(k, subprocess.list2cmdline([sys.executable, *map(str, queue[k])]))
        return
    env = dict(
        os.environ,
        PYTHONIOENCODING="utf-8",
        OPENBLAS_NUM_THREADS="1",
        MKL_NUM_THREADS="1",
        OMP_NUM_THREADS="1",
    )
    begin = time.monotonic()
    for i in range(first, stop):
        label = labels[i]
        start = time.monotonic()
        print(f"[{i + 1}/{len(labels)}] {label}", flush=True)
        result = subprocess.run([sys.executable, "-u", *map(str, queue[label])], env=env, cwd=ROOT)
        if result.returncode:
            raise SystemExit(
                f"Failed in {label} ({result.returncode}). After inspection, resume with --start {label}"
            )
        print("Completed", label, round(time.monotonic() - start, 1), "s", flush=True)
    print("Completed", stop - first, "steps in", round(time.monotonic() - begin, 1), "s")


if __name__ == "__main__":
    main()
