"""Prospective first-visible-crack test. Only schedules and blank forms. No printer control."""

import argparse
import csv
import math
import random
from collections import defaultdict
from pathlib import Path

from scipy.stats import binom, binomtest

from build import read
from dense_cases import OUT
from paths import writecsv
from rank import tag
from study import HILBERT, load_study, setting

QUICK = {
    "reference": HILBERT,
    "one": (1, 100, "hilbertcurve"),
    "comparison": (6, 100, "concentric"),
}
MODES = ("top", "base", "axial")
SIZES = (6, 12)
SEED = 20261216
N_STRATA = len(MODES) * len(SIZES)
ALPHA = 0.05
MEASURES = (
    "batch",
    "spool",
    "actual_g",
    "observed_s",
    "width_mm",
    "depth_mm",
    "state",
    "last_clear_N",
    "first_visible_N",
    "peak_N",
    "peak_displacement_mm",
    "first_delamination_N",
    "first_white_N",
    "separation_N",
    "location",
    "failure_mode",
    "lab_temperature_C",
    "lab_RH",
    "movie_sha256",
    "trace_sha256",
    "notes",
)


def critical(n):
    return next((k for k in range(n + 1) if binom.sf(k - 1, n, 0.5) <= ALPHA), n + 1)


def planning():
    for n in range(3, 101):
        k = critical(n)
        for true_probability in (0.65, 0.7, 0.75, 0.8, 0.85, 0.9):
            power = float(binom.sf(k - 1, n, true_probability))
            yield dict(
                n_pairs_per_stratum=n,
                required_wins=k if k <= n else "",
                alpha_one_sided=float(binom.sf(k - 1, n, 0.5)),
                assumed_clear_win=true_probability,
                individual=power,
                all_six_lower=max(0, 1 - N_STRATA * (1 - power)),
                pieces_all=2 * n * N_STRATA,
            )


def design(arms, n, quick=False):
    # Each block has independent order and isolated one-part print jobs. The ID is not an arm.
    rng = random.Random(SEED if quick else SEED + 1)
    runs = []
    for block in range(1, n + 1):
        cells = [(6, "base")] if quick else [(h, m) for h in SIZES for m in MODES]
        rng.shuffle(cells)
        for h, mode in cells:
            order = list(arms)
            rng.shuffle(order)
            for a in order:
                runs.append(dict(block=block, thickness=h, mode=mode, arm=a, setting=tag(arms[a])))
    codes = rng.sample(range(100000, 1000000), len(runs))
    return [
        dict(slot=i + 1, id=("Q" if quick else "C") + str(codes[i]), **r)
        for i, r in enumerate(runs)
    ]


def estimate(st, arms, layout):
    out = []
    for r in layout:
        i = st.loc[arms[r["arm"]]]
        j = 0 if r["thickness"] == 12 else 1
        out.append(
            {
                **r,
                "case": st.rows[i][j]["case"],
                "estimate_s": int(st.cost[i, j * 2]),
                "estimate_g": float(st.cost[i, j * 2 + 1]),
            }
        )
    return out


def blank(runs):
    # No arm, density or planning cost on the scorer's form.
    return [
        dict(id=r["id"], thickness=r["thickness"], mode=r["mode"], **dict.fromkeys(MEASURES, ""))
        for r in sorted(runs, key=lambda x: x["id"])
    ]


def budget(name, plan):
    return dict(
        stage=name,
        count=len(plan),
        seconds=sum(r["estimate_s"] for r in plan),
        grams=round(sum(r["estimate_g"] for r in plan), 2),
    )


