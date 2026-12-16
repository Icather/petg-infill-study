"""R2 constraint generation: validate each currently nondominated candidate.
Single-geometry objectives remain the two beam times and two beam masses.
The algorithm stops when the upper-bound frontier is fully verified for the
extra roof constraints. Unknown dominated candidates remain unclassed.
"""

import argparse
import gzip
import json
from pathlib import Path
from build import read
from footprint import diagnose
from fine_rank import combined
from paths import writecsv
from rank import ROOT, RES, LEVELS, SH, FIELDS, BASELINES, assess, tag
from slice_cases import SHAPES, profile, key, run, sha

SHAPES.update(small=(40, 40, 20), panel=(160, 80, 12))
HOLD = ("small", "panel", "block")
NEW = "data/slice/extra_tops.csv"


def setting(r):
    return int(r["walls"]), int(r["density"]), r["pattern"]


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--exe", type=Path)
    p.add_argument("--cache", type=Path)
    args = p.parse_args()
    if bool(args.exe) != bool(args.cache):
        p.error("use --exe and --cache together")
    if args.exe:
        exe = args.exe.resolve()
        cfg = profile(exe)
        args.cache.mkdir(exist_ok=True, parents=True)
    g = combined()
    tables = read("results/fine_feasible.csv")
    init = read("data/slice/footprint.csv")
    known = {(r["shape"], setting(r)): r for r in init}
    stored = {} if args.exe else {(r["shape"], setting(r)): r for r in read(NEW)}
    new = []

    def check(k):
        for s in HOLD:
            if (s, k) in known:
                continue
            if not args.exe:
                if (s, k) not in stored:
                    raise RuntimeError("Need additional roof check " + str((s, k)))
                rec = stored[s, k]
            else:
                c = s, *k, 1
                run(exe, args.cache, cfg, c)
                rec = json.loads((args.cache / (key(c) + ".json")).read_text("utf8"))
                raw = gzip.open(args.cache / (key(c) + ".gz"), "rb").read()
                assert sha(raw) == rec["gcode_sha256"]
                rec.update(diagnose(raw, s))
                ref = known[s, BASELINES[0]]
                rec.update(D99_cap=float(ref["D99_cap"]), gap_cap=float(ref["gap_cap"]))
                rec.update(
                    eligible=int(rec["D99"] <= rec["D99_cap"] and rec["max_gap_mm"] <= rec["gap_cap"])
                )
            known[s, k] = rec
            new.append(rec)
        return all(int(known[s, k]["eligible"]) for s in HOLD)

    # Include all F1 winners in the supplementary geometry check.
    for r in tables:
        if r["rank"] == "1":
            check(setting(r))
    winners = []
    audit = []
    frontier = []
    for i, l in enumerate(LEVELS):
        active = {setting(r) for r in tables if r["level"] == l}
        n0 = len(active)
        iteration = 0
        while active:
            iteration += 1
            sol = assess(g, i, candidates=active)
            assert len(sol) == len(active)
            front = [x for x in sol if x[2]]
            reject = set()
            for k, sc, _ in front:
                ok = check(k)
                if not ok:
                    reject.add(k)
                audit.append(
                    dict(
                        level=l,
                        iteration=iteration,
                        setting=tag(k),
                        passed=int(ok),
                        **{s: int(known[s, k]["eligible"]) for s in HOLD},
                    )
                )
            if not reject:
                break
            active -= reject
        assert active
        unclassified = sum(any((s, k) not in known for s in HOLD) for k in active)
        eligible = sum(
            all((s, k) in known and int(known[s, k]["eligible"]) for s in HOLD) for k in active
        )
        first = front[0][0]
        winners.append(
            dict(
                level=l,
                winner=tag(first),
                walls=first[0],
                density=first[1],
                pattern=first[2],
                score=round(front[0][1], 8),
                initial_feasible=n0,
                confirmed_feasible=eligible,
                confirmed_rejected=n0 - eligible - unclassified,
                not_screened=unclassified,
                verified_front=len(front),
                rounds=iteration,
                **{s + "_" + f: g[first][s][f] for s in SH for f in FIELDS},
                **{
                    s + "_" + f: known[s, first][f]
                    for s in HOLD
                    for f in ("seconds", "grams", "D99", "max_gap_mm")
                },
            )
        )
        for k, score, _ in front:
            frontier.append(
                dict(
                    level=l,
                    setting=tag(k),
                    score=round(score, 8),
                    **{s + "_" + f: g[k][s][f] for s in SH for f in FIELDS},
                )
            )
        print(l, n0, tag(first), len(front), iteration, round(front[0][1], 6), flush=True)
    if args.exe:
        writecsv(ROOT / NEW, new)
    else:
        assert len(new) == len(stored)
    writecsv(RES / "final.csv", winners)
    writecsv(RES / "frontier.csv", frontier)
    writecsv(RES / "screening.csv", audit)


if __name__ == "__main__":
    main()
