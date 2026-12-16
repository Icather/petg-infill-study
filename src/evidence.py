"""Numeric consistency checks, exploratory Welch contrasts and sensitivity checks."""

import csv
import math
import numpy as np
import pint
from scipy.stats import t
from rank import dataset, ROOT, RES, tag, LEVELS, assess
from paths import writecsv, indices


def contrasts():
    # Košťál et al., J. Phys.: Conf. Ser. 3153 (2025) 012008, tables 1 and 2.
    # Means/SD from the article, CC BY 4.0. Each design has 3 specimens.
    means = {
        "cubic30": (35.8, 1.0),
        "honeycomb30": (36.8, 0.9),
        "gyroid30": (33.1, 1.3),
        "rect30": (31.0, 1.0),
        "rect15": (16.8, 1.2),
        "gyroid15": (17.5, 1.1),
    }
    table = []
    for i, j in [
        ("cubic30", "rect30"),
        ("honeycomb30", "cubic30"),
        ("rect30", "rect15"),
        ("gyroid30", "gyroid15"),
        ("cubic30", "gyroid30"),
    ]:
        y, s = means[i]
        x, u = means[j]
        a, b = s * s / 3, u * u / 3
        df = (a + b) ** 2 / (a * a / 2 + b * b / 2)
        half = t.ppf(0.975, df) * math.sqrt(a + b)
        table.append(
            dict(
                first=i,
                second=j,
                delta_MPa=round(y - x, 4),
                df=round(df, 5),
                low=round(y - x - half, 5),
                high=round(y - x + half, 5),
            )
        )
    writecsv(RES / "welch.csv", table)


def units():
    unit = pint.UnitRegistry()
    um = unit.mm
    rho = 1.25 * unit.g / unit.cm**3
    times = (3600 * unit.s).to("hour")
    assert times.magnitude == 1
    area = (np.pi / 4) * (1.75 * um) ** 2
    nominal = (150 * um * 15 * um * 6 * um / area).to("meter")
    assert abs(nominal.magnitude - 5.61265) < 0.0001
    q = 1 * um * area / (10 * um)
    assert q.check("[length]**2")
    i = q * ((0.3 * um) ** 2 + (0.2 * um) ** 2 / 12)
    assert i.check("[length]**4") and (i / (1 * um)).check("[length]**3")
    runs, g = dataset()
    errors = []
    for r in runs:
        mass = (float(r["model_filament_mm"]) * um * area * rho).to("gram").magnitude
        errors.append(abs(mass - float(r["grams"])))
    assert max(errors) < 0.011
    print("max absolute mass discrepancy, g", round(max(errors), 6))
    print("geometric full-solid filament length, m", nominal.magnitude)


def bin_check():
    _, g = dataset()
    with (ROOT / "data/slice/moments.csv").open(encoding="utf8") as f:
        rows = list(csv.DictReader(f))
    if (ROOT / "data/slice/e2_moments.csv").exists():
        with (ROOT / "data/slice/e2_moments.csv").open(encoding="utf8") as f:
            rows.extend(csv.DictReader(f))
    assert len(rows) == len(g) * 2 * 12
    out = []
    for factor in [2, 3, 6, 12]:
        alt = {k: {s: dict(v) for s, v in val.items()} for k, val in g.items()}
        for j in range(0, len(rows), 12):
            sub = rows[j : j + 12]
            name = sub[0]["case"].split("_")
            shape, w, d, a = name[:4]
            k = (int(w[1:]), int(d[1:]), a)
            m = np.array([[float(r[v]) for v in ["V0", "V1", "V2", "C0", "C1", "C2"]] for r in sub])
            m = m.reshape(12 // factor, factor, 6).mean(axis=1)
            for i, eta in enumerate((0, 0.5, 1)):
                A, W = indices(m, eta, 12 if shape == "beam" else 6)
                alt[k][shape]["A" + str(i)] = A
                alt[k][shape]["W" + str(i)] = W
        for i, l in enumerate(LEVELS):
            answer = assess(alt, i)
            out.append(dict(bin_mm=10 * factor, level=l, winner=tag(answer[0][0]), feasible=len(answer)))
    writecsv(RES / "bin_check.csv", out)


if __name__ == "__main__":
    units()
    contrasts()
    bin_check()
