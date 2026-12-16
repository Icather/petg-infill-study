"""Offline statistical replay, or an optional full Studio rerun with a fresh cache."""

from pathlib import Path
import argparse
import os
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]


def run(*args):
    start = time.monotonic()
    print("Running", args[0], flush=True)
    r = subprocess.run(
        [sys.executable, *[str(a) for a in args]],
        cwd=ROOT,
        capture_output=True,
        env=dict(os.environ, PYTHONIOENCODING="utf-8"),
        encoding="utf8",
        errors="replace",
    )
    if r.returncode:
        print(r.stdout[-2500:], r.stderr[-3500:])
        raise SystemExit(r.returncode)
    print(" OK", round(time.monotonic() - start, 1), "s", flush=True)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--exe", type=Path, help="Bambu Studio executable, with --cache to reslice")
    p.add_argument("--cache", type=Path, help="local cache outside repository")
    p.add_argument("--jobs", type=int, default=1, help="parallel workers for the E2 and path jobs")
    p.add_argument(
        "--render", action="store_true", help="build PDF and execute browser tests with Playwright"
    )
    p.add_argument("--channel", default=None, help="optional Playwright channel, e.g. msedge")
    args = p.parse_args()
    if bool(args.exe) != bool(args.cache):
        p.error("Use --exe and --cache together")
    if args.jobs < 1:
        p.error("Positive --jobs is required")
    if args.exe:
        exe = args.exe.resolve()
        cache = args.cache.resolve()
        if cache.is_relative_to(ROOT):
            p.error("Keep the raw Studio cache outside the publication directory")
        both = ["--exe", exe, "--cache", cache]
        run("src/slice_cases.py", *both)
        run("src/extend.py", *both)
        run("src/paths.py", "--cache", cache, "--expanded")
        run("src/all_patterns.py", *both, "--jobs", args.jobs)
        run("src/assemble.py", "--cache", cache)
        for job in ("angles", "roof"):
            run("src/" + job + ".py", "--cache", cache, "--jobs", args.jobs)
        run("src/fine.py", *both, "--jobs", args.jobs)
        run("src/open_check.py", *both)
        run("src/size_check.py", *both)
        run("src/walls.py", *both)
        run("src/cooling.py", *both)
        run("src/transfer.py", "--exe", exe, "--cache", cache / "transfer")
    for job in (
        "rank",
        "directions",
        "diagnostics",
        "external",
        "evidence",
        "transfer",
        "robustness",
        "challenge",
        "between",
        "fine_rank",
    ):
        run("src/" + job + ".py")
    if args.exe:
        run("src/blocks.py", *both)
        run("src/refine.py", "--cache", cache)
        run("src/footprint.py", *both)
        run("src/finalize.py", *both)
        run("src/stress.py", *both)
        run("src/render_paths.py", "--cache", cache)
        run("src/audit_cache.py", "--cache", cache)
    else:
        run("src/finalize.py")
        run("src/walls.py")
        run("src/cooling.py")
        run("src/stress.py")
    run("src/pilot.py")
    run("src/build.py")
    run("-m", "unittest", "discover", "-s", "tests")
    if args.render:
        channel = ["--channel", args.channel] if args.channel else []
        run("src/report.py", *channel)
        run("src/verify_browser.py", *channel)
    print("Replay complete")


if __name__ == "__main__":
    main()
