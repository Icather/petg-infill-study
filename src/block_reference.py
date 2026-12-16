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


def check(exe, dest):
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
                limit_large_case(child)
            watch = psutil.Process(child.pid)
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
                    if (
                        age > 2400
                        or (mem.available < 1050 * 2**20 and rss.rss > 850 * 2**20)
                        or rss.vms > 20 * 2**30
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
    a = p.parse_args()
    if a.cache.resolve().is_relative_to(ROOT):
        p.error("use an external cache")
    print(check(a.exe.resolve(), a.cache.resolve() / "extra"))
