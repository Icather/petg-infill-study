"""Exploratory X/Y cross-slicer reconstruction on an external test geometry.

This checks association, not calibration. No external executable, macro, G-code
or project is loaded. Only open data fields specify overrides on our A1 profile.
"""

import argparse
import gzip
import json
from pathlib import Path
import numpy as np
from scipy.stats import spearmanr
import paths
from external import groups
from slice_cases import SHAPES, key, run, profile, ROOT, sha

OUT = ROOT / "results"
RAW = ROOT / "data/external/reconstructed.csv"


def jobs(exe, cache):
    base = profile(exe)
    records = []
    for r in groups():
        ori = r["OR"]
        if ori not in ("X", "Y"):
            continue
        geo = "ext" + r["Exp"]
        SHAPES[geo] = (150, 15, 6) if ori == "X" else (150, 6, 15)
        _, width, h = SHAPES[geo]
        pat = {"Cubic": "cubic", "Grid": "grid", "Rectilinear": "zig-zag"}[r["IP"]]
        surf = {"Rectilinear": "zig-zag", "Monotonic": "monotonic", "Monotonic line": "monotonicline"}[
            r["SP"]
        ]
        case = geo, int(r["WL"]), round(float(r["ID"]) * 100), pat, 1
        cfg = dict(
            base,
            wall_generator="arachne",
            layer_height=r["LH"],
            initial_layer_print_height=r["LH"],
            filament_flow_ratio=["0.85"],
            nozzle_temperature=[r["NT"]],
            nozzle_temperature_initial_layer=[r["NT"]],
            bottom_shell_layers=r["SL"],
            top_shell_layers=r["SL"],
            internal_solid_infill_pattern="monotonic",
            bottom_surface_pattern=surf,
            top_surface_pattern=surf,
            inner_wall_speed=[r["VW"]],
            outer_wall_speed=[r["VW"]],
            sparse_infill_speed=[r["VI"]],
            internal_solid_infill_speed=[r["VI"]],
            top_surface_speed=[r["VS"]],
        )
        for k in (
            "line_width",
            "initial_layer_infill_line_width",
            "initial_layer_line_width",
            "outer_wall_line_width",
            "inner_wall_line_width",
            "top_surface_line_width",
            "sparse_infill_line_width",
            "internal_solid_infill_line_width",
        ):
            cfg[k] = str(round(0.4 * float(r["LW"]), 4))
        run(exe, cache, cfg, case)
        rec = json.loads((cache / (key(case) + ".json")).read_text("utf8"))
        gc = gzip.open(cache / (key(case) + ".gz"), "rb").read()
        assert sha(gc) == rec["gcode_sha256"]
        lines, by_role, n, ns = paths.strokes(gc)
        pitch = float(r["LH"])
        assert abs(n * pitch - h) <= pitch + 0.001
        saved = paths.PITCH
        try:
            paths.PITCH = pitch
            m = paths.sections(lines, n * pitch, width)
            points = [paths.indices(m, e, n * pitch)[0] for e in (0, 0.5, 1)]
        finally:
            paths.PITCH = saved
        records.append(
            dict(
                exp=r["Exp"],
                orientation=ori,
                layer_count=n,
                sparse_layers=ns,
                estimated_g=rec["grams"],
                A0=round(points[0], 6),
                A1=round(points[1], 6),
                A2=round(points[2], 6),
                path_hash=sha(lines.astype("<f8").tobytes()),
                warnings=rec["warnings"],
            )
        )
    assert len(records) == 74
    paths.writecsv(RAW, records)


def stats():
    import csv

    src = {r["Exp"]: r for r in groups()}
    with RAW.open(encoding="utf8") as file:
        rows = list(csv.DictReader(file))
    assert len({r["exp"] for r in rows}) == 74
    rng = np.random.default_rng(20261216)
    result = []
    for o in ["X", "Y", "Y_sparse"]:
        part = [
            r
            for r in rows
            if r["orientation"] == o[0] and (o != "Y_sparse" or int(r["sparse_layers"]) > 0)
        ]
        assert len(part) == (21 if o == "Y_sparse" else 37)
        y = np.array([src[r["exp"]]["UTS"] for r in part])
        for feature in ["A0", "A1", "A2", "FL", "ID", "WL"]:
            x = np.array([float(r.get(feature, src[r["exp"]].get(feature))) for r in part])
            rho = spearmanr(x, y).statistic
            from scipy.stats import rankdata

            ix = rng.integers(0, len(y), (5000, len(y)))

            def stdrank(v):
                a = rankdata(v[ix], axis=1)
                a -= a.mean(axis=1, keepdims=True)
                return a / np.linalg.norm(a, axis=1, keepdims=True)

            lo, hi = np.quantile((stdrank(x) * stdrank(y)).sum(axis=1), [0.025, 0.975])
            result.append(
                dict(
                    orientation=o,
                    feature=feature,
                    n=len(y),
                    rho=round(rho, 5),
                    low=round(lo, 5),
                    high=round(hi, 5),
                )
            )
    paths.writecsv(OUT / "transfer.csv", result)
    for r in result:
        print(r)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--exe", type=Path)
    p.add_argument("--cache", type=Path)
    args = p.parse_args()
    if args.exe:
        assert args.cache
        args.cache.mkdir(exist_ok=True, parents=True)
        jobs(args.exe.resolve(), args.cache)
    stats()