def bounds(row):
    """Forces are the running maxima through the named frames, not instantaneous loads."""
    state = row["state"].strip()
    if state not in ("interval", "right", "invalid"):
        raise ValueError(f"Missing or unrecognised state for {row['id']}")
    if state == "invalid":
        if not row.get("notes", "").strip():
            raise ValueError("Explain the invalid measurement")
        return 0, math.inf
    lo = float(row["last_clear_N"])
    if state == "right" and row["first_visible_N"].strip():
        raise ValueError("Right-censored measurement cannot have first_visible_N")
    hi = math.inf if state == "right" else float(row["first_visible_N"])
    if (
        not math.isfinite(lo)
        or lo < 0
        or lo > hi
        or (state == "interval" and (not math.isfinite(hi) or hi <= 0))
    ):
        raise ValueError(f"Invalid force bounds for {row['id']}")
    return lo, hi


def compare(ref, test, factor=1.0):
    a, b = bounds(ref)
    x, y = bounds(test)
    if x > factor * b:
        return "clear_win"
    if y < factor * a:
        return "clear_loss"
    return "unclear"


def adjudicate(plan, measurements):
    ids = {r["id"]: r for r in measurements}
    if (
        len(ids) != len(measurements)
        or len(plan) != len(set(r["id"] for r in plan))
        or set(ids) != {r["id"] for r in plan}
    ):
        raise ValueError("One observation for every planned specimen ID is required")
    cases = defaultdict(dict)
    for p in plan:
        rec = ids[p["id"]]
        if rec["mode"] != p["mode"] or int(rec["thickness"]) != int(p["thickness"]):
            raise ValueError("Mode or thickness changed")
        pair = cases[int(p["thickness"]), p["mode"], int(p["block"])]
        if p["arm"] in pair:
            raise ValueError("Repeated arm")
        pair[p["arm"]] = rec
    stats = []
    for h in SIZES:
        for m in MODES:
            pairs = [v for (a, b, c), v in cases.items() if (a, b) == (h, m)]
            if not pairs or any(set(p) != {"reference", "comparison"} for p in pairs):
                raise ValueError("Use the complete, two-arm confirmation schedule")
            for ratio in (1.0, 0.95):
                verdicts = [compare(p["reference"], p["comparison"], ratio) for p in pairs]
                n = len(pairs)
                wins = verdicts.count("clear_win")
                test = binomtest(wins, n, 0.5, alternative="greater")
                stats.append(
                    dict(
                        thickness=h,
                        mode=m,
                        ratio=ratio,
                        n=n,
                        wins=wins,
                        losses=verdicts.count("clear_loss"),
                        unclear=verdicts.count("unclear"),
                        p_one_sided=test.pvalue,
                        fraction_lower_95=test.proportion_ci(
                            confidence_level=0.95, method="exact"
                        ).low,
                        exceeds=int(test.pvalue <= ALPHA),
                    )
                )
    return stats


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--measurements", type=Path, help="complete the separate confirmation form")
    a = parser.parse_args()
    if a.measurements:
        with a.measurements.open(encoding="utf-8-sig", newline="") as f:
            ans = adjudicate(read("results/v2/confirmation_order.csv"), list(csv.DictReader(f)))
        for row in ans:
            print(row)
        print("All six primary strata passed", all(r["exceeds"] for r in ans if r["ratio"] == 1))
        return
    st = load_study()
    records = list(planning())
    writecsv(OUT / "power.csv", records)
    n = min(
        r["n_pairs_per_stratum"]
        for r in records
        if r["assumed_clear_win"] == 0.8 and r["all_six_lower"] >= 0.8
    )
    winner = next(r for r in read("results/v2/resistant.csv") if r["level"] == "high")
    arms = {"reference": HILBERT, "comparison": setting(winner)}
    if arms["comparison"] == HILBERT:
        arms["comparison"] = QUICK["comparison"]
    plans = {
        "pilot9": estimate(st, QUICK, design(QUICK, 3, True)),
        "confirmation": estimate(st, arms, design(arms, n)),
    }
    costs = []
    for name, plan in plans.items():
        writecsv(OUT / (name + "_order.csv"), plan)
        writecsv(OUT / (name + "_form.csv"), blank(plan))
        costs.append(budget(name, plan))
    writecsv(OUT / "trial_costs.csv", costs)
    print("Plans only", costs)


if __name__ == "__main__":
    main()
