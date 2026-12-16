"""External tests of the assumptions used for screening, never for tuning."""

import csv
import itertools
import numpy as np
from scipy.stats import spearmanr
from external import groups
from paths import writecsv
from rank import ROOT, RES, dataset, SH


def read(file):
    with (ROOT / file).open(encoding="utf8") as f:
        return list(csv.DictReader(f))


def in_range(x, y, z, gap=0.0):
    return int(min(y, z) + gap < x < max(y, z) - gap)


def lopes():
    rows = {
        r.pop("pattern"): {k: float(v) for k, v in r.items() if k != "pattern"}
        for r in read("data/external/lopes.csv")
    }
    out = []
    for p, r in rows.items():

        def between(k, gap=0.0):
            return in_range(r[k], rows["grid"][k], rows["hilbertcurve"][k], gap)

        time = between("h_per_m3")
        x = between("fig5_X_kN")
        y = between("fig5_Y_kN")
        out.append(
            dict(
                pattern=p,
                between_time=time,
                between_X=x,
                between_Y=y,
                joint_X=time * x,
                joint_Y=time * y,
                joint_both=time * x * y,
                joint_gap_0p5=time * between("fig5_X_kN", 0.5) * between("fig5_Y_kN", 0.5),
            )
        )
    writecsv(RES / "lopes.csv", out)
    print("Lopes both", [r["pattern"] for r in out if r["joint_both"]])


def transfer_cv():
    # Same groups, same train/test separation for every model. Models fit per orientation.
    raw = {r["Exp"]: r for r in groups()}
    reconstructed = read("data/external/reconstructed.csv")
    rows = []
    predictions = []
    for o in ["X", "Y"]:
        samples = [dict(raw[r["exp"]], **r) for r in reconstructed if r["orientation"] == o]
        target = np.array([r["UTS"] for r in samples])
        for model, covariates in {
            "intercept": [],
            "density": ["ID"],
            "walls": ["WL"],
            "estimated_mass": ["estimated_g"],
            "area_0": ["A0"],
            "area_mid": ["A1"],
            "area_iso": ["A2"],
            "source_length": ["FL"],
            "process": ["WL", "ID", "LW", "SL", "LH"],
            "process_mass": ["WL", "ID", "LW", "SL", "LH", "estimated_g"],
            "process_area": ["WL", "ID", "LW", "SL", "LH", "A1"],
            "process_mass_area": ["WL", "ID", "LW", "SL", "LH", "estimated_g", "A1"],
        }.items():
            x = np.array([[1] + [float(r[c]) for c in covariates] for r in samples])
            n, p = x.shape
            assert n == 37
            pred = []
            for i in range(n):
                keep = np.arange(n) != i
                b, _, rank, _ = np.linalg.lstsq(x[keep], target[keep], rcond=None)
                assert rank == p
                v = x[i] @ b
                pred.append(v)
                predictions.append(
                    dict(
                        exp=samples[i]["Exp"],
                        orientation=o,
                        model=model,
                        observed_MPa=round(float(target[i]), 6),
                        predicted_MPa=round(float(v), 6),
                    )
                )
            res = np.array(pred) - target
            rows.append(
                dict(
                    orientation=o,
                    model=model,
                    n=n,
                    k=p,
                    MAE=round(np.mean(abs(res)), 5),
                    RMSE=round(np.mean(res**2) ** 0.5, 5),
                    Q2=round(1 - np.sum(res**2) / np.sum((target - target.mean()) ** 2), 5),
                )
            )
    writecsv(RES / "challenge.csv", rows)
    writecsv(RES / "challenge_predictions.csv", predictions)


def pattern_check():
    # Purba et al. DOI 10.2991/978-94-6463-982-7_24, Table 1 (CC BY-NC 4.0).
    # Derived order of pattern means, low to high. No values used in optimization.
    purba = {"concentric": 1, "grid": 2, "line": 3, "triangles": 4, "honeycomb": 5}
    # Lopes et al., DOI 10.3390/polym15102268 Fig. 5 (CC BY 4.0).
    external = read("data/external/lopes.csv")
    _, g = dataset()
    if len(g) < 2471:
        return
    output = []
    for name, density, ranks, metrics in [
        ("Purba_UTS", 30, purba, ["A0", "A1", "A2", "grams"]),
        *[
            (
                "Lopes_" + o,
                25,
                {
                    r["pattern"]: float(r["fig5_" + o + "_kN"])
                    for r in external
                    if r["pattern"] != "stars"
                },
                ["W0", "W1", "W2", "grams"],
            )
            for o in ["X", "Y"]
        ],
    ]:
        for shape, w, m in itertools.product(SH, range(2, 9), metrics):
            observed = list(ranks.values())
            approx = [g[w, density, p][shape][m] for p in ranks]
            rho = spearmanr(observed, approx).statistic
            output.append(
                dict(
                    study=name,
                    shape=shape,
                    walls=w,
                    density=density,
                    metric=m,
                    n=len(approx),
                    rho=round(rho, 5),
                    highest_observed=max(ranks, key=ranks.get),
                    highest_index=list(ranks)[np.argmax(approx)],
                )
            )
    writecsv(RES / "pattern_check.csv", output)


if __name__ == "__main__":
    lopes()
    transfer_cv()
    pattern_check()
