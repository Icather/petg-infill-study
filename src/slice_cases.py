"""Serial, offline Bambu Studio CLI experiment. Never connect to a printer."""

import argparse
import gzip
import hashlib
import itertools
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time
from xml.etree import ElementTree as ET
from zipfile import ZipFile, ZIP_DEFLATED

ROOT = Path(__file__).resolve().parents[1]
PROFILE = ROOT / "config/a1.json"
DENSITY = [8, 15, 25, 30, 50, 75]
WALLS = [2, 3, 4, 5, 6]
PATTERNS = ["zig-zag", "grid", "cubic", "adaptivecubic", "gyroid"]
SHAPES = {"beam": (160, 24, 12), "thin": (160, 24, 6), "block": (160, 160, 40)}
BASELINES = [(2, 8, "adaptivecubic"), (3, 15, "zig-zag"), (4, 30, "cubic"), (6, 50, "cubic")]
CONTROL = [(2, 15, "grid"), (6, 25, "grid")]


def design():
    for geo in ["beam", "thin"]:
        for w, d, a in itertools.product(WALLS, DENSITY, PATTERNS):
            yield geo, w, d, a, 1
        for w in WALLS:
            yield geo, w, 100, "zig-zag", 1
    for w, d, a in BASELINES + CONTROL:
        yield "block", w, d, a, 1
    for geo in ["beam", "thin"]:
        for w, d, a in BASELINES + CONTROL + [(4, 30, "gyroid")]:
            for repeat in (2, 3):
                yield geo, w, d, a, repeat


def key(case):
    geo, w, d, a, r = case
    return f"{geo}_w{w}_d{d:03}_{a}_r{r}"


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def profile(exe):
    conf = json.loads(PROFILE.read_text("utf8"))
    for k, v in list(conf.items()):
        if isinstance(v, dict) and "template" in v:
            f = exe.parent / "resources/profiles/BBL" / v["template"]
            actual = json.loads(f.read_text("utf-8-sig"))[k]
            if sha(json.dumps(actual).encode()) != v["sha256"]:
                raise ValueError(f"Profile revision mismatch for {k}")
            conf[k] = actual
    return conf


def box(path, dims, config):
    x, y, z = dims
    verts = [(0, 0, 0), (x, 0, 0), (x, y, 0), (0, y, 0), (0, 0, z), (x, 0, z), (x, y, z), (0, y, z)]
    faces = [
        (0, 2, 1),
        (0, 3, 2),
        (4, 5, 6),
        (4, 6, 7),
        (0, 1, 5),
        (0, 5, 4),
        (1, 2, 6),
        (1, 6, 5),
        (2, 3, 7),
        (2, 7, 6),
        (3, 0, 4),
        (3, 4, 7),
    ]
    vs = "".join('<vertex x="%s" y="%s" z="%s"/>' % v for v in verts)
    fs = "".join('<triangle v1="%s" v2="%s" v3="%s"/>' % f for f in faces)
    xml = f"""<model unit="millimeter" xml:lang="en-US" xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02">
    <metadata name="Application">BambuStudio-02.09.02.65</metadata><metadata name="BambuStudio:3mfVersion">1</metadata>
    <resources><object id="1" type="model" name="coupon"><mesh><vertices>{vs}</vertices><triangles>{fs}</triangles></mesh></object></resources>
    <build><item objectid="1" transform="1 0 0 0 1 0 0 0 1 {128 - x / 2} {128 - y / 2} 0"/></build></model>"""
    with ZipFile(path, "w", ZIP_DEFLATED) as zf:
        zf.writestr("3D/3dmodel.model", xml)
        zf.writestr(
            "_rels/.rels",
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Target="/3D/3dmodel.model" Id="rel0" Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/></Relationships>',
        )
        zf.writestr(
            "[Content_Types].xml",
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/></Types>',
        )
        zf.writestr(
            "Metadata/project_settings.config", json.dumps(config, ensure_ascii=False).encode()
        )


def limit_large_case(proc):
    """Trim the working set of this new CLI child only. Keep the memory guard."""
    import ctypes as ct
    from ctypes import wintypes

    api = ct.WinDLL("kernel32", use_last_error=True).SetProcessWorkingSetSizeEx
    api.argtypes = [wintypes.HANDLE, ct.c_size_t, ct.c_size_t, wintypes.DWORD]
    api.restype = wintypes.BOOL
    if not api(int(proc._handle), 204800, 2048 * 2**20, 4):
        proc.terminate()
        raise ct.WinError(ct.get_last_error())


