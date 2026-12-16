"""Lossless public voxel archive by wall count. No G-code or machine metadata.

Blocks are stored as separate .zst frames inside an uncompressed ZIP container.
They contain only concatenated, split-byte uint16 cell volumes. Extraction uses
a fixed list of locally constructed filenames, never ZIP members as pathnames.
"""

import argparse
import csv
import hashlib
import io
import json
import math
import time
from collections import defaultdict
from pathlib import Path
from zipfile import ZIP_STORED, ZipFile, ZipInfo

import numpy as np
import zstandard as zstd

from all_patterns import LABELS
from onewall import ACCEPTED
from slice_cases import ROOT, key, sha

DIM = {"beam": (60, 60, 120), "thin": (30, 60, 120)}
FIELDS = ("arm", "case", "shape", "frame", "index", "encoded_sha256")
M = 24


def schedule(w):
    if not 1 <= w <= 8:
        raise ValueError("Use one of 1–8 walls")
    cursor = 0
    for arm in ("main", "coupled"):
        for s in DIM:
            for p in LABELS if arm == "main" else ["lockedzag"]:
                for d in range(1, 101 if p in ACCEPTED else 100):
                    f = f"blocks/{cursor // M:03d}.zst"
                    yield dict(
                        arm=arm, case=key((s, w, d, p, 1)), shape=s, frame=f, index=str(cursor % M)
                    )
                    cursor += 1
    assert cursor == 4566


def folder(base, w, arm):
    parent = base / "one" if w == 1 else base
    return parent / "locked" if arm == "coupled" else parent


def groups(w):
    data = defaultdict(list)
    for item in schedule(w):
        data[item["frame"]].append(item)
    return data


def entry(name):
    info = ZipInfo(name, (2026, 12, 16, 0, 0, 0))
    info.compress_type = ZIP_STORED
    info.create_system = 3
    info.external_attr = 0o100644 << 16
    return info


def rearrange(q):
    return np.ascontiguousarray(q.view(np.uint8).reshape(-1, 2).T).tobytes()


def recover(raw, shape):
    if len(raw) != math.prod(shape) * 2:
        raise ValueError("Wrong cell count")
    a = np.frombuffer(raw, dtype=np.uint8).reshape(2, -1)
    return np.ascontiguousarray(a.T).view("<u2").reshape(shape)


