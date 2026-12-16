"""Clustered reanalysis of public tensile data. No A1 strength extrapolation."""

import csv
from collections import defaultdict
from pathlib import Path
import numpy as np
from scipy.stats import t
from paths import writecsv

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results"


def groups():
    g = defaultdict(list)
    with (ROOT / "data/external/uts.csv").open(encoding="utf8") as f:
        for row in csv.DictReader(f):
            g[int(row["Exp"])].append(row)
    assert sorted(g) == list(range(1, 112))
    data = []
    for i, obs in sorted(g.items()):
        assert len(obs) == 3
        assert all(len({r[k] for r in obs}) == 1 for k in obs[0] if k != "UTS")
        y = [float(r["UTS"]) for r in obs]
        data.append(dict(obs[0], UTS=np.mean(y), sd=np.std(y, ddof=1)))
    assert len({tuple(row[k] for k in FACTORS) for row in data}) == 111
    return data


FACTORS = "OR SP IP NT LH LW WL SL ID VW VI VS".split()


def design_matrix(rows, drop, extended):
    # All twelve settings are three-level factors. First sorted value is the reference.
    features = {}
    n = len(rows)
    for k in FACTORS:
        if k == drop:
            continue
        levels = sorted({r[k] for r in rows})
        assert len(levels) == 3
        features[k] = [
            (k + "=" + lev, np.array([float(r[k] == lev) for r in rows])) for lev in levels[1:]
        ]
    columns = [("constant", np.ones(n))] + [z for f in features.values() for z in f]
    if extended and drop != "OR":
        for k in ["WL", "ID", "IP"]:
            if k != drop:
                columns.extend((a + "*" + b, x * y) for a, x in features["OR"] for b, y in features[k])
    return list(zip(*columns))[0], np.column_stack([v for _, v in columns])


def main():
    OUT.mkdir(exist_ok=True)
    rows = groups()
    y = np.array([r["UTS"] for r in rows])
    hats = []
    coeff = []
    pred = [
        {
            "exp": r["Exp"],
            "orientation": r["OR"],
            "mean_MPa": round(r["UTS"], 6),
            "sd_MPa": round(r["sd"], 6),
        }
        for r in rows
    ]
    for extended in [False, True]:
        family = "interaction" if extended else "main"
        for drop in ["none", "WL", "ID", "IP", "OR", "LW", "SL"]:
            names, x = design_matrix(rows, drop, extended)
            n, p = x.shape
            assert np.linalg.matrix_rank(x) == p
            # PRESS residuals for unpenalized full-rank OLS. One row per Exp, no FL leakage.
            pinv = np.linalg.pinv(x)
            beta = pinv @ y
            lev = np.diag(x @ pinv)
            assert np.max(lev) < 1 - 1e-8
            residual = (y - x @ beta) / (1 - lev)
            yhat = y - residual
            for i in range(n):
                keep = np.arange(n) != i
                ref = x[i] @ np.linalg.lstsq(x[keep], y[keep], rcond=None)[0]
                assert abs(ref - yhat[i]) < 1e-7
                pred[i][family + "_" + drop] = round(yhat[i], 6)
            mae = np.mean(abs(residual))
            if drop == "none":
                base = mae
                if not extended:
                    hc3 = (pinv * residual) @ (pinv * residual).T
                    contrasts = []
                    for i, k in enumerate(names):
                        contrasts.append((k, np.eye(p)[i]))
                    for a, b in [("WL=5", "WL=4"), ("ID=0.75", "ID=0.5"), ("IP=Rectilinear", "IP=Grid")]:
                        contrasts.append(
                            (a + " vs " + b, np.eye(p)[names.index(a)] - np.eye(p)[names.index(b)])
                        )
                    for label, c in contrasts:
                        hw = np.sqrt(c @ hc3 @ c) * t.ppf(0.975, n - p)
                        val = c @ beta
                        coeff.append(
                            dict(
                                term=label,
                                MPa=round(val, 6),
                                lower=round(val - hw, 6),
                                upper=round(val + hw, 6),
                            )
                        )
            hats.append(
                dict(
                    model=family,
                    omitted=drop,
                    parameters=p,
                    MAE=round(mae, 6),
                    delta_MAE=round(mae - base, 6),
                    RMSE=round(np.mean(residual**2) ** 0.5, 6),
                    Q2=round(1 - sum(residual**2) / sum((y - y.mean()) ** 2), 6),
                )
            )
    writecsv(OUT / "external_coefficients.csv", coeff)
    writecsv(OUT / "external_cv.csv", hats)
    writecsv(OUT / "external_predictions.csv", pred)
    print("Measured settings", len(rows), "raw specimens", 3 * len(rows))
    for x in hats:
        print(x["model"], x["omitted"], x["MAE"], x["delta_MAE"], x["Q2"])
    print("Pooled within-setting SD", np.mean([r["sd"] ** 2 for r in rows]) ** 0.5)


if __name__ == "__main__":
    main()
