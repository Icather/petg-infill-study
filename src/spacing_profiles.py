"""Build four A1 process files from public parameters only. Optionally reslice both beam sizes."""

import argparse
import json
import re
import subprocess
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from build import read
from paths import strokes, writecsv
from slice_cases import ROOT, SHAPES, box, key, profile, sha
from spacing_check import CASES, EXTENDED

NAMES = ("外观试装", "轻载", "一般承力", "高载")
LABELS = {"crosszag": "Cross Zag", "concentric": "同心"}
CHOICES = (CASES[2], EXTENDED[-1], CASES[1], CASES[3])
ARCHIVE = "A1-PETG-v2.0.1.zip"


def make():
    src = json.loads((ROOT / "config/a1.json").read_text("utf8"))
    keys = (ROOT / "config/a1_process_keys.txt").read_text("utf-8-sig").splitlines()
    assert len(keys) == len(set(keys)) == 307
    assert all(
        re.fullmatch("[a-z0-9_]+", k)
        and not re.search(
            r"^user|post_process|url|host|machine_|gcode$|token|serial|password|uuid", k
        )
        for k in keys
    )
    out = {}
    for j, (w, d, p) in enumerate(CHOICES):
        cfg = {k: src[k] for k in keys}
        name = f"PETG {j + 1:02d} {NAMES[j]} {w}圈 {d}% {LABELS[p]} @BBL A1"
        cfg.update(
            name=name,
            print_settings_id=name,
            wall_loops=str(w),
            sparse_infill_density=f"{d}%",
            sparse_infill_pattern=p,
            type="process",
            inherits="0.20mm Standard @BBL A1",
            compatible_printers=["Bambu Lab A1 0.4 nozzle"],
            version="2.9.0.89",
        )
        cfg["from"] = "User"
        assert cfg["enable_support"] == "0" and cfg["internal_solid_infill_pattern"] == "zig-zag"
        assert cfg["top_shell_layers"] == cfg["bottom_shell_layers"] == "5"
        assert cfg["layer_height"] == "0.2"
        assert all(isinstance(v, (str, list)) for v in cfg.values())
        out[name + ".json"] = (
            json.dumps(cfg, sort_keys=True, indent=4, ensure_ascii=False) + "\n"
        ).encode("utf8")
    return out


def test_cli(folder, exe):
    check = {x["case"]: x for x in read("data/v2/voxel.csv")}
    rows = []
    for path, spec in zip(make(), CHOICES, strict=True):
        actual = json.loads((folder / path).read_bytes())
        for shape in ("beam", "thin"):
            code = key((shape, *spec, 1))
            ref = check[code]
            session = folder / code
            session.mkdir(exist_ok=True)
            # Deliberately start with incorrect settings to check precedence.
            base = dict(
                profile(exe),
                wall_loops="3",
                sparse_infill_pattern="grid",
                sparse_infill_density="16%",
                top_shell_layers="4",
                bottom_shell_layers="3",
                outer_wall_speed=["100"],
            )
            box(session / "input.3mf", SHAPES[shape], base)
            subprocess.run(
                [
                    str(exe),
                    "--load-settings",
                    str(folder / path),
                    "--arrange",
                    "0",
                    "--slice",
                    "1",
                    "--export-3mf",
                    "output.3mf",
                    "input.3mf",
                ],
                cwd=session,
                check=True,
                timeout=120,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            with ZipFile(session / "output.3mf") as z:
                out = json.loads(z.read("Metadata/project_settings.config"))
                g = z.read("Metadata/plate_1.gcode")
            for k, v in actual.items():
                if k not in ("compatible_printers", "type", "version", "inherits", "name", "from"):
                    assert out[k] == v, (code, k, out[k], v)
            assert out["printer_settings_id"] == actual["compatible_printers"][0]
            assert out["filament_settings_id"] == base["filament_settings_id"]
            lines, _, layers, _ = strokes(g)
            time_text = re.search(rb"total estimated time: ([^\r\n]+)", g[:1024])[1]
            seconds = sum(
                int(t) * {"h": 3600, "m": 60, "s": 1}[unit]
                for t, unit in re.findall(r"(\d+)([hms])", time_text.decode())
            )
            grams = float(re.search(rb"total filament weight \[g\] : ([\d.]+)", g[:1024])[1])
            digest = sha(lines.astype("<f8").tobytes())
            assert digest == ref["paths_sha256"] and layers == SHAPES[shape][2] * 5
            assert seconds == int(ref["seconds"]) and grams == float(ref["grams"])
            rows.append(
                dict(
                    case=code,
                    profile_sha256=sha((folder / path).read_bytes()),
                    seconds=seconds,
                    grams=grams,
                    paths_sha256=digest,
                )
            )
            print(code, seconds, grams, flush=True)
    writecsv(ROOT / "data/v2/spacing_profiles.csv", rows)


def build(folder, exe=None):
    if folder.is_relative_to(ROOT):
        raise ValueError("Use an empty location outside the repository.")
    folder.mkdir(parents=True, exist_ok=True)
    items = make()
    for name, raw in items.items():
        p = folder / name
        if p.exists() and p.read_bytes() != raw:
            raise FileExistsError(name)
        p.write_bytes(raw)
    if exe:
        test_cli(folder, exe)
    target = folder / ARCHIVE
    with ZipFile(target, "w") as z:
        for name, raw in items.items():
            info = ZipInfo(name, (2026, 12, 17, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            z.writestr(info, raw, compress_type=ZIP_DEFLATED)
    with ZipFile(target) as z:
        assert z.namelist() == list(items)
        for k, v in items.items():
            assert z.read(k) == v
    print(ARCHIVE, sha(target.read_bytes()))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--exe", type=Path)
    args = parser.parse_args()
    build(args.folder.resolve(), args.exe.resolve() if args.exe else None)
