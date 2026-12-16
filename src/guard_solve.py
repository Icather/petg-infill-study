"""Lazy evaluation for the cost-witness screen. Only the GPU rebuild requires this module."""

import json
from functools import lru_cache

import cupy as cp
import numpy as np

from build import read
from criterion import compare
from dense_cases import DATA
from directional import Directional, compute, reference, relative
from elastic import Elastic
from guard import DIRECTION, VARIANTS
from simulate import TOL
from slice_cases import key
from study import feed
from texture import fabric
from texture_study import FP as TEX_FP
from variants import CASES, dimensions, make_density, run_case, toolpath
from variants import FP as ISO_FP
from voxelize import get


class Solver:
    def __init__(self, original, root, exe):
        self.original, self.root, self.exe = original, root, exe
        self.folder = root / "checks"
        self.folder.mkdir(exist_ok=True, parents=True)
        self.index = {
            r["case"]: r["paths_sha256"]
            for f in ("voxel", "integer", "one")
            for r in feed("data/v2/" + f + ".csv")
        }
        self.bases = {}
        self.previous = {}
        self.regular = {}
        if (DATA / "variants.csv").exists():
            for r in read("data/v2/variants.csv"):
                self.regular[r["case"], r["variant"]] = r
        self.aniso = {}
        if (DATA / "texture.csv").exists():
            for r in read("data/v2/texture.csv"):
                self.aniso[r["case"]] = r
        assert set(CASES) == set(VARIANTS) | {"primary"}

    @lru_cache(maxsize=4)
    def lines(self, job):
        return toolpath(self.original, self.root, job, self.exe, self.index[key(job)])[0]

    def record(self, k, row, variant):
        name = row["case"]
        if (name, variant) in self.previous:
            return self.previous[name, variant]
        isdir = variant in DIRECTION
        fp = TEX_FP if isdir else ISO_FP
        sh = row["shape"]
        job = (sh, *k, 1)
        assert key(job) == name
        digest = self.index[name]
        fn = self.folder / ((("direction" if isdir else variant) + "__" + name) + ".json")

        def pack(v, rec, a, b, tol=TOL):
            item = dict(
                case=name,
                variant=v,
                paths_sha256=digest,
                fp=fp,
                a=float(a),
                b=float(b),
                residual_axial=float(rec["residual_axial"]),
                residual_bending=float(rec["residual_bending"]),
                tolerance=tol,
            )
            self.previous[name, v] = item
            return item

        if fn.exists():
            old = json.loads(fn.read_text("utf8"))
            if old[0]["fp"] == fp and old[0]["paths_sha256"] == digest:
                for r in old:
                    self.previous[name, r["variant"]] = r
                return self.previous[name, variant]
        records = []
        if isdir:
            if name in self.aniso:
                rec = self.aniso[name]
                assert rec["fp"] == TEX_FP
                ratios = rec
            else:
                rho, _ = get(self.root / "one" if k[0] == 1 else self.root, name)
                box = Directional(rho.shape)
                m = fabric(self.lines(job), rho, box.step)
                baseline = (sh, "direction")
                if baseline not in self.bases:
                    self.bases[baseline] = reference(box)
                rec = compute(box, rho, m)
                ratios = relative(rec, self.bases[baseline])
                del box, m, rho
            for v in DIRECTION:
                crit = v.split("_")[-1]
                records.append(pack(v, rec, ratios["a_" + crit], ratios["b_" + crit]))
        else:
            opts = CASES[variant]
            tol = opts.get("tol", TOL)
            if (name, variant) in self.regular:
                rec = self.regular[name, variant]
                assert rec["fp"] == ISO_FP
                ratios = rec
            else:
                shape, step = dimensions(sh, opts)
                rho = make_density(self.lines(job), sh, opts)
                assert rho.shape == shape
                box = Elastic(shape, step, opts.get("nu", 0.38))
                baseline = (sh, variant)
                if baseline not in self.bases:
                    self.bases[baseline] = run_case(box, np.ones(shape), opts)
                rec = run_case(box, rho, opts)
                ratios = compare(rec, self.bases[baseline])
                del box, rho
            records.append(pack(variant, rec, ratios["a_q99"], ratios["b_q99"], tol))
        tmp = fn.with_suffix(".tmp")
        tmp.write_text(json.dumps(records, allow_nan=False), encoding="utf8")
        tmp.replace(fn)
        if variant in ("xy02", "xy03"):
            cp.get_default_memory_pool().free_all_blocks()
        return self.previous[name, variant]
