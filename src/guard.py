"""Certify minimax cost over a stricter finite set of modeling assumptions."""

import argparse
from pathlib import Path

import numpy as np

from build import read
from dense_cases import DATA, OUT
from paths import writecsv
from rank import tag
from select_v2 import TopAudit
from study import CONTROL, COSTS, LEVELS, MODES, load_study

POST = ("q99", "q95", "q999", "center", "layer", "principal")
VARIANTS = (
    "unit_blend",
    "redistribute",
    "penalty",
    "xy06",
    "short",
    "unit_flow",
    "offset_mesh",
    "left",
    "right",
    "nu_high",
    "nu_low",
    "stiffer_void",
    "softer_void",
    "tight",
    "xy03",
    "xy02",
)
DIRECTION = ("direction_vm", "direction_mild", "direction_severe")
ALL = (*POST, *VARIANTS, *DIRECTION)
assert len(ALL) == len(set(ALL)) == 25
COLUMNS = ("a", "b")
LATE = ("unit_blend", "redistribute", "penalty", "xy06", *DIRECTION, *VARIANTS[4:])


class Checks:
    def __init__(self, st, provider=None, exe=None, root=None):
        self.st, self.provider = st, provider
        self.op = None
        self.raw = {}
        self.used = {}
        self.tested = {}
        self.extras = TopAudit(exe, root / "extra" if exe else None)
        # Reuse all v1 and v2 geometry checks without repeating stored measurements.
        if (DATA / "tops.csv").exists():
            for row in read("data/v2/tops.csv"):
                k = (int(row["walls"]), int(row["density"]), row["pattern"])
                self.extras.known[row["shape"], k] = row
        self.extras.prior = {}
        if not provider:
            self.raw = {(a["variant"], a["case"]): a for a in read("data/v2/challenges.csv")}
            for a in read("data/v2/challenge_tops.csv"):
                k = (int(a["walls"]), int(a["density"]), a["pattern"])
                self.extras.prior[a["shape"], k] = a
        self.log = []
        self.round = 0

    def get(self, k, variant):
        if variant in POST:
            return self.st.scores[variant][self.st.loc[k]]
        arr = []
        for r in self.st.rows[self.st.loc[k]]:
            case = r["case"]
            index = variant, case
            if index not in self.used:
                values = self.provider.record(k, r, variant) if self.provider else self.raw[index]
                assert values["case"] == case and values["variant"] == variant
                assert max(
                    float(values[f]) for f in ("residual_axial", "residual_bending")
                ) < float(values["tolerance"])
                self.used[index] = values
            item = self.used[index]
            arr.extend(float(item[c]) for c in COLUMNS)
        return np.array(arr)

    def eligible(self, l, i):
        if (l, i) in self.tested:
            return self.tested[l, i]
        k = self.st.keys[i]
        record = dict(
            protocol="resistant" if self.op else "guarded",
            level=LEVELS[l],
            cycle=self.round,
            setting=tag(k),
        )
        n = 0
        ratio = np.inf
        passed = True
        worst = "none"
        component = ""
        if l > 0:
            if self.op is not None:
                ratio, worst, component = self.op.weakest(l, i)
                assert ratio >= 1 - 1e-12
            for variant in (*POST, *LATE):
                current = self.get(k, variant)
                threshold = self.get(CONTROL[l], variant) if l < 4 else np.full(4, 0.95)
                n += 1
                margin = current / threshold
                if l == 1 and self.op is None:
                    margin[1::2] = np.inf
                j = margin.argmin()
                if margin[j] < ratio:
                    ratio = float(margin[j])
                    worst = variant
                    component = MODES[j]
                if ratio < 1 - 1e-12:
                    passed = False
                    break
        reason = "" if passed else "mechanical"
        if passed and not self.extras.check(k):
            passed = False
            reason = "roof"
        record.update(
            opening_checks=36 if l and self.op is not None else 0,
            checked=n,
            worst=worst,
            component=component,
            minimum_ratio=ratio if np.isfinite(ratio) else "",
            passed=int(passed),
            reason=reason,
        )
        self.log.append(record)
        self.tested[l, i] = passed
        if self.provider:
            print(
                LEVELS[l],
                self.round,
                record["setting"],
                n,
                worst,
                round(ratio, 6),
                passed,
                flush=True,
            )
        return passed

    def save(self):
        if self.provider:
            writecsv(DATA / "challenges.csv", list(self.used.values()))
            if self.extras.new:
                writecsv(DATA / "challenge_tops.csv", list(self.extras.new.values()))
            else:
                (DATA / "challenge_tops.csv").write_text(
                    "case,shape,walls,density,pattern\n", encoding="utf8"
                )
        else:
            assert set(self.used) == set(self.raw)
            assert set(self.extras.new) == set(self.extras.prior)
        writecsv(OUT / "guard_checks.csv", self.log)