def run(exe, cache, conf, case):
    import psutil

    geo, w, d, a, r = case
    start = time.monotonic()
    stem = key(case)
    dest = cache / (stem + ".json")
    g = cache / (stem + ".gz")
    cfg = dict(conf, wall_loops=str(w), sparse_infill_density=f"{d}%", sparse_infill_pattern=a)
    fp = sha(json.dumps(cfg, sort_keys=True).encode())
    if dest.exists() and g.exists():
        if fp != json.loads(dest.read_text())["config_sha256"]:
            raise ValueError("Use a fresh cache for changed settings")
        return
    # The listed cases finish slicing when the extra 3MF packaging step is omitted.
    # Keep the exact same project and invoke the CLI's direct output path.
    if a in ("2dlattice", "3dhoneycomb"):
        from direct_output import DIRECT, output

        if case in DIRECT:
            output(exe, cache, cfg, case)
            return
    with tempfile.TemporaryDirectory(dir=cache) as wd:
        p = Path(wd)
        box(p / "in.3mf", SHAPES[geo], cfg)
        cmd = [str(exe), "--arrange", "0", "--slice", "1", "--export-3mf", "out.3mf", "in.3mf"]
        flags = (
            subprocess.CREATE_NO_WINDOW | subprocess.BELOW_NORMAL_PRIORITY_CLASS
            if os.name == "nt"
            else 0
        )
        with (p / "log").open("wb") as log:
            with subprocess.Popen(cmd, cwd=p, stdout=log, stderr=log, creationflags=flags) as proc:
                try:
                    large = (
                        os.name == "nt"
                        and (
                            (geo == "open" and d == 50 and a in ("gyroid", "3dhoneycomb"))
                            or (
                                geo == "block"
                                and d >= 60
                                and a in ("gyroid", "honeycomb", "3dhoneycomb", "hilbertcurve")
                            )
                        )
                        and psutil.virtual_memory().available < 12 * 2**30
                    )
                    if large:
                        limit_large_case(proc)
                    watch = psutil.Process(proc.pid)
                    while proc.poll() is None:
                        if time.monotonic() - start > 300 or (
                            watch.memory_info().rss > 1300 * 2**20
                            and psutil.virtual_memory().available < 420 * 2**20
                        ):
                            proc.terminate()
                            raise RuntimeError("Memory or time threshold")
                        if large and psutil.virtual_memory().available < 2048 * 2**20:
                            # Back off this CLI child to let Windows drain modified pages.
                            watch.suspend()
                            try:
                                for _ in range(25):
                                    time.sleep(0.20)
                                    if psutil.virtual_memory().available > 2450 * 2**20:
                                        break
                            finally:
                                watch.resume()
                        time.sleep(0.05 if large else 0.15)
                except psutil.NoSuchProcess:
                    pass
        if proc.returncode or not (p / "out.3mf").exists():
            raise RuntimeError(f"Slice failed {proc.returncode}: {(p / 'log').read_bytes()[-340:]}")
        with ZipFile(p / "out.3mf") as z:
            check = json.loads(z.read("Metadata/project_settings.config"))
            for k in (
                "printer_settings_id",
                "filament_settings_id",
                "version",
                "filament_max_volumetric_speed",
                "filament_flow_ratio",
                "wall_loops",
                "sparse_infill_pattern",
                "sparse_infill_density",
                "top_shell_layers",
                "bottom_shell_layers",
                "internal_solid_infill_pattern",
                "layer_height",
                "infill_direction",
                "enable_support",
                "enable_arc_fitting",
                "slow_down_for_layer_cooling",
                "slow_down_layer_time",
                "slow_down_min_speed",
                "use_relative_e_distances",
            ):
                assert cfg[k] == check[k], (k, cfg[k], check[k])
            if a == "lockedzag":
                for field in (
                    "skin_infill_density",
                    "skeleton_infill_density",
                    "skin_infill_depth",
                    "locked_skin_infill_pattern",
                    "locked_skeleton_infill_pattern",
                ):
                    assert check[field] == cfg[field], (field, cfg[field], check[field])
            plate = ET.fromstring(z.read("Metadata/slice_info.config")).find(".//plate")
            f = {e.get("key"): e.get("value") for e in plate.findall("metadata")}
            assert f["outside"] == "false" and f["support_used"] == "false"
            warnings = sorted({w.get("msg") for w in plate.findall("warning")})
            h = hashlib.sha256()
            with (
                z.open("Metadata/plate_1.gcode") as src,
                gzip.open(p / "g.gz", "wb", compresslevel=1) as target,
            ):
                hdr = src.peek(512)[:420].decode("utf8", "replace")
                assert f"BambuStudio {cfg['version']}" in hdr
                if not geo.startswith("ext"):
                    assert ("total layer number: %d\n" % (SHAPES[geo][2] * 5)) in hdr
                else:
                    for k in (
                        "initial_layer_print_height",
                        "line_width",
                        "inner_wall_line_width",
                        "wall_generator",
                        "filament_flow_ratio",
                        "top_surface_pattern",
                    ):
                        assert cfg[k] == check[k], (k, cfg[k], check[k])
                while buf := src.read(1 << 20):
                    h.update(buf)
                    target.write(buf)
            os.replace(p / "g.gz", g)
            record = dict(
                case=stem,
                shape=geo,
                walls=w,
                density=d,
                pattern=a,
                rep=r,
                seconds=int(f["prediction"]),
                grams=float(f["weight"]),
                warnings="|".join(warnings),
                config_sha256=fp,
                gcode_sha256=h.hexdigest(),
            )
            dest.write_text(json.dumps(record), "utf8")
            print(
                stem,
                record["seconds"],
                record["grams"],
                round(time.monotonic() - start, 2),
                flush=True,
            )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--exe", required=True, type=Path)
    parser.add_argument("--cache", required=True, type=Path)
    parser.add_argument("--only", default="")
    args = parser.parse_args()
    exe = args.exe.resolve()
    config = profile(exe)
    args.cache.mkdir(exist_ok=True, parents=True)
    cases = [c for c in design() if args.only in key(c)]
    assert cases
    print(len(cases), "cases", flush=True)
    for i, c in enumerate(cases):
        try:
            run(exe, args.cache, config, c)
        except Exception as e:
            print("ERROR", key(c), repr(e), flush=True)
            if i == 0:
                raise
    missing = [key(c) for c in cases if not (args.cache / (key(c) + ".json")).is_file()]
    if missing:
        raise SystemExit(str(missing))


if __name__ == "__main__":
    main()
