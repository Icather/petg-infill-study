"""Randomized block PILOT schedule only. No measurements, machine connection or G-code."""

import csv
import random
from rank import ROOT, RES, LEVELS, BASELINES, tag
from paths import writecsv

EXTRA = [(2, 5, "zig-zag"), (3, 15, "grid"), (4, 25, "triangles"), (6, 100, "zig-zag")]
NAMES = ["外观试装", "轻载", "一般承力", "高载"]
ENDPOINT = ["顶面与尺寸", "轴向加载", "三点弯曲", "三点弯曲筛查"]
BLANKS = [
    "printer_code",
    "material_lot",
    "conditioning",
    "plate_id",
    "date_local",
    "operator_code",
    "measured_s",
    "measured_g",
    "width_mm",
    "thickness_mm",
    "surface_loss_mm",
    "interface_error_mm",
    "service_load_N",
    "deflection_mm",
    "first_damage_N",
    "peak_N",
    "failure_mode",
    "print_status",
    "exclusion_reason",
    "notes",
]


def plans(pool="full"):
    from fine_rank import combined

    g = combined()
    with (RES / "feasible.csv").open(encoding="utf8") as f:
        best = {
            r["level"]: (int(r["walls"]), int(r["density"]), r["pattern"])
            for r in csv.DictReader(f)
            if r["pool"] == pool and r["rank"] == "1"
        }
    with (RES / "joint_feasible.csv").open(encoding="utf8") as f:
        joint = {
            r["level"]: (int(r["walls"]), int(r["density"]), r["pattern"])
            for r in csv.DictReader(f)
            if r["rank"] == "1"
        }
    with (RES / "final.csv").open(encoding="utf8") as f:
        chosen = {
            r["level"]: (int(r["walls"]), int(r["density"]), r["pattern"])
            for r in csv.DictReader(f)
        }
    cases = []
    for i, tier in enumerate(LEVELS):
        items = [chosen[tier], joint[tier], best[tier], BASELINES[i], EXTRA[i]]
        roles = ["跨外形", "四向封顶", "单向", "参照", "对照"]
        if i == 0:
            items.append((2, 4, "zig-zag"))
            roles.append("近似并列")
        for c in dict.fromkeys(items):
            role = "+".join(a for a, b in zip(roles, items) if b == c)
            cases.append((i, c, role))
    return randomized(cases, g, 20261216, "S")


def matched():
    from fine_rank import combined

    cases = [
        (4, (6, 25, pattern), role)
        for pattern, role in [
            ("grid", "端点"),
            ("hilbertcurve", "端点"),
            ("triangles", "候选"),
            ("zig-zag", "候选"),
        ]
    ]
    return randomized(cases, combined(), 20261217, "M")


def randomized(cases, g, seed, prefix):
    jobs = []
    labels = []
    rng = random.Random(seed)
    for block in (1, 2, 3):
        randomized = cases.copy()
        rng.shuffle(randomized)
        for i, c, role in randomized:
            info = g[c]["beam"]
            token = f"{prefix}{len(jobs) + 1:03}"
            jobs.append(
                dict(
                    id=token,
                    order=len(jobs) + 1,
                    block=block,
                    tier=NAMES[i] if i < 4 else "25% 图案对照",
                    role=role,
                    setting=tag(c),
                    shape="160x24x12",
                    estimated_s=int(info["seconds"]),
                    estimated_g=info["grams"],
                    endpoint=ENDPOINT[i] if i < 4 else "三点弯曲与工时",
                )
            )
            labels.append(
                dict(
                    id=token,
                    endpoint=ENDPOINT[i] if i < 4 else "三点弯曲与工时",
                    **dict.fromkeys(BLANKS, ""),
                )
            )
    rng.shuffle(labels)
    return jobs, labels


if __name__ == "__main__":
    jobs, labels = plans()
    dest = ROOT / "protocols"
    dest.mkdir(exist_ok=True)
    writecsv(dest / "pilot.csv", jobs)
    writecsv(dest / "measurements-blank.csv", labels)
    print(
        len(jobs),
        "planned builds",
        sum(j["estimated_s"] for j in jobs),
        "s",
        round(sum(j["estimated_g"] for j in jobs), 2),
        "g",
    )

    extra, blinded = matched()
    writecsv(dest / "matched.csv", extra)
    writecsv(dest / "matched-blank.csv", blinded)
    print(
        len(extra),
        "optional contrast builds",
        sum(j["estimated_s"] for j in extra),
        "s",
        round(sum(j["estimated_g"] for j in extra), 2),
        "g",
    )