def certify(st, level, tester):
    if tester.op is None:
        masks = [st.allowed(level, criterion=t) for t in POST]
        pool = np.logical_and.reduce(masks)
    else:
        from fracture import resistant_post

        pool = resistant_post(st, tester.op, level, POST)
    initial = pool.sum()
    cycles = 0
    while pool.any():
        cycles += 1
        tester.round = cycles
        ids = np.flatnonzero(pool)
        i, sc, _ = st.order(pool, front=False)[0]
        witness = [int(ids[st.cost[ids, j].argmin()]) for j in range(4)]
        probes = list(dict.fromkeys([i, *witness]))
        failed = [a for a in probes if not tester.eligible(level, a)]
        if failed:
            pool[failed] = False
            continue
        assert all(tester.tested[level, j] for j in probes)
        best = st.record(i)
        minima = st.cost[ids].min(axis=0)
        assert abs(max(st.cost[i] / minima) - 1 - sc) < 1e-11
        detail = {}
        if tester.op is not None:
            from fracture import DIMS

            detail["minimum_opening"] = tester.op.low[i]
            detail.update({"p99_" + lab: tester.op.web[i, j] for j, lab in enumerate(DIMS)})
        return dict(
            **detail,
            level=LEVELS[level],
            status="eligible",
            cycles=cycles,
            initial=initial,
            ruled_out=int(initial - pool.sum()),
            cost_excess=sc,
            **best,
            **{"witness_" + k: tag(st.keys[w]) for k, w in zip(COSTS, witness)},
            **{"minimum_" + k: float(x) for k, x in zip(COSTS, minima)},
        )
    return dict(
        level=LEVELS[level], status="empty", cycles=cycles, initial=initial, ruled_out=initial
    )


def run(st, provider=None, exe=None, cache=None):
    checker = Checks(st, provider, exe, cache)
    from fracture import Opening

    out = {}
    for name in ("guarded", "resistant"):
        if name == "resistant":
            checker.op = Opening(st)
            checker.tested = {}
        results = []
        for level in range(5):
            r = certify(st, level, checker)
            results.append(r)
            print(
                name,
                LEVELS[level],
                r.get("setting", "empty"),
                r["cycles"],
                r["ruled_out"],
                flush=True,
            )
        out[name] = results
    checker.save()
    for name, results in out.items():
        writecsv(OUT / (name + ".csv"), results)
    return out


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--exe", type=Path)
    p.add_argument("--original", type=Path)
    p.add_argument("--cache", type=Path)
    a = p.parse_args()
    if len(set(map(bool, (a.exe, a.original, a.cache)))) > 1:
        p.error("combine --exe --original --cache")
    model = load_study()
    if a.exe:
        from guard_solve import Solver

        root = a.cache.resolve()
        exe = a.exe.resolve()
        run(model, Solver(a.original.resolve(), root, exe), exe, root)
    else:
        run(model)
