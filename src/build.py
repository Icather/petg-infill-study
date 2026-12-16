"""Assemble a self-contained offline decision explorer from the checked CSVs."""

import csv
import json
from all_patterns import LABELS, DENSITIES
from rank import ROOT, BASELINES, LEVELS, SH, dataset, tag
from slice_cases import key


def read(path):
    with (ROOT / path).open(encoding="utf8") as f:
        return list(csv.DictReader(f))


def payload():
    from fine_rank import combined

    g = combined()
    main = set(dataset()[1])
    assert len(g) == 3153
    best = read("results/sensitivity.csv")
    ratios = {
        (r["setting"], r["shape"], r["level"]): float(r["min_ratio"])
        for r in read("results/fine_ratios.csv")
    }
    final = read("results/final.csv")
    checks = (
        read("data/slice/footprint.csv")
        + read("data/slice/extra_tops.csv")
        + read("data/slice/stress_tops.csv")
    )
    verified = {}
    for r in checks:
        k = tag((int(r["walls"]), int(r["density"]), r["pattern"]))
        verified[k] = int(verified.get(k, 1) and int(r["eligible"]))
    joint = [r["winner"] for r in read("results/directions.csv") if r["scenario"] == "joint"]
    winners = [
        next(
            r["winner"]
            for r in best
            if r["pool"] == "full" and r["level"] == l and r["scenario"] == "primary"
        )
        for l in LEVELS
    ]
    roofs = {
        r["case"]: float(r["max_gap_mm"])
        for r in read("data/slice/roof.csv") + read("data/slice/fine_roof.csv")
    }
    defs = {
        tag(k): dict(
            key=tag(k),
            base=int(k in main),
            w=k[0],
            d=k[1],
            p=k[2],
            **{
                s: [int(r[s]["seconds"])]
                + [r[s][x] for x in ("grams", "d99", "A0", "A1", "A2", "W0", "W1", "W2")]
                + [roofs[key((s, *k, 1))]]
                + [ratios[tag(k), s, l] for l in LEVELS[1:]]
                for s in SH
            },
        )
        for k, r in sorted(g.items())
    }
    blocks = []
    inc = {
        (int(r["density"]), r["pattern"]): float(r["s_per_layer"])
        for r in read("data/slice/open_check.csv") + read("data/slice/size_check.csv")
        if r["shape"] == "open"
    }
    checked = {
        r["case"]: r for r in read("data/slice/block_check.csv") + checks if r["shape"] == "block"
    }
    for r in checked.values():
        w, d, p = int(r["walls"]), int(r["density"]), r["pattern"]
        blocks.append(
            dict(w=w, d=d, p=p, t=int(r["seconds"]), g=float(r["grams"]), delta=inc.get((d, p)))
        )
    layers = [
        dict(
            p=r["pattern"],
            size=int(r["shape"][5:]),
            d=int(r["density"]),
            delta=float(r["s_per_layer"]),
            g=float(r["delta_g"]),
            t=int(r["seconds"]),
            pct=float(r["baseline_pct"]),
        )
        for r in read("data/slice/size_check.csv")
        if r["shape"].startswith("short") and r["density"] != "0"
    ]
    assert len(layers) == 176
    return dict(
        final=final,
        checked=verified,
        labels=LABELS,
        refs=list(map(tag, BASELINES)),
        win=winners,
        joint=joint,
        rows=list(defs.values()),
        blocks=blocks,
        layers=layers,
        stress=read("results/stress.csv"),
        near=read("results/near.csv"),
        wall_pairs=read("results/wall_pairs.csv"),
        walls=read("results/walls.csv"),
        cooling=read("results/cooling.csv"),
        densities=DENSITIES,
    )


def main():
    tmpl = (ROOT / "src/dashboard.html").read_text("utf8")
    assert tmpl.count("__PAYLOAD__") == 1
    data = json.dumps(payload(), ensure_ascii=False, separators=(",", ":"))
    html = tmpl.replace("__PAYLOAD__", data)
    (ROOT / "docs/index.html").write_text(html, encoding="utf8", newline="\n")
    print("HTML bytes", len(html.encode()))


if __name__ == "__main__":
    main()
