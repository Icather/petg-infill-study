"""Join the three sources (Studio, clipped toolpaths, FE results) without imputation."""

import csv
import json
from pathlib import Path

import numpy as np

from all_patterns import LABELS
from build import read
from dense_cases import OUT, SHAPES
from paths import writecsv
from rank import frontier_flags, tag
from slice_cases import BASELINES, ROOT

CRITERIA = ("q99", "stiffness", "q95", "q999", "peak", "layer", "principal", "center")
MODES = ("beam_a", "beam_b", "thin_a", "thin_b")
COSTS = ("beam_seconds", "beam_grams", "thin_seconds", "thin_grams")
HILBERT = (6, 100, "hilbertcurve")
STRAIGHT = (6, 100, "zig-zag")
CONTROL = [*BASELINES[:3], HILBERT, None]
LEVELS = ("fit", "light", "general", "high", "ultra")
NAMES = ("外观试装", "轻载", "一般承力", "高载", "超高载")
SUPPORT = (0.15, 0.20)
BALANCED = {8, *range(5, 96, 5), 98, 99}
PN = {p: i for i, p in enumerate(LABELS)}


def setting(r):
    return int(r["walls"]), int(r["density"]), r["pattern"]


def setting_from_label(name):
    w, d, p = name.split("-", 2)
    return int(w[:-1]), int(d), p


def feed(path):
    with (ROOT / path).open(newline="", encoding="utf8") as f:
        yield from csv.DictReader(f)


def merged(full=True, cache=None, snapshot=False):
    """The frozen subset and full grid have separate, explicit input paths."""
    inputdata = {}
    for name in ("runs", "e2", "fine"):
        for r in feed("data/slice/" + name + ".csv"):
            if r["rep"] == "1" and r["shape"] in SHAPES:
                assert r["case"] not in inputdata
                inputdata[r["case"]] = r
    for name in ("roof", "fine_roof"):
        for r in feed("data/slice/" + name + ".csv"):
            inputdata[r["case"]].update(r)
    for r in feed("data/v2/dense.csv"):
        if r["status"] == "ok":
            assert r["case"] not in inputdata
            inputdata[r["case"]] = r
    for r in feed("data/v2/dense_roof.csv"):
        inputdata[r["case"]].update(r)
    for r in feed("data/v2/voxel.csv"):
        old = inputdata[r["case"]]
        for k in (
            "pattern",
            "seconds",
            "grams",
            "shape",
            "sparse_layers",
            "walls",
            "density",
            "paths_sha256",
            "gcode_sha256",
        ):
            assert old[k] == r[k], (k, old["case"])
        old.update(r)
    assert len(inputdata) == 8224
    if full:
        for r in feed("data/v2/integer.csv"):
            assert r["case"] not in inputdata
            inputdata[r["case"]] = r
        assert len(inputdata) == 30576
        for r in feed("data/v2/one.csv"):
            assert r["case"] not in inputdata and r["walls"] == "1"
            inputdata[r["case"]] = r
        assert len(inputdata) == 34944
    if snapshot:
        assert not full and cache is None
        source = feed("data/v2/snapshot_solve.csv")
    elif cache:

        def subset():
            for p in (Path(cache) / "solve").glob("*.json"):
                if p.stem in inputdata or p.stem.startswith("ideal_"):
                    yield json.loads(p.read_text("utf8"))

        source = subset()
    else:
        files = ["data/v2/fea.csv"]
        if full:
            files.extend(["data/v2/fea_integer.csv", "data/v2/fea_one.csv"])
        source = (r for f in files for r in feed(f))
    base = {}
    solved = set()
    for row in source:
        name = row["case"]
        assert (
            int(row["converged"]) == 1
            and max(float(row[k]) for k in ("residual_axial", "residual_bending")) < 0.00002
        )
        if name.startswith("ideal_"):
            assert row["shape"] not in base
            base[row["shape"]] = row
            continue
        assert name in inputdata and name not in solved
        obs = inputdata[name]
        assert obs["shape"] == row["shape"] and obs["encoded_sha256"] == row["encoded_sha256"]
        obs.update(row)
        solved.add(name)
    assert set(base) == set(SHAPES)
    if snapshot:
        assert len(solved) == 7688
    elif not cache:
        assert len(solved) == len(inputdata)
    zero = {(r["shape"], int(r["walls"])): r for r in read("data/v2/empty_beams.csv")}
    for name, r in inputdata.items():
        if name not in solved:
            continue
        s = r["shape"]
        sol = base[s]
        w, d, p = setting(r)
        assert sol["model"] == r["model"]
        delta_sec = int(r["seconds"]) - int(zero[s, w]["seconds"])
        delta_m = round(float(r["grams"]) - float(zero[s, w]["grams"]), 2)
        rec = dict(
            case=name,
            shape=s,
            walls=w,
            density=d,
            pattern=p,
            seconds=int(r["seconds"]),
            grams=float(r["grams"]),
            delta_seconds=delta_sec,
            delta_g=delta_m,
            sparse_layers=int(r["sparse_layers"]),
            sparse_g=float(r["sparse_g"]),
            wall_g=float(r["wall_g"]),
            d99=float(r["d99"]),
            max_gap_mm=float(r["max_gap_mm"]),
            material=float(r["material"]),
            overlap=float(r["overlap_fraction"]),
        )
        for m, k in (("a", "ax"), ("b", "bend")):
            stiffness = float(r[k]) / float(sol[k])
            for c in CRITERIA:
                field = m + "_" + c
                rec[field] = (
                    stiffness
                    if c == "stiffness"
                    else stiffness * float(sol[field]) / float(r[field])
                )
        yield rec


