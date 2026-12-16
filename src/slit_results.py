"""Compliance growth per nominal crack area and three explicit area assumptions."""

import math
from collections import defaultdict

from build import read
from dense_cases import OUT
from paths import writecsv
from rank import tag
from slit import DEPTHS, FACES, drive
from study import setting


def compute(rows):
    data = {(r["case"], r["face"], float(r["depth_mm"])): r for r in rows}
    assert len(rows) == len(data)
    out = []
    for (case, face, depth), r in data.items():
        if depth == DEPTHS[0] or case.startswith("ideal_"):
            continue
        sh = r["shape"]
        h = 12 if sh == "beam" else 6
        delta = depth - float(r["previous_mm"])
        nominal = delta * (h if face.startswith("side") else 24)
        k = setting(r)
        low = float(r["previous_mm"])
        q = data[case, face, low]
        ref0, ref1 = [data["ideal_" + sh, face, d] for d in (low, depth)]
        for field, mode in [("ax", "x")] + ([] if face.startswith("side") else [("bend", "b")]):
            G0 = drive(float(ref0[field]), float(ref1[field]), nominal)
            G = drive(float(q[field]), float(r[field]), nominal)
            assert G0 > 0
            closure = max(float(a[mode + "_contact"]) for a in (q, r))
            opening = min(float(a[mode + "_opening_mm"]) for a in (q, r))
            status = (
                "valid"
                if G > 0 and closure == 0 and opening > 0
                else ("check_contact" if G > 0 else "unresolved")
            )
            result = dict(
                setting=tag(k),
                shape=sh,
                face=face,
                mode=mode,
                from_mm=low,
                to_mm=depth,
                area_nominal_mm2=nominal,
                xy_mm=r["xy_mm"],
                status=status,
                max_closed_fraction=closure,
                min_mean_opening_mm_unit=opening,
                G_per_generalized_load2=G,
                G0_per_generalized_load2=G0,
            )
            area = {t: float(r["area_" + t]) for t in ("lower", "product", "upper")}
            assert (
                0 <= area["lower"] <= area["product"] + 1e-12
                and area["product"] <= area["upper"] + 1e-12 <= 1.000000001
            )
            result.update({"area_" + name: value for name, value in area.items()})
            if G > 0:
                for label, portion in {"gross": 1.0, **area}.items():
                    result["ratio_" + label] = math.sqrt(G0 / G * portion)
            out.append(result)
    return out


def combine(out):
    groups = defaultdict(list)
    for r in out:
        groups[r["setting"], r["shape"], r["xy_mm"]].append(r)
    result = []
    for (name, sh, xy), records in groups.items():
        assert len(records) == 12
        for group in ("all", *FACES):
            pts = [r for r in records if group == "all" or r["face"] == group]
            valid = [r for r in pts if r["status"] == "valid"]
            s = dict(
                setting=name,
                shape=sh,
                xy_mm=xy,
                face=group,
                n=len(pts),
                valid=len(valid),
                min_area=min(r["area_upper"] for r in pts),
            )
            if len(valid) == len(pts):
                for test in ("gross", "lower", "product", "upper"):
                    i = min(pts, key=lambda r: r["ratio_" + test])
                    s["min_" + test] = i["ratio_" + test]
                    s["controls_" + test] = f"{i['face']}-{i['mode']}-{i['from_mm']}-{i['to_mm']}"
            result.append(s)
    return result


def main():
    cases = []
    for stem in ("slit", "slit_fine"):
        rows = read("data/v2/" + stem + ".csv")
        assert len({r["fp"] for r in rows}) == 1
        assert (
            max(max(float(r[k]) for k in ("residual_axial", "residual_bending")) for r in rows)
            < 2e-6
        )
        cases.extend(compute(rows))
    writecsv(OUT / "slit_drive.csv", cases)
    writecsv(OUT / "slit_summary.csv", combine(cases))
    print(
        "Intervals",
        len(cases),
        "contact or resolution flags",
        sum(r["status"] != "valid" for r in cases),
    )


if __name__ == "__main__":
    main()
