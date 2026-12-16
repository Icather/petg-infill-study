"""Optional high anchor footprint. Run the ordinary CLI with direct output, not 3MF packaging."""

import argparse
import gzip
import json
import os
import subprocess
import time
from pathlib import Path
from tempfile import TemporaryDirectory

import psutil

from direct_output import parse
from slice_cases import ROOT, SHAPES, box, key, limit_large_case, profile, sha

SPEC = ("block", 6, 100, "hilbertcurve", 1)


def manage_local_child(proc, limit_mib, empty=False):
    """Set the resident working-set limit on this process only. No machine-wide changes."""
    import ctypes as ct
    from ctypes import wintypes

    if os.name != "nt":
        return
    h = int(proc._handle)
    kernel = ct.WinDLL("kernel32", use_last_error=True)
    if empty:
        trim = kernel.K32EmptyWorkingSet
        trim.argtypes = [wintypes.HANDLE]
        trim.restype = wintypes.BOOL
        if not trim(h) and proc.poll() is None:
            raise ct.WinError(ct.get_last_error())
    limit = kernel.SetProcessWorkingSetSizeEx
    limit.argtypes = [wintypes.HANDLE, ct.c_size_t, ct.c_size_t, wintypes.DWORD]
    limit.restype = wintypes.BOOL
    if not limit(h, 204800, limit_mib * 2**20, 4) and proc.poll() is None:
        raise ct.WinError(ct.get_last_error())


def check(exe, dest, low_resident=False):
    assert SHAPES["block"] == (160, 160, 40)
    cfg = dict(
        profile(exe),
        wall_loops="6",
        sparse_infill_pattern="hilbertcurve",
        sparse_infill_density="100%",
    )
    dest.mkdir(exist_ok=True, parents=True)
    commit = dest / (key(SPEC) + ".json")
    gz = dest / (key(SPEC) + ".gz")
    if commit.exists() and gz.exists():
        r = json.loads(commit.read_text())
        assert r["config_sha256"] == sha(json.dumps(cfg, sort_keys=True).encode())
        return r
    # Keep completed outputs even if a downstream metadata consistency test fails.
    pending = dest / "direct_block_completed"
    if pending.is_dir():
        return complete(pending, cfg, gz, commit)
    with TemporaryDirectory(dir=dest) as temp:
        wd = Path(temp)
        folder = wd / "direct"
        folder.mkdir()
        box(wd / "in.3mf", SHAPES["block"], cfg)
        command = [str(exe), "--arrange", "0", "--slice", "1", "--outputdir", "direct", "in.3mf"]
        start = time.monotonic()
        tick = -30.0
        flags = (
            subprocess.CREATE_NO_WINDOW | subprocess.BELOW_NORMAL_PRIORITY_CLASS
            if os.name == "nt"
            else 0
        )
        with subprocess.Popen(
            command,
            cwd=wd,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=flags,
        ) as child:
            if os.name == "nt":
                if low_resident:
                    manage_local_child(child, 1280)
                else:
                    limit_large_case(child)
            watch = psutil.Process(child.pid)
            waits = 0
            try:
                while child.poll() is None:
                    age = time.monotonic() - start
                    mem = psutil.virtual_memory()
                    rss = watch.memory_info()
                    if age - tick >= 30:
                        print(
                            "elapsed s / available MiB / process MiB / commit MiB",
                            round(age),
                            mem.available >> 20,
                            rss.rss >> 20,
                            rss.vms >> 20,
                            flush=True,
                        )
                        tick = age
                    if low_resident and mem.available < 1500 * 2**20 and rss.rss > 700 * 2**20:
                        watch.suspend()
                        try:
                            manage_local_child(child, 1024, empty=True)
                            for _ in range(20):
                                if psutil.virtual_memory().available > 2100 * 2**20:
                                    break
                                time.sleep(0.5)
                            waits += 1
                            print("Resident check", waits, "at", round(age), "s", flush=True)
                        finally:
                            watch.resume()
                        mem = psutil.virtual_memory()
                    if (
                        age > 2400
                        or waits > 20
                        or (mem.available < 1050 * 2**20 and rss.rss > 850 * 2**20)
                        or rss.vms > (24 if low_resident else 20) * 2**30
                    ):
                        child.terminate()
                        raise RuntimeError(
                            "Optional 160 x 160 x 40 mm case reached a resource limit"
                        )
                    time.sleep(0.2)
            except psutil.NoSuchProcess:
                pass
        if child.returncode != 0:
            raise RuntimeError("CLI did not complete, code " + str(child.returncode))
        folder.rename(pending)
        return complete(pending, cfg, gz, commit)


def complete(folder, cfg, gz, commit):
    with TemporaryDirectory(dir=commit.parent) as temp:
        wd = Path(temp)
        with (folder / "plate_1.gcode").open("rb") as f:
            lines = f.read(650).decode("utf8", "replace")
        plate = json.loads((folder / "result.json").read_text("utf8"))["sliced_plates"][0]
        print(
            [s for s in lines.splitlines() if "estimated time:" in s or "weight [g]" in s],
            plate["total_predication"],
            plate["filaments"][0]["total_used_g"],
            flush=True,
        )
        raw, result = parse(folder, cfg, SPEC)
        with gzip.open(wd / "toolpaths.gz", "wb", compresslevel=1) as stream:
            stream.write(raw)
        file = wd / "record.json"
        file.write_text(json.dumps(result), "utf8")
        (wd / "toolpaths.gz").replace(gz)
        file.replace(commit)
        return result


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--exe", type=Path, required=True)
    p.add_argument("--cache", type=Path, required=True)
    p.add_argument(
        "--low-resident",
        action="store_true",
        help="Windows child working set for a memory-constrained repeat",
    )
    a = p.parse_args()
    if a.cache.resolve().is_relative_to(ROOT):
        p.error("use an external cache")
    print(check(a.exe.resolve(), a.cache.resolve() / "extra", a.low_resident))
