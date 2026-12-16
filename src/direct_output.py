"""Read Bambu Studio's normal --outputdir result without packaging a sliced 3MF.

Used only for the listed cases where the separate 3MF export did not finish.
The input model, profile, extrusions, placement and CLI slicer are unchanged.
"""

import gzip
import json
import os
import re
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from slice_cases import SHAPES, box, key, sha

DIRECT = {("thin", 8, 1, "2dlattice", 1), ("thin", 3, 9, "3dhoneycomb", 1)}
MATCH_FIELDS = """printer_settings_id filament_settings_id filament_max_volumetric_speed
filament_flow_ratio wall_loops sparse_infill_pattern sparse_infill_density top_shell_layers
bottom_shell_layers internal_solid_infill_pattern layer_height infill_direction enable_support
enable_arc_fitting slow_down_for_layer_cooling slow_down_layer_time slow_down_min_speed
use_relative_e_distances""".split()


def header_duration(header):
    """Studio writes day fields on long prints. Reject partial matches and unknown units."""
    match = re.search(r"total estimated time:\s*([^\r\n;]+)", header)
    if not match:
        raise ValueError("No total estimated time")
    duration = match.group(1).strip()
    units = re.fullmatch(r"(?:(\d+)d\s*)?(?:(\d+)h\s*)?(?:(\d+)m\s*)?(?:(\d+)s)?", duration)
    if not duration or not units:
        raise ValueError("Unsupported duration " + duration)
    return sum(int(x or 0) * s for x, s in zip(units.groups(), (86400, 3600, 60, 1), strict=True))


def parse(folder, cfg, case):
    geo, w, d, a, r = case
    result = json.loads((folder / "result.json").read_text("utf8"))
    assert (
        result["return_code"] == 0
        and result["plate_index"] == 1
        and len(result["sliced_plates"]) == 1
    )
    assert result["wall_loops"] == w and result["sparse_infill_density"] == d
    plate = result["sliced_plates"][0]
    assert len(plate["filaments"]) == 1
    if case in DIRECT:
        assert not plate["warning_message"]
    raw = (folder / "plate_1.gcode").read_bytes()
    assert raw[-1024:].rstrip().endswith(b"; EXECUTABLE_BLOCK_END")
    header = raw[:650].decode("utf8", "replace")
    assert f"BambuStudio {cfg['version']}" in header
    assert f"total layer number: {SHAPES[geo][2] * 5}\n" in header
    assert raw.count(b"; CHANGE_LAYER") == SHAPES[geo][2] * 5 and b"; FEATURE: Support" not in raw
    settings = {
        k.decode(): v.decode("utf8").strip().strip('"')
        for k, v in re.findall(rb"^; (\w+) = (.*)$", raw[: raw.index(b"; CONFIG_BLOCK_END")], re.M)
    }
    for k in MATCH_FIELDS:
        ref = cfg[k]
        if isinstance(ref, list):
            assert len(ref) == 1
            ref = ref[0]
        assert settings[k] == str(ref), (k, settings[k], ref)
    seconds = int(plate["total_predication"])
    grams = round(plate["filaments"][0]["total_used_g"], 2)
    assert header_duration(header) == seconds, (header_duration(header), seconds)
    assert grams == float(re.search(r"total filament weight \[g\] : ([0-9.]+)", header)[1])
    rec = dict(
        case=key(case),
        shape=geo,
        walls=w,
        density=d,
        pattern=a,
        rep=r,
        seconds=seconds,
        grams=grams,
        warnings=plate["warning_message"],
        config_sha256=sha(json.dumps(cfg, sort_keys=True).encode()),
        gcode_sha256=sha(raw),
        transport="direct_gcode",
    )
    return raw, rec


def output(exe, cache, cfg, case):
    # No communication with hardware. Only indexed, complete CLI outputs are accepted.
    with TemporaryDirectory(dir=cache) as temp:
        work = Path(temp)
        folder = work / "direct"
        folder.mkdir()
        box(work / "in.3mf", SHAPES[case[0]], cfg)
        cmd = [str(exe), "--arrange", "0", "--slice", "1", "--outputdir", "direct", "in.3mf"]
        subprocess.run(
            cmd,
            cwd=work,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
            check=True,
            timeout=240,
        )
        raw, row = parse(folder, cfg, case)
        blob = work / "roads.gz"
        with gzip.open(blob, "wb", compresslevel=1) as stream:
            stream.write(raw)
        dest = work / "result.json"
        dest.write_text(json.dumps(row), "utf8")
        blob.replace(cache / (row["case"] + ".gz"))
        dest.replace(cache / (row["case"] + ".json"))
        return row
