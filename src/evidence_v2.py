"""External published measurements, with no conversion of load, strength, or panel times."""

import math

import numpy as np
from scipy.stats import spearmanr, t

from build import read
from dense_cases import OUT
from paths import writecsv
from study import load_study, setting

# Purba et al., 10.2991/978-94-6463-982-7_24 Tables 1-2, §3.2. CC BY-NC 4.0.
# Derived sum in 0.01 MPa, sum of squares, primary time from Table 2, prose time.
PURBA = {
    "grid": (5757, 11049291, 118, 139),
    "honeycomb": (7584, 19172750, 178, 178),
    "triangles": (6254, 13039750, 119, 146),
    "concentric": (5493, 10170077, 114, 114),
    "line": (5838, 11361398, 119, 137),
}

# Košťál et al., 10.1088/1742-6596/3153/1/012008 Tables 1-2. CC BY 4.0.
KOSTAL = {
    15: {"honeycomb": (18.2, 0.8), "zig-zag": (16.8, 1.2), "gyroid": (17.5, 1.1)},
    30: {
        "honeycomb": (36.8, 0.9),
        "cubic": (35.8, 1.0),
        "gyroid": (33.1, 1.3),
        "zig-zag": (31.0, 1.0),
        "line": (31.8, 1.4),
    },
}
# Rihar and Hozdić, 10.3390/polym18050654 Tables 3 and 5. Linear rasters 0°. CC BY 4.0.
RIHAR = {
    30: {
        "honeycomb": (18.54, 0.67),
        "triangles": (14.15, 0.70),
        "alignedrectilinear": (16.99, 0.52),
    },
    60: {"alignedrectilinear": (19.10, 1.30)},
    100: {"alignedrectilinear": (31.35, 0.33)},
}


def tensile_row(src, d, p, mu, sd, **kw):
    radius = t.ppf(0.975, 2) * sd / math.sqrt(3)
    return dict(
        source=src,
        density=d,
        pattern=p,
        n=3,
        mean_mpa=round(mu, 6),
        sd_mpa=round(sd, 6),
        lower=round(mu - radius, 6),
        upper=round(mu + radius, 6),
        **kw,
    )


def tensile():
    rows = []
    for p, (s, q, t0, t1) in PURBA.items():
        mu = s / 300
        sd = math.sqrt((q - s * s / 3) / 2) / 100
        rows.append(tensile_row("P08", 30, p, mu, sd, table_minutes=t0, text_minutes=t1))
    for src, group in (("P01", KOSTAL), ("P12", RIHAR)):
        for d, styles in group.items():
            for p, (mu, sd) in styles.items():
                rows.append(tensile_row(src, d, p, mu, sd))
    return rows


def studies():
    obs = tensile()
    for src, d in (("P08", 30), ("P01", 15), ("P01", 30), ("P12", 30)):
        yield (
            src,
            d,
            0,
            {r["pattern"]: r["mean_mpa"] for r in obs if r["source"] == src and r["density"] == d},
        )
    lopes = read("data/external/lopes.csv")
    for axis in "XY":
        yield (
            "P03_" + axis,
            25,
            1,
            {
                r["pattern"]: float(r["fig5_" + axis + "_kN"])
                for r in lopes
                if r["pattern"] != "stars"
            },
        )


def pattern_checks(st, probe=None):
    rows = []
    for src, d, m, g in studies():
        for w in range(2, 9):
            for j, geo in enumerate(("beam", "thin")):
                if not all((w, d, p) in st.loc for p in g):
                    continue
                I = [st.loc[w, d, p] for p in g]
                obs = np.array(list(g.values()))
                cases = {k: x[I, 2 * j + m] for k, x in st.scores.items()}
                cases.update(grams=st.cost[I, 2 * j + 1])
                if w == 6 and probe:
                    for k in ("K", "vm", "mild", "severe"):
                        cases["direction_" + k] = np.array(
                            [float(probe[geo, (w, d, p)]["ab"[m] + "_" + k]) for p in g]
                        )
                for k, vals in cases.items():
                    rho = float(spearmanr(obs, vals).statistic)
                    hit = np.argmax(obs) == np.argmax(vals)
                    concordant = ties = discordant = 0
                    for a in range(len(obs)):
                        for b in range(a):
                            prod = (obs[a] - obs[b]) * (vals[a] - vals[b])
                            if prod > 0:
                                concordant += 1
                            elif prod < 0:
                                discordant += 1
                            else:
                                ties += 1
                    rows.append(
                        dict(
                            source=src,
                            metric=k,
                            shape=geo,
                            walls=w,
                            density=d,
                            patterns=len(g),
                            spearman=round(rho, 6),
                            concordant=concordant,
                            discordant=discordant,
                            tied=ties,
                            top_agreement=int(hit),
                        )
                    )
    return rows


def trends(st):
    rows = []
    flex = {
        int(x["density_pct"]): float(x["mean_MPa"])
        for x in read("results/flexure.csv")
        if abs(float(x["layer_mm"]) - 0.2) < 1e-6
    }
    for src, p, m, obs in [
        ("P12", "alignedrectilinear", 0, {d: x["alignedrectilinear"][0] for d, x in RIHAR.items()}),
        ("P07", "zig-zag", 1, flex),
        *[("P01", p, 0, {d: x[p][0] for d, x in KOSTAL.items()}) for p in KOSTAL[15]],
    ]:
        highest = max(obs)
        for d, value in sorted(obs.items()):
            for j, s in enumerate(("beam", "thin")):
                for w in range(2, 9):
                    if (w, d, p) not in st.loc or (w, highest, p) not in st.loc:
                        continue
                    i, ref = st.loc[w, d, p], st.loc[w, highest, p]
                    rows.append(
                        dict(
                            source=src,
                            shape=s,
                            pattern=p,
                            density=d,
                            walls=w,
                            high=highest,
                            measured_mpa=value,
                            observed_ratio=round(value / obs[highest], 6),
                            model_ratio=round(st.s[i, 2 * j + m] / st.s[ref, 2 * j + m], 6),
                        )
                    )
    return rows


def main():
    st = load_study()
    tex = {(r["shape"], setting(r)): r for r in read("data/v2/texture.csv")}
    writecsv(OUT / "tensile_literature.csv", tensile())
    out = pattern_checks(st, tex)
    writecsv(OUT / "patterns_external.csv", out)
    writecsv(OUT / "trends_external.csv", trends(st))
    summary = []
    for src, d, m, g in studies():
        for metric in (
            "q99",
            "stiffness",
            "grams",
            "direction_vm",
            "direction_mild",
            "direction_severe",
        ):
            obs = [
                r for r in out if r["source"] == src and r["density"] == d and r["metric"] == metric
            ]
            values = [r["spearman"] for r in obs]
            summary.append(
                dict(
                    source=src,
                    density=d,
                    metric=metric,
                    patterns=len(g),
                    comparisons=len(obs),
                    minimum=min(values),
                    median=round(float(np.median(values)), 6),
                    maximum=max(values),
                    same_top=sum(r["top_agreement"] for r in obs),
                )
            )
    writecsv(OUT / "pattern_summary.csv", summary)
    print(len(out), "independent-of-fitting, overlapping comparisons")


if __name__ == "__main__":
    main()
