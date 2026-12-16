"""Post-selection sensitivity with fixed roof requirements on all five shapes."""

import argparse
import gzip
import json
from pathlib import Path
import numpy as np

from build import read
from directions import ratios
from finalize import HOLD, setting
from fine_rank import combined, full_fields
from footprint import diagnose
from paths import writecsv
from rank import RES, SH, FIELDS, LEVELS, BASELINES, assess, tag
from slice_cases import ROOT, key, profile, run, sha

NEW = "data/slice/stress_tops.csv"


def options(i, chosen):
    yield "baseline", 1.0, None
    yield "exclude_reference", 1.0, BASELINES[i]
    yield "exclude_winner", 1.0, chosen
    if i:
        yield "structure_0.95", 0.95, None
        yield "structure_1.05", 1.05, None


def beam_set(g, i, direction, spans, scale, exclude):
    # Hold D99 and continuous gaps constant while perturbing A, W, h and w.
    ref = g[BASELINES[i]]
    req = () if not i else ("A" if i == 1 else "AW")
    return {
        k
        for k in g
        if k != exclude
        and all(g[k][s]["d99"] <= g[BASELINES[0]][s]["d99"] + 0.15 for s in SH)
        and np.all(spans[k] <= spans[BASELINES[0]] + 0.2)
        and direction[k].min() >= scale - 1e-10
        and all(
            g[k][s][m + str(j)] >= ref[s][m + str(j)] * scale - 1e-8
            for s in SH
            for m in req
            for j in range(3)
        )
    }


def analyze(exe=None, cache=None):
    if exe:
        cfg = profile(exe)
        cache.mkdir(parents=True, exist_ok=True)
    g = combined()
    field, spans = full_fields(g)
    prior = read("data/slice/footprint.csv") + read("data/slice/extra_tops.csv")
    known = {(r["shape"], setting(r)): r for r in prior}
    stored = {} if exe else {(r["shape"], setting(r)): r for r in read(NEW)}
    new = []
    lookup = {r["level"]: setting(r) for r in read("results/final.csv")}
    out, audit, close = [], [], []

    def check(k):
        for shape in HOLD:
            if (shape, k) in known:
                continue
            if not exe:
                r = stored[shape, k]
            else:
                job = shape, *k, 1
                run(exe, cache, cfg, job)
                r = json.loads((cache / (key(job) + ".json")).read_text("utf8"))
                with gzip.open(cache / (key(job) + ".gz"), "rb") as src:
                    raw = src.read()
                assert sha(raw) == r["gcode_sha256"]
                r.update(diagnose(raw, shape))
                ref = known[shape, BASELINES[0]]
                r.update(D99_cap=float(ref["D99_cap"]), gap_cap=float(ref["gap_cap"]))
                r["eligible"] = int(r["D99"] <= r["D99_cap"] and r["max_gap_mm"] <= r["gap_cap"])
            known[shape, k] = r
            new.append(r)
        return {s: int(known[s, k]["eligible"]) for s in HOLD}

    def cost(k):
        return np.array([g[k][s][f] for s in SH for f in FIELDS])

    for i, level in enumerate(LEVELS):
        direction = ratios(field, i)
        chosen = lookup[level]
        ref_cost = cost(chosen)
        for name, scale, exclude in options(i, chosen):
            allowed = beam_set(g, i, direction, spans, scale, exclude)
            if name == "baseline":
                for k in sorted(allowed):
                    changes = cost(k) / ref_cost - 1
                    if changes.max() > 0.02 + 1e-12:
                        continue
                    status = check(k)
                    close.append(
                        dict(
                            level=level,
                            setting=tag(k),
                            winner=int(k == chosen),
                            within_1pct=int(changes.max() <= 0.01 + 1e-12),
                            passed=int(all(status.values())),
                            **status,
                            **{
                                s + "_" + f + "_pct": round(float(d * 100), 6)
                                for (s, f), d in zip([(s, f) for s in SH for f in FIELDS], changes)
                            },
                        )
                    )
            n0 = len(allowed)
            iteration = 0
            while allowed:
                iteration += 1
                # Eligibility has been computed above, share only the objective & tie break.
                sol = assess(g, 0, cap=False, candidates=allowed)
                assert len(sol) == len(allowed)
                front = [r for r in sol if r[2]]
                reject = set()
                for k, score, _ in front:
                    status = check(k)
                    if not all(status.values()):
                        reject.add(k)
                    audit.append(
                        dict(
                            level=level,
                            scenario=name,
                            iteration=iteration,
                            setting=tag(k),
                            passed=int(all(status.values())),
                            **status,
                        )
                    )
                if not reject:
                    break
                allowed -= reject
            assert allowed
            k, score, _ = front[0]
            if name == "baseline":
                assert k == chosen
            out.append(
                dict(
                    level=level,
                    scenario=name,
                    winner=tag(k),
                    score=round(score, 8),
                    initial_feasible=n0,
                    verified_front=len(front),
                    rounds=iteration,
                    **{s + "_" + f: g[k][s][f] for s in SH for f in FIELDS},
                    **{
                        s + "_" + f + "_pct": round(100 * (g[k][s][f] / g[chosen][s][f] - 1), 6)
                        for s in SH
                        for f in FIELDS
                    },
                )
            )
            print(level, name, n0, tag(k), len(front), flush=True)
    if exe:
        writecsv(ROOT / NEW, new)
    else:
        assert len(new) == len(stored)
    writecsv(RES / "stress.csv", out)
    writecsv(RES / "stress_screening.csv", audit)
    writecsv(RES / "near.csv", close)
    print(len(new), "new geometry checks", len(close), "near ties (before screening)")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--exe", type=Path)
    p.add_argument("--cache", type=Path)
    a = p.parse_args()
    if bool(a.exe) != bool(a.cache):
        p.error("Use --exe and --cache together")
    analyze(a.exe.resolve() if a.exe else None, a.cache.resolve() if a.cache else None)
