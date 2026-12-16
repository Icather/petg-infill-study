"""Five-level selection with adaptive top support checks on three additional geometries."""

import argparse
import gzip
import json
from pathlib import Path

import numpy as np

from build import read
from dense_cases import DATA, OUT
from footprint import diagnose
from paths import writecsv
from rank import tag
from slice_cases import BASELINES, SHAPES, key, profile, run, sha
from study import CONTROL, LEVELS, MODES, STRAIGHT, load_study, setting

WIDE = ("small", "panel", "block")
SHAPES.update(small=(40, 40, 20), panel=(160, 80, 12))
EXTRA = DATA / "tops.csv"
ADDITIONAL = ("nearest", "plateau", "printed95", "robust_high")
AUDIT = LEVELS + ADDITIONAL


def criterion_mask(st, name):
    if name in LEVELS:
        return st.allowed(LEVELS.index(name))
    if name == "printed95":
        return st.allowed(4, ultra=0.95 * st.s[st.loc[STRAIGHT]])
    if name == "robust_high":
        test = ("q99", "q95", "q999", "principal", "layer", "center")
        return np.logical_and.reduce([st.allowed(3, criterion=c) for c in test])
    if name in ("nearest", "plateau"):
        return st.roof.copy()
    raise ValueError(name)


def select_band(st, mask, name):
    if name in ("nearest", "plateau") and mask.any():
        loss = 0.005 if name == "plateau" else 0.0
        return mask & (st.minimum >= np.max(st.minimum[mask]) - loss - 1.0e-12)
    return mask


class TopAudit:
    def __init__(self, exe=None, cache=None):
        self.known = {}
        self.prior = {}
        self.new = {}
        self.exe, self.cache = exe, cache
        if exe:
            self.cfg = profile(exe)
            self.cache.mkdir(exist_ok=True, parents=True)
        for f in ("footprint", "extra_tops", "stress_tops"):
            for r in read("data/slice/" + f + ".csv"):
                s, k = r["shape"], setting(r)
                if (s, k) in self.known:
                    check = self.known[s, k]
                    assert r["config_sha256"] == check["config_sha256"]
                    assert r["seconds"] == check["seconds"] and r["grams"] == check["grams"]
                self.known[s, k] = r
        if EXTRA.exists() and not self.exe:
            self.prior = {(r["shape"], setting(r)): r for r in read(EXTRA)}
        self.checked = set()

    def check(self, k):
        self.checked.add(k)
        values = []
        for s in WIDE:
            if (s, k) not in self.known:
                if self.exe:
                    job = (s, *k, 1)
                    run(self.exe, self.cache, self.cfg, job)
                    stem = key(job)
                    row = json.loads((self.cache / (stem + ".json")).read_text("utf8"))
                    with gzip.open(self.cache / (stem + ".gz"), "rb") as f:
                        raw = f.read()
                    assert sha(raw) == row["gcode_sha256"]
                    row.update(diagnose(raw, s))
                    ref = self.known[s, BASELINES[0]]
                    row.update(D99_cap=float(ref["D99_cap"]), gap_cap=float(ref["gap_cap"]))
                    row.update(
                        eligible=int(
                            row["D99"] <= row["D99_cap"] and row["max_gap_mm"] <= row["gap_cap"]
                        )
                    )
                else:
                    row = self.prior[s, k]
                self.new[s, k] = row
                self.known[s, k] = row
            v = self.known[s, k]
            ref = self.known[s, BASELINES[0]]
            ok = (
                float(v["D99"]) <= float(ref["D99"]) + 0.15 + 1e-9
                and float(v["max_gap_mm"]) <= float(ref["max_gap_mm"]) + 0.20 + 1e-9
            )
            assert int(v["eligible"]) == int(ok)
            values.append(ok)
        return all(values)

    def row(self, k):
        return {
            s + "_" + field: self.known[s, k][field]
            for s in WIDE
            for field in ("seconds", "grams", "D99", "max_gap_mm", "eligible")
        }

    def save(self):
        if self.exe:
            if self.new:
                writecsv(EXTRA, list(self.new.values()))
        else:
            assert set(self.new) == set(self.prior)
        out = []
        for k in sorted(self.checked):
            out.append(dict(setting=tag(k), eligible=int(self.check(k)), **self.row(k)))
        writecsv(OUT / "top_audit.csv", out)


