"""Count distinct deposited polylines and retained 3-D grids without modifying the search."""

import argparse
import csv
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

from paths import writecsv
from rank import tag

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results/v2"
SHAPES = ("beam", "thin")
PATHS = "paths_sha256"
GRIDS = "encoded_sha256"


def group_records(paths):
    result = {}
    for path in paths:
        with path.open(encoding="utf-8-sig", newline="") as f:
            for r in csv.DictReader(f):
                k = int(r["walls"]), int(r["density"]), r["pattern"]
                s = r["shape"]
                assert s in SHAPES and s not in result.setdefault(k, {})
                result[k][s] = {
                    c: r[c] for c in ("case", "seconds", "grams", PATHS, GRIDS, "gcode_sha256")
                }
    assert all(set(row) == set(SHAPES) for row in result.values())
    return result


def analyze(result, arm):
    def value(k, columns, shapes):
        return tuple(result[k][sh][c] for sh in shapes for c in columns)

    stats = []
    members = []
    counts = []
    pairs = sorted(result)
    for stage, col in (("file", "gcode_sha256"), ("deposited", PATHS), ("mesh", GRIDS)):
        for scope, shapes in (("beam", ("beam",)), ("thin", ("thin",)), ("pair", SHAPES)):
            aliases = defaultdict(list)
            bands = defaultdict(dict)
            for k in pairs:
                w, d, p = k
                v = value(k, (col,), shapes)
                aliases[v].append(k)
                bands[w, p][d] = v
            adjacent = 0
            for (w, p), levels in sorted(bands.items()):
                repeats = sum(levels.get(d - 1) == levels[d] for d in levels)
                adjacent += repeats
                counts.append(
                    dict(
                        arm=arm,
                        scope=scope,
                        stage=stage,
                        walls=w,
                        pattern=p,
                        requested=len(levels),
                        distinct=len(set(levels.values())),
                        adjacent_equal=repeats,
                    )
                )
            freq = Counter()
            num = 0
            for group in aliases.values():
                if len(group) == 1:
                    continue
                num += 1
                same_s = len({value(k, ("seconds",), shapes) for k in group}) == 1
                same_g = len({value(k, ("grams",), shapes) for k in group}) == 1
                same_path = len({value(k, (PATHS,), shapes) for k in group}) == 1
                same_mesh = len({value(k, (GRIDS,), shapes) for k in group}) == 1
                if stage == "deposited":
                    assert same_mesh and same_g and same_s, group
                mf = len({k[2] for k in group}) > 1
                freq["different_patterns"] += mf
                freq["different_paths"] += not same_path
                freq["different_seconds"] += not same_s
                freq["different_grams"] += not same_g
                freq["nominal"] += len(group)
                for k in group:
                    members.append(
                        dict(
                            arm=arm,
                            scope=scope,
                            stage=stage,
                            group=num,
                            group_size=len(group),
                            setting=tag(k),
                            pattern=k[2],
                            walls=k[0],
                            density=k[1],
                            same_paths=int(same_path),
                            same_grams=int(same_g),
                            same_seconds=int(same_s),
                            different_patterns=int(mf),
                        )
                    )
            stats.append(
                dict(
                    arm=arm,
                    scope=scope,
                    stage=stage,
                    settings=len(result),
                    distinct=len(aliases),
                    in_groups=freq["nominal"],
                    groups=num,
                    max_group=max(map(len, aliases.values())),
                    different_patterns=freq["different_patterns"],
                    different_paths=freq["different_paths"],
                    different_seconds=freq["different_seconds"],
                    different_grams=freq["different_grams"],
                    adjacent_equal=adjacent,
                )
            )
    return stats, members, counts


def compare_simulations(rows):
    from fracture import Opening
    from study import load_study

    st = load_study()
    op = Opening(st)
    assert set(st.loc) == set(rows)
    fields = defaultdict(list)
    for k, rec in rows.items():
        for j, shape in enumerate(SHAPES):
            fields[shape, rec[shape][GRIDS]].append((k, j))
    out = []
    for (shape, h), seq in fields.items():
        if len(seq) < 2:
            continue
        samples = []
        for k, j in seq:
            i = st.loc[k]
            samples.append(np.r_[st.s[i, 2 * j : 2 * j + 2], op.value[i, j].ravel()])
        a = np.asarray(samples)
        assert np.isfinite(a).all() and a.min() > 0
        error = np.max(a / a.min(axis=0) - 1)
        assert error < 5.0e-4, (h, error)
        out.append(
            dict(
                shape=shape,
                encoded_sha256=h,
                settings=len(seq),
                columns=a.shape[1],
                largest_rel_difference=error,
            )
        )
    assert len(out) == 693
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--geometry-only", action="store_true")
    args = p.parse_args()
    total = []
    members = []
    levels = []
    for name, files, n in [
        ("main", ("voxel", "integer", "one"), 17472),
        ("coupled", ("locked", "one_locked"), 792),
    ]:
        data = group_records([ROOT / "data/v2" / (f + ".csv") for f in files])
        assert len(data) == n
        stats, located, bands = analyze(data, name)
        total.extend(stats)
        members.extend(located)
        levels.extend(bands)
        for r in stats:
            if r["scope"] == "pair":
                print(
                    name,
                    r["stage"],
                    n,
                    "different",
                    r["distinct"],
                    "adjacent duplicates",
                    r["adjacent_equal"],
                )
        if not args.geometry_only and name == "main":
            sim = compare_simulations(data)
            writecsv(OUT / "identity_response.csv", sim)
            print(
                "Repeated grid max relative response error",
                max(x["largest_rel_difference"] for x in sim),
            )
    assert (
        sum(
            r["distinct"]
            for r in total
            if r["stage"] == "deposited" and r["scope"] != "pair" and r["arm"] == "main"
        )
        == 32910
    )
    writecsv(OUT / "identity.csv", total)
    writecsv(OUT / "identity_members.csv", members)
    writecsv(OUT / "identity_profiles.csv", levels)


if __name__ == "__main__":
    main()
