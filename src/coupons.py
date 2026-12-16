"""Four public, independently generated test geometries. No user-specific CAD is needed."""

import argparse
import gzip
import json
import time
from collections import Counter
from functools import lru_cache
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

import numpy as np
import shapely as sg

import slice_cases as cli
from all_patterns import LABELS
from build import read
from dense_cases import DATA
from onewall import ACCEPTED
from paths import AREA, strokes, writecsv
from slice_cases import ROOT, key, profile, run, sha
from study import setting

TITLES = {"hole": "中心圆孔", "waist": "平滑缩颈", "slot": "单边开槽", "elbow": "直角臂"}
THICKNESS = (6, 12)
MAIN = ("concentric", "zig-zag", "hilbertcurve")
TEMPLATE = cli.box


@lru_cache(maxsize=4)
def border(kind):
    if kind == "elbow":
        # 36 mm square minus a quadrant, with 3 mm radius on the re-entrant corner.
        obj = sg.box(-18, -18, 18, 18).difference(sg.box(-1, -1, 30, 30).buffer(3, quad_segs=24))
    else:
        beam = sg.box(-80, -12, 80, 12)
        if kind == "hole":
            obj = beam.difference(sg.Point(0, 0).buffer(5, quad_segs=40))
        elif kind == "slot":
            obj = beam.difference(sg.box(-4, 4, 4, 20).buffer(2, quad_segs=20))
        elif kind == "waist":
            # Width is 12 on |x| <= 2, 24 on |x| >= 14. Tangent joins.
            x = np.r_[-80.0, np.linspace(-14, -2, 49), np.linspace(2, 14, 49), 80.0]
            y = 9.0 - 3.0 * np.cos(np.pi * np.clip((abs(x) - 2) / 12.0, 0.0, 1.0))
            obj = sg.Polygon([*zip(x, -y), *zip(x[::-1], y[::-1])])
        else:
            raise ValueError(kind)
    assert obj.is_valid and obj.geom_type == "Polygon"
    return sg.orient_polygons(obj)


def dims(kind, height):
    return (36, 36, height) if kind == "elbow" else (160, 24, height)


def grid(kind, height, xy):
    lx, ly = (36, 36) if kind == "elbow" else (48, 24)
    nz, ny, nx = round(height / 0.2), round(ly / xy), round(lx / xy)
    return (nz, ny, nx), (lx / nx, ly / ny, height / nz)


@lru_cache(maxsize=24)
def solid(kind, height, xy):
    shape, (hx, hy, hz) = grid(kind, height, xy)
    nz, ny, nx = shape
    face = border(kind)
    lo = (np.arange(nx) - nx / 2) * hx
    up = (np.arange(ny) - ny / 2) * hy
    cells = sg.box(lo[None, :], up[:, None], lo[None, :] + hx, up[:, None] + hy)
    fraction = sg.area(sg.intersection(face, cells)) / (hx * hy)
    target = face.intersection(sg.box(-nx * hx / 2, -ny * hy / 2, nx * hx / 2, ny * hy / 2)).area
    assert abs(fraction.sum() * hx * hy - target) < 1.0e-7
    return np.tile(fraction.clip(0.0, 1.0), (nz, 1, 1))


@lru_cache(maxsize=8)
def mesh(kind, height):
    face = border(kind)
    loops = [[tuple(x) for x in r.coords[:-1]] for r in [face.exterior, *face.interiors]]
    vertices = [x for loop in loops for x in loop]
    n = len(vertices)
    index = {p: i for i, p in enumerate(vertices)}
    assert len(index) == n
    pts = np.array([(*v, z) for z in (0, height) for v in vertices])
    faces = []
    for tri in sg.constrained_delaunay_triangles(face).geoms:
        a, b, c = [index[p] for p in sg.orient_polygons(tri).exterior.coords[:-1]]
        faces.extend(((a, c, b), (n + a, n + b, n + c)))
    for loop in loops:
        for x, y in zip(loop, loop[1:] + loop[:1]):
            a, b = index[x], index[y]
            faces.extend(((a, b, n + b), (a, n + b, n + a)))
    edges = Counter((f[i], f[(i + 1) % 3]) for f in faces for i in range(3))
    assert all(v == 1 and edges[y, x] == 1 for (x, y), v in edges.items())
    a, b, c = pts[faces].transpose(1, 0, 2)
    assert np.linalg.norm(np.cross(b - a, c - a), axis=1).min() > 1.0e-9
    volume = np.sum(a * np.cross(b, c)) / 6
    assert abs(volume - height * face.area) < 1.0e-6
    assert len(pts) - len(edges) // 2 + len(faces) == 2 - 2 * len(face.interiors)
    return pts, np.array(faces), float(volume)


