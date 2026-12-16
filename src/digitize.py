"""Read Lopes et al. (2023), Fig. 5 and Table 2 from the published PDF.
DOI 10.3390/polym15102268, CC BY 4.0. No PDF or figures redistributed.
Run only for re-extraction; committed data suffice for all analyses.
"""

import argparse
import csv
import hashlib
from pathlib import Path
import re
import unicodedata
import pymupdf

NAMES = [
    "3D Honeycomb",
    "Concentric",
    "Cubic",
    "Grid",
    "Gyroid",
    "Hilbert Curve",
    "Honeycomb",
    "Line",
    "Octagram Spiral",
    "Rectilinear",
    "Stars",
    "Triangles",
]
KEYS = [
    "3dhoneycomb",
    "concentric",
    "cubic",
    "grid",
    "gyroid",
    "hilbertcurve",
    "honeycomb",
    "line",
    "octagramspiral",
    "zig-zag",
    "stars",
    "triangles",
]
OUT = Path(__file__).resolve().parents[1] / "data/external/lopes.csv"


def read(src):
    with pymupdf.open(src) as doc:
        drawings = doc[6].get_drawings()
        bars = [
            x["items"]
            for x in drawings
            if len(x["items"]) == 12 and all(m[0] == "re" for m in x["items"])
        ]
        assert len(bars) == 2
        bars.sort(key=lambda group: group[0][1].x0)
        axes = [
            r["rect"].y0 for r in drawings if 343 < r["rect"].width < 350 and r["rect"].height < 0.01
        ]
        assert len(axes) == 6
        top, zero = min(axes), max(axes)
        assert abs(top - 276.11) < 0.05 and abs(zero - 394.12) < 0.05

        def force(pt, series):
            x = series[pt][1]
            assert abs(x.y1 - zero) < 0.02
            return round((zero - x.y0) * 25 / (zero - top), 3)

        text = " ".join(unicodedata.normalize("NFKC", doc[11].get_text()).split())
        rows = []
        for i, (lab, key) in enumerate(zip(NAMES, KEYS)):
            match = re.search(r"25% " + re.escape(lab) + r" ([\d.]+) (\d+) ", text)
            assert match, lab
            rows.append(
                dict(
                    pattern=key,
                    h_per_m3=int(match[2]),
                    kg_per_m3=float(match[1]),
                    fig5_X_kN=force(i, bars[0]),
                    fig5_Y_kN=force(i, bars[1]),
                )
            )
        return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("pdf", type=Path)
    src = parser.parse_args().pdf
    print("Input SHA-256", hashlib.sha256(src.read_bytes()).hexdigest())
    rows = read(src)
    assert [
        (r["h_per_m3"], r["kg_per_m3"]) for r in rows if r["pattern"] in ("grid", "hilbertcurve")
    ] == [(846, 332.7), (2146, 344.1)]
    with OUT.open("w", encoding="utf8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
