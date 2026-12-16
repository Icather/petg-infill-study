"""P06: assessment at the process-group level, never train on a replicate of a held-out group."""

import numpy as np
from scipy.stats import rankdata, spearmanr

from build import read
from dense_cases import OUT
from external import groups
from paths import writecsv

PROCESS = ("WL", "ID", "LW", "SL", "LH")
MODELS = {
    "mean": (),
    "density": ("ID",),
    "walls": ("WL",),
    "mass": ("estimated_g",),
    "area_v1": ("A1",),
    "K": ("a_stiffness",),
    "S": ("a_q99",),
    "S95": ("a_q95",),
    "S999": ("a_q999",),
    "peak": ("a_peak",),
    "principal": ("a_principal",),
    "layer": ("a_layer",),
    "center": ("a_center",),
    "direction_K": ("a_K",),
    "direction_vm": ("a_vm",),
    "direction_mild": ("a_mild",),
    "direction_severe": ("a_severe",),
    "process": PROCESS,
    "process_mass": PROCESS + ("estimated_g",),
    "process_K": PROCESS + ("a_stiffness",),
    "process_S": PROCESS + ("a_q99",),
    "process_mass_S": PROCESS + ("estimated_g", "a_q99"),
}


def rows():
    g = {r["Exp"]: r for r in groups()}
    v = {r["exp"]: r for r in read("data/external/reconstructed.csv")}
    f = read("data/v2/transfer_fea.csv")
    assert len(v) == len(f) == 74
    result = []
    tex = {r["shape"][3:]: r for r in read("data/v2/texture_external.csv")}
    assert len(tex) == 74
    for a in f:
        tag = a["exp"]
        assert v[tag]["path_hash"] == a["path_hash"] and v[tag]["orientation"] == g[tag]["OR"]
        assert v[tag]["sparse_layers"] == a["sparse_layers"]
        assert max(float(a["residual_" + mode]) for mode in ("axial", "bending")) < 2e-5
        assert (
            abs(
                float(a["a_q99"])
                - float(a["K"]) * float(a["base_q"]) / float(a["Q"]) / float(a["base_ax"])
            )
            < 1e-12
        )
        u = tex[tag]
        assert u["encoded_sha256"] == a["encoded_sha256"]
        assert max(float(u[k]) for k in ("residual_axial", "residual_bending")) < 2e-5
        result.append(
            {**v[tag], **g[tag], **a, **{k: u[k] for k in ("a_K", "a_vm", "a_mild", "a_severe")}}
        )
    return result


def bootstrap_corr(x, y, ind):
    def unit(t):
        r = rankdata(t[ind], axis=1)
        r -= r.mean(axis=1, keepdims=True)
        mag = np.linalg.norm(r, axis=1, keepdims=True)
        return r / np.where(mag > 0, mag, np.nan)

    bs = (unit(x) * unit(y)).sum(axis=1)
    lo, hi = np.nanquantile(bs, (0.025, 0.975))
    return (
        round(spearmanr(x, y).statistic, 6),
        round(lo, 6),
        round(hi, 6),
        int(np.isfinite(bs).sum()),
    )


def trial(X, y, which):
    preds = np.zeros_like(y)
    for group in np.unique(which):
        keep = which != group
        beta, _, rank, _ = np.linalg.lstsq(X[keep], y[keep], rcond=None)
        assert rank == X.shape[1], (rank, X.shape[1])
        preds[~keep] = X[~keep] @ beta
    return preds


def main():
    raw = rows()
    pred = []
    table = []
    rank_table = []
    differences = []
    rng = np.random.default_rng(20261216)
    for label in ("X", "Y", "Y_sparse"):
        data = [
            r
            for r in raw
            if r["OR"] == label[0] and (label != "Y_sparse" or int(r["sparse_layers"]) > 0)
        ]
        n = len(data)
        assert n == (21 if label == "Y_sparse" else 37)
        y = np.array([float(r["UTS"]) for r in data])
        ind = rng.integers(0, n, (10000, n))
        err = {}
        for name, covs in MODELS.items():
            X = np.array([[1.0] + [float(r[k]) for k in covs] for r in data])
            if len(covs) == 1:
                rho, lo, hi, ok = bootstrap_corr(X[:, 1], y, ind)
                rank_table.append(
                    dict(
                        subset=label,
                        model=name,
                        n=n,
                        spearman=rho,
                        low=lo,
                        high=hi,
                        valid_resamples=ok,
                    )
                )
            for how, partition in [
                ("group", np.arange(n)),
                ("pattern", np.array([r["IP"] for r in data])),
            ]:
                yhat = trial(X, y, partition)
                err[how, name] = abs(y - yhat)
                delta = yhat - y
                table.append(
                    dict(
                        subset=label,
                        holdout=how,
                        model=name,
                        n=n,
                        parameters=X.shape[1],
                        mae_mpa=round(float(abs(delta).mean()), 6),
                        rmse_mpa=round(float(np.mean(delta**2) ** 0.5), 6),
                        q2=round(float(1 - (delta @ delta) / np.sum((y - y.mean()) ** 2)), 6),
                    )
                )
                for i, r in enumerate(data):
                    pred.append(
                        dict(
                            subset=label,
                            holdout=how,
                            model=name,
                            exp=r["exp"],
                            pattern=r["IP"],
                            measured_mean_mpa=round(y[i], 6),
                            predicted_mpa=round(yhat[i], 6),
                        )
                    )
        for how in ("group", "pattern"):
            for a, b in [
                ("S", "density"),
                ("S", "mass"),
                ("S", "K"),
                ("S", "area_v1"),
                ("process_S", "process"),
                ("process_mass_S", "process_mass"),
                ("direction_K", "K"),
                ("direction_vm", "S"),
                ("direction_mild", "S"),
                ("direction_severe", "S"),
            ]:
                delta = err[how, a] - err[how, b]
                lo, hi = np.quantile(delta[ind].mean(axis=1), [0.025, 0.975])
                differences.append(
                    dict(
                        subset=label,
                        holdout=how,
                        model=a,
                        comparator=b,
                        n=n,
                        delta_mae_mpa=round(delta.mean(), 6),
                        low=round(lo, 6),
                        high=round(hi, 6),
                        wins=int(np.sum(delta < 0)),
                    )
                )
    OUT.mkdir(exist_ok=True, parents=True)
    for file, content in (
        ("validation", table),
        ("rank", rank_table),
        ("predictions", pred),
        ("paired_error", differences),
    ):
        writecsv(OUT / ("transfer_" + file + ".csv"), content)
    for a in table:
        if (
            a["model"] in ("density", "area_v1", "mass", "K", "S", "process", "process_S")
            and a["holdout"] == "group"
        ):
            print(a["subset"], a["model"], a["mae_mpa"], a["q2"])


if __name__ == "__main__":
    main()