def paired(rows, partial=False):
    by = {}
    for r in rows:
        k = setting(r)
        duo = by.setdefault(k, {})
        assert r["shape"] not in duo
        duo[r["shape"]] = r
    for k, duo in sorted(by.items()):
        if partial and len(duo) != 2:
            continue
        assert set(duo) == set(SHAPES)
        yield k, tuple(duo[s] for s in SHAPES)


class Study:
    """All rows align with sorted triples; all four mechanical components remain separate."""

    def __init__(self, points, partial=False):
        self.keys, self.rows = zip(*paired(points, partial))
        self.loc = {k: i for i, k in enumerate(self.keys)}
        self.n = n = len(self.keys)
        self.w = np.array([k[0] for k in self.keys])
        self.d = np.array([k[1] for k in self.keys])
        self.p = np.array([PN[k[2]] for k in self.keys])
        self.cost = np.array(
            [[r[field] for r in pair for field in ("seconds", "grams")] for pair in self.rows]
        )
        self.support = np.array(
            [[r[field] for r in pair for field in ("d99", "max_gap_mm")] for pair in self.rows]
        )
        self.cap = self.support[self.loc[BASELINES[0]]] + np.tile(SUPPORT, 2)
        self.roof2 = (self.support <= self.cap + 1e-9).reshape(n, 2, 2).all(axis=2)
        self.roof = self.roof2.all(axis=1)
        self.scores = {
            c: np.array([[r[m + "_" + c] for r in pair for m in ("a", "b")] for pair in self.rows])
            for c in CRITERIA
        }
        self.s = self.scores["q99"]
        self.minimum = self.s.min(axis=1)
        self.balanced = (self.w > 1) & np.isin(self.d, list(BALANCED))
        self.first = (
            self.balanced
            | ((self.d == 100) & (self.w > 1))
            | np.array([k in FIRST for k in self.keys])
        )
        assert self.cost.shape == self.support.shape == self.s.shape == (n, 4)
        assert np.isfinite(self.s).all() and self.s.min() > 0 and self.cost.min() > 0

    def targets(self, level, criterion="q99", reference=None, ultra=0.95, cumulative=False):
        t = np.zeros(4)
        if level == 4:
            t[:] = ultra
        elif level:
            t[:] = self.scores[criterion][self.loc[reference or CONTROL[level]]]
            if level == 1:
                t[1::2] = 0
        if cumulative and level > 1:
            t = np.maximum(t, self.targets(level - 1, criterion, cumulative=True))
        return t

    def allowed(
        self,
        level,
        criterion="q99",
        subset=None,
        reference=None,
        ultra=0.95,
        cumulative=False,
        scale=1.0,
        roof=True,
        modes=None,
    ):
        target = self.targets(level, criterion, reference, ultra, cumulative) * scale
        ok = self.scores[criterion] + 1e-12 >= target
        ok = ok.all(axis=1) if modes is None else ok[:, modes].all(axis=1)
        if roof:
            ok &= self.roof
        if subset is not None:
            ok &= subset
        return ok

    def order(self, mask, columns=(0, 1, 2, 3), weights=None, front=True):
        ix = np.flatnonzero(mask)
        if not len(ix):
            return []
        cost = self.cost[ix][:, columns]
        diff = cost / cost.min(axis=0) - 1
        excess = diff.max(axis=1) if weights is None else diff @ np.array(weights)
        avg = diff.mean(axis=1)
        flags = frontier_flags(cost) if front else [False] * len(ix)
        sort = np.lexsort((ix, avg, excess))
        return [(int(ix[i]), float(excess[i]), bool(flags[i])) for i in sort]

    def record(self, i):
        k = self.keys[i]
        w, d, p = k
        return dict(
            setting=tag(k),
            walls=w,
            density=d,
            pattern=p,
            **{key: self.cost[i, j] for j, key in enumerate(COSTS)},
            **{key: self.s[i, j] for j, key in enumerate(MODES)},
            weakest=self.minimum[i],
        )

    def export(self):
        OUT.mkdir(exist_ok=True, parents=True)
        pts = []
        for i, pair in enumerate(self.rows):
            for j, r in enumerate(pair):
                pts.append(dict(**r, roof_ok=int(self.roof2[i, j]), pair_ok=int(self.roof[i])))
        writecsv(OUT / "points.csv", pts)
        records = [
            dict(**self.record(i), roof_ok=int(self.roof[i]), initial=int(self.first[i]))
            for i in range(self.n)
        ]
        writecsv(OUT / "pairs.csv", records)
        return records


FIRST = {setting(r) for r in feed("data/slice/fine.csv")}


def load_study(full=True, cache=None):
    st = Study(merged(full, cache), partial=cache is not None)
    if not cache:
        assert st.n == (17472 if full else 4112)
        assert st.first.sum() == 4112
        assert st.balanced.sum() == 22 * 7 * 22
        if full:
            assert (st.d < 100).sum() == 22 * 8 * 99
    return st


if __name__ == "__main__":
    st = load_study()
    st.export()
    print(st.n, "paired print configurations,", st.roof.sum(), "inside beam roof caps")