def write3mf(path, dimensions, config, kind):
    pts, tris, _ = mesh(kind, dimensions[-1])
    vs = "".join('<vertex x="%.12g" y="%.12g" z="%.12g"/>' % tuple(p) for p in pts)
    fs = "".join('<triangle v1="%d" v2="%d" v3="%d"/>' % tuple(f) for f in tris)
    TEMPLATE(path, dimensions, config)
    with ZipFile(path) as z:
        files = {name: z.read(name) for name in z.namelist()}
    mid = "3D/3dmodel.model"
    src = files[mid].decode()
    xml = (
        src[: src.index("<vertices>")]
        + "<vertices>"
        + vs
        + "</vertices><triangles>"
        + fs
        + "</triangles>"
        + src[src.index("</mesh>") :]
    )
    xml = xml.replace('name="coupon"', f'name="{TITLES[kind]}{dimensions[-1]}毫米"')
    xml = xml.replace(f"1 {128 - dimensions[0] / 2} {128 - dimensions[1] / 2} 0", "1 128 128 0")
    assert '1 128 128 0"' in xml
    files[mid] = xml.encode("utf8")
    with ZipFile(path, "w", ZIP_DEFLATED) as z:
        for name, data in files.items():
            z.writestr(name, data)


def choices(early=False):
    specs = [(6, 100, p) for p in MAIN]
    specs.extend((w, 100, p) for w in (6, 1) for p in LABELS if p in ACCEPTED)
    specs.extend((6, d, p) for d in (50, 99) for p in LABELS)
    specs.extend((6, 25, p) for p in ("grid", "hilbertcurve", "octagramspiral"))
    if not early:
        for stem in ("resistant", "guarded", "five_levels", "alternatives"):
            for row in read(f"results/v2/{stem}.csv"):
                if row["status"] == "eligible":
                    specs.append(setting(row))
    return list(dict.fromkeys(specs))


def jobs(early=False):
    for spec in choices(early):
        for height in THICKNESS:
            for kind in TITLES:
                name = f"{kind}{height}"
                yield (name, *spec, 1), kind, height


def extract(folder, r):
    f = folder / (r["case"] + ".gz")
    with gzip.open(f) as stream:
        raw = stream.read()
    assert r["gcode_sha256"] == sha(raw)
    lines, role, n, sparse = strokes(raw)
    if "paths_sha256" in r:
        assert r["paths_sha256"] == sha(lines.astype("<f8").tobytes())
    return lines, role, n, sparse


def generate(exe, root, early=False, limit=0):
    if root.is_relative_to(ROOT):
        raise ValueError("Use a private external cache")
    cfg = profile(exe)
    f = root / "coupons"
    f.mkdir(exist_ok=True, parents=True)
    rows = []
    t0 = time.monotonic()
    for i, (job, kind, height) in enumerate(jobs(early)):
        if limit and i >= limit:
            break
        name = key(job)
        lx, ly, _ = cli.SHAPES[job[0]] = dims(kind, height)
        stem = f / (name + ".summary")
        vertices, faces, volume = mesh(kind, height)
        geometry = sha(vertices.astype("<f8").tobytes() + faces.astype("<u4").tobytes())
        if stem.exists():
            r = json.loads(stem.read_text("utf8"))
            assert r["mesh"] == geometry and (f / (name + ".gz")).is_file()
        else:
            try:
                cli.box = lambda path, dimensions, config: write3mf(path, dimensions, config, kind)
                run(exe, f, cfg, job)
            finally:
                cli.box = TEMPLATE
            r = json.loads((f / (name + ".json")).read_text("utf8"))
            lines, role, n, sparse = extract(f, r)
            assert n == height * 5
            assert np.max(np.abs(lines[:, [0, 2]])) <= lx / 2 + 0.1
            assert np.max(np.abs(lines[:, [1, 3]])) <= ly / 2 + 0.1
            assert np.ptp(lines[:, 0]) > lx - 1.5 and np.ptp(lines[:, 1]) > ly - 1.5
            r.update(
                geometry=kind,
                height=height,
                mesh=geometry,
                volume=volume,
                faces=len(faces),
                paths_sha256=sha(lines.astype("<f8").tobytes()),
                sparse_layers=sparse,
                sparse_g=round(role[b"Sparse infill"] * AREA * 0.00125, 6),
                wall_g=round((role[b"Outer wall"] + role[b"Inner wall"]) * AREA * 0.00125, 6),
            )
            stem.write_text(json.dumps(r, allow_nan=False), encoding="utf8")
        rows.append(r)
        if len(rows) % 20 == 0:
            print("Irregular shapes", len(rows), round(time.monotonic() - t0, 1), flush=True)
    if not limit:
        assert len(rows) == len(choices(early)) * 8
    writecsv(root / "coupons_preview.csv" if limit or early else DATA / "coupons.csv", rows)
    print("Closed geometries", len(rows), round(time.monotonic() - t0, 1), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--exe", type=Path, required=True)
    parser.add_argument("--cache", type=Path, required=True)
    parser.add_argument("--early", action="store_true")
    parser.add_argument("--limit", type=int, default=0)
    a = parser.parse_args()
    generate(a.exe.resolve(), a.cache.resolve(), a.early, a.limit)