def write_pack(w, cache, output):
    rows = []
    t0 = time.monotonic()
    tmp = output.with_suffix(".part")
    encoder = zstd.ZstdCompressor(level=7, write_checksum=True, write_content_size=True, threads=0)
    with ZipFile(tmp, "w") as bundle:
        for i, (name, chunk) in enumerate(groups(w).items()):
            parts = []
            for spec in chunk:
                base = folder(cache, w, spec["arm"])
                with np.load(base / "voxel" / (spec["case"] + ".npz"), allow_pickle=False) as obj:
                    q = obj["q"]
                    data = json.loads(str(obj["meta"]))
                assert q.dtype == np.dtype("<u2") and q.shape == DIM[spec["shape"]]
                assert data["case"] == spec["case"] and sha(q.tobytes()) == data["encoded_sha256"]
                rows.append(dict(**spec, encoded_sha256=data["encoded_sha256"]))
                parts.append(rearrange(q))
            bundle.writestr(entry(name), encoder.compress(b"".join(parts)))
            if (i + 1) % 30 == 0:
                print("packed", w, len(rows), round(time.monotonic() - t0, 1), flush=True)
        content = io.StringIO()
        writer = csv.DictWriter(content, fieldnames=FIELDS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
        bundle.writestr(entry("index.csv"), content.getvalue())
    verify(w, tmp, expected=None)
    tmp.replace(output)


def known(w):
    out = {}
    for arm, stems in (
        ("main", ("one",) if w == 1 else ("voxel", "integer")),
        ("coupled", ("one_locked",) if w == 1 else ("locked",)),
    ):
        for stem in stems:
            with (ROOT / f"data/v2/{stem}.csv").open(encoding="utf8") as f:
                for r in csv.DictReader(f):
                    if int(r["walls"]) == w:
                        out[arm, r["case"]] = r["encoded_sha256"]
    assert len(out) == 4566
    return out


def restore(out, w, rec, q):
    to = folder(out, w, rec["arm"]) / "voxel"
    to.mkdir(exist_ok=True, parents=True)
    dest = to / (rec["case"] + ".npz")
    if not dest.resolve().is_relative_to(out.resolve()):
        raise ValueError("Unsafe target")
    if dest.exists():
        with np.load(dest, allow_pickle=False) as f:
            if sha(f["q"].tobytes()) != rec["encoded_sha256"]:
                raise FileExistsError(dest)
        return
    tmp = dest.with_suffix(".restore")
    with tmp.open("xb") as stream:
        np.savez_compressed(stream, q=q, meta=json.dumps(rec))
    tmp.replace(dest)


def verify(w, source, expected, restore_to=None, selected=None):
    t0 = time.monotonic()
    read = zstd.ZstdDecompressor()
    plan = groups(w)
    if restore_to is not None and restore_to.resolve().is_relative_to(ROOT):
        raise ValueError("Choose an external directory")
    with ZipFile(source) as bundle:
        assert len(bundle.namelist()) == len(plan) + 1 and set(bundle.namelist()) == set(plan) | {
            "index.csv"
        }
        assert bundle.getinfo("index.csv").file_size < 2**20
        meta = list(csv.DictReader(io.StringIO(bundle.read("index.csv").decode("ascii"))))
        assert len(meta) == 4566
        for a, b in zip(meta, schedule(w), strict=True):
            assert set(a) == set(FIELDS) and all(a[k] == v for k, v in b.items())
            assert len(a["encoded_sha256"]) == 64
            if expected is not None:
                assert a["encoded_sha256"] == expected[a["arm"], a["case"]]
        seen = 0
        for i, (name, chunk) in enumerate(plan.items()):
            if selected and not any((m["arm"], m["case"]) in selected for m in chunk):
                continue
            size = sum(math.prod(DIM[m["shape"]]) * 2 for m in chunk)
            assert bundle.getinfo(name).file_size <= size + 65536
            compressed = bundle.read(name)
            if zstd.frame_content_size(compressed) != size:
                raise ValueError("Unexpected frame size")
            raw = read.decompress(compressed, max_output_size=size)
            ptr = 0
            for j, m in enumerate(chunk):
                n = math.prod(DIM[m["shape"]]) * 2
                rec = meta[i * M + j]
                if not selected or (m["arm"], m["case"]) in selected:
                    q = recover(raw[ptr : ptr + n], DIM[m["shape"]])
                    assert sha(q.tobytes()) == rec["encoded_sha256"]
                    if restore_to is not None:
                        restore(restore_to, w, rec, q)
                    seen += 1
                ptr += n
            assert ptr == len(raw)
    assert seen == (len(selected) if selected else 4566)
    print("verified", w, seen, source.stat().st_size, round(time.monotonic() - t0, 1), flush=True)


def filename(w):
    return f"PETG-voxels-w{w}.zip"


def main():
    p = argparse.ArgumentParser()
    p.add_argument(
        "directory", type=Path, help="download or staging directory outside this repository"
    )
    p.add_argument("--walls", type=int, nargs="+", default=range(1, 9))
    p.add_argument("--build", type=Path, help="local slicer cache for maintainers")
    p.add_argument("--restore", type=Path, help="external voxel cache output")
    p.add_argument("--case", action="append")
    p.add_argument("--coupled", action="store_true")
    p.add_argument("--stage-only", action="store_true", help="only while making the source CSVs")
    a = p.parse_args()
    if not __debug__:
        p.error("Do not disable assertions")
    if (a.case or a.coupled) and (len(a.walls) != 1 or not a.case):
        p.error("name one wall count and at least one case")
    if a.stage_only and (not a.build or a.restore or a.case):
        p.error("--stage-only requires --build alone")
    if a.directory.resolve().is_relative_to(ROOT):
        p.error("Keep the archives outside the repository")
    a.directory.mkdir(exist_ok=True, parents=True)
    selected = {("coupled" if a.coupled else "main", f) for f in a.case or ()}
    for w in a.walls:
        path = a.directory / filename(w)
        if a.build and not path.exists():
            write_pack(w, a.build.resolve(), path)
        if not a.stage_only:
            verify(w, path, known(w), a.restore, selected)
        with path.open("rb") as f:
            print(hashlib.file_digest(f, "sha256").hexdigest(), path.name, flush=True)


if __name__ == "__main__":
    main()
