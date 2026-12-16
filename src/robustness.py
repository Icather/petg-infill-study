"""Post-hoc diagnostics; no additional tests change the primary decision rule."""

import csv
import numpy as np
from rank import dataset, assess, tag, LEVELS, SH, ROOT, RES
from paths import writecsv


def flexure(g):
    with (ROOT / "data/external/flexure.csv").open(encoding="utf8") as f:
        samples = list(csv.DictReader(f))
    assert len(samples) == 9
    out = []
    for row in samples:
        a = np.array([float(row["s" + str(j)]) for j in range(1, 6)])
        out.append(
            dict(
                layer_mm=row["layer_mm"],
                density_pct=row["density_pct"],
                mean_MPa=round(a.mean(), 4),
                sd_MPa=round(a.std(ddof=1), 5),
                n=len(a),
            )
        )
    writecsv(RES / "flexure.csv", out)
    print("QIDI separate experimental trend")
    for lh in ["0.10", "0.15", "0.20"]:
        r = sorted((int(x["density_pct"]), x["mean_MPa"]) for x in out if x["layer_mm"] == lh)
        print(lh, r, round(100 * (r[-1][1] / r[0][1] - 1), 2))
    for s in SH:
        print(
            s,
            "secondary straight W1 change (50 to 100%), by wall count 2-6",
            [
                round(100 * (g[(w, 100, "zig-zag")][s]["W1"] / g[(w, 50, "zig-zag")][s]["W1"] - 1), 2)
                for w in range(2, 7)
            ],
        )


def more(g):
    opts = []

    def variant(duration=0, role=False):
        t = {k: {s: dict(v) for s, v in x.items()} for k, x in g.items()}
        for k, v in t.items():
            for s in SH:
                v[s]["seconds"] -= duration
                if role:
                    v[s]["grams"] = v[s]["sparse_g"]
        return t

    for name, gg in [("minus_390s", variant(390)), ("minus_600s", variant(600))]:
        for i, l in enumerate(LEVELS):
            sol = assess(gg, i)
            opts.append(dict(type=name, level=l, winner=tag(sol[0][0]), score=round(sol[0][1], 7)))
    writecsv(RES / "time_baseline.csv", opts)
    print(opts)


if __name__ == "__main__":
    _, g = dataset()
    flexure(g)
    more(g)