def finalists(st, audit, name, subset=None):
    """Eliminate infeasible nondominated settings. Dominated unknowns cannot beat a checked front."""
    remaining = criterion_mask(st, name)
    if subset is not None:
        remaining &= subset
    initial = int(remaining.sum())
    removed = 0
    cycles = 0
    while remaining.any():
        cycles += 1
        ok = select_band(st, remaining, name)
        order = st.order(ok)
        front = [(i, score) for i, score, flag in order if flag]
        assert front and front[0][0] == order[0][0]
        bad = [i for i, _ in front if not audit.check(st.keys[i])]
        if not bad:
            return initial, cycles, removed, ok, order
        remaining[bad] = False
        removed += len(bad)
    return initial, cycles, removed, remaining, []


def results(st, exe=None, cache=None, output=True):
    audit = TopAudit(exe, cache)
    winners = []
    fronts = []
    decisions = []
    near = []
    # An optional wide block at the 100% Hilbert reference hit a resource guard.
    # If this setting competes in any ranked front, it must still pass audit.check.
    for k in [*CONTROL[:3], STRAIGHT, (6, 100, "concentric"), BASELINES[3], (2, 4, "crosszag")]:
        audit.check(k)
    for name in AUDIT:
        if name in LEVELS:
            target = st.targets(LEVELS.index(name))
            reference = CONTROL[LEVELS.index(name)]
        elif name == "robust_high":
            target = st.targets(3)
            reference = CONTROL[3]
        elif name == "printed95":
            target = 0.95 * st.s[st.loc[STRAIGHT]]
            reference = STRAIGHT
        else:
            target = np.zeros(4)
            reference = None
        n, cycles, lost, mask, order = finalists(st, audit, name)
        if order and name in ("nearest", "plateau"):
            target[:] = np.max(st.minimum[mask]) - (0.005 if name == "plateau" else 0.0)
        entry = dict(
            level=name,
            reference=tag(reference) if reference else "",
            **{"target_" + k: v for k, v in zip(MODES, target)},
            eligible_beam_pairs=n,
            rejected_fronts=lost,
            cycles=cycles,
            front_size=sum(f for _, _, f in order),
        )
        if not order:
            decisions.append(dict(**entry, status="empty"))
            print(name, "no feasible setting", flush=True)
            continue
        best, score, _ = order[0]
        print(
            name,
            tag(st.keys[best]),
            "cost excess",
            round(score, 5),
            "front",
            entry["front_size"],
            flush=True,
        )
        decisions.append(
            dict(
                **entry,
                status="eligible",
                score=score,
                **st.record(best),
                **audit.row(st.keys[best]),
            )
        )
        winners.append(st.keys[best])
        for i, sc, flag in order:
            if flag:
                fronts.append(dict(level=name, score=sc, first=int(i == best), **st.record(i)))
            if np.all(st.cost[i] <= st.cost[best] * 1.01 + 1.0e-9):
                near.append(
                    dict(
                        level=name,
                        score=sc,
                        first=int(i == best),
                        **st.record(i),
                        top_pass=int(audit.check(st.keys[i])),
                    )
                )
    if output:
        OUT.mkdir(exist_ok=True, parents=True)
        audit.save()
        writecsv(OUT / "five_levels.csv", decisions[:5])
        writecsv(OUT / "alternatives.csv", decisions[5:])
        writecsv(OUT / "fronts.csv", fronts)
        writecsv(OUT / "near.csv", near)
    return winners


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--exe", type=Path)
    p.add_argument("--cache", type=Path)
    a = p.parse_args()
    if bool(a.exe) != bool(a.cache):
        p.error("supply --exe with --cache")
    results(
        load_study(),
        a.exe.resolve() if a.exe else None,
        a.cache.resolve() / "extra" if a.cache else None,
    )
