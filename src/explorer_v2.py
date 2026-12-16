"""Pack all pairwise values into a no-network HTML file. Browser comparisons retain full S precision."""

import argparse
import json
from pathlib import Path

import numpy as np

from all_patterns import LABELS
from build import read
from extras_v2 import augment
from figures_v2 import measured
from liu import plot as liu
from study import (
    CONTROL,
    NAMES,
    PN,
    ROOT,
    SHAPES,
    STRAIGHT,
    load_study,
    setting,
)


def pair(k, rows, flags, tensile=None, conservative=None):
    w, d, p = k
    return [
        PN[p],
        w,
        d,
        *[r[c] for r in rows for c in ("seconds", "grams")],
        *[r[m + "_" + c] for c in ("q99", "stiffness") for r in rows for m in ("a", "b")],
        int(flags[0]) + 2 * int(flags[1]),
        *[round(r["material"], 6) for r in rows],
        *[r[c] for r in rows for c in ("d99", "max_gap_mm")],
        *[r["sparse_g"] for r in rows],
        *(
            tensile
            if tensile is not None
            else [r[m + "_principal"] if m else None for r in rows for m in ("a", "b", None)]
        ),
        conservative,
    ]


def pack_secondary(st, high):
    out = {}
    for r in read("results/v2/locked_points.csv"):
        k = setting(r)
        typed = {c: float(v) if c not in ("case", "shape", "pattern") else v for c, v in r.items()}
        out.setdefault(k, {})[r["shape"]] = typed
    from ablate_v2 import locked_points
    from fracture import Opening
    from study import Study

    # Secondary arm must use its own principal-stress values and all three loading senses.
    alt = Study(
        [r for pair in st.rows for r in pair if r["pattern"] != "lockedzag"] + list(locked_points())
    )
    assert alt.keys == st.keys
    op = Opening(alt, locked=True)
    result = []
    for k, dct in sorted(out.items()):
        rows = [dct[sh] for sh in SHAPES]
        result.append(
            pair(
                k,
                rows,
                [r["roof_ok"] for r in rows],
                op.web[st.loc[k]],
                float((op.value[st.loc[k]] / high).min()),
            )
        )
    assert len(result) == 792
    return result


def packed(st, early=False):
    from fracture import Opening

    op = None if early else Opening(st)
    factor = op.factor(3) if op else None
    rows = [
        pair(k, st.rows[i], st.roof2[i], op.web[i] if op else None, factor[i] if op else None)
        for i, k in enumerate(st.keys)
    ]
    checks = [st.loc[k] if k else None for k in CONTROL]
    if early:
        selected = []
        guard = []
        resistant = []
        for i in range(5):
            choices = st.order(st.allowed(i))
            selected.append(choices[0][0] if choices else None)
        alternatives = {"nearest": int(np.argmax(st.minimum * st.roof))}
        secondary = []
    else:

        def entry(row):
            return st.loc[setting(row)] if row["status"] == "eligible" else None

        selected = [entry(r) for r in read("results/v2/five_levels.csv")]
        guard = [entry(r) for r in read("results/v2/guarded.csv")]
        alternatives = {r["level"]: entry(r) for r in read("results/v2/alternatives.csv")}
        resistant = [entry(r) for r in read("results/v2/resistant.csv")]
        secondary = pack_secondary(st, op.targets(3))
    empty = read("data/v2/empty_beams.csv")
    baseline = {
        str(w): [
            int(next(r["seconds"] for r in empty if int(r["walls"]) == w and r["shape"] == s))
            for s in SHAPES
        ]
        for w in range(1, 9)
    }
    return dict(
        preview=early,
        rows=rows,
        locked=secondary,
        base=baseline,
        names=list(LABELS.values()),
        patterns=list(LABELS),
        tiers=list(NAMES),
        caps=st.cap.tolist(),
        refs=checks,
        main=selected,
        robust=guard,
        resistant=resistant,
        straight=st.loc[STRAIGHT],
        alt=alternatives,
    )


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--preview", type=Path)
    a = p.parse_args()
    early = a.preview is not None
    st = load_study(not early, a.preview)
    bundle = packed(st, early)
    template = Path(__file__).with_name("explorer_v2.html").read_text("utf-8-sig")
    payload = json.dumps(bundle, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    assert "</script" not in payload
    target = a.preview / "preview.html" if early else ROOT / "docs/strength.html"
    text = template.replace("@@BUNDLE@@", payload).replace("@@OBSERVED@@", measured())
    text = text.replace("@@LIU@@", liu())
    text = augment(text, early)
    assert "@@" not in text
    target.write_text(text, encoding="utf8", newline="\n")
    print(
        "Explorer",
        len(bundle["rows"]),
        "main,",
        len(bundle["locked"]),
        "auxiliary,",
        target.stat().st_size,
        "bytes",
    )


if __name__ == "__main__":
    main()
