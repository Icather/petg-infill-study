"""End-to-end data audit and independent proof of the two cost optima.

This deliberately does not import guard, select_v2, study, or a solver. It
checks joins against the per-slice records, derives the normalized stresses
from raw output fields, and ranks the *remaining superset* by a scalar loop.
"""

import argparse
import csv
import itertools
import math
import re
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "data/v2"
R = ROOT / "results/v2"
S = ROOT / "data/slice"
SHAPES = ("beam", "thin")
TIERS = ("fit", "light", "general", "high", "ultra")
POST = ("q99", "q95", "q999", "center", "layer", "principal")
LATER = (
    "unit_blend",
    "redistribute",
    "penalty",
    "xy06",
    "direction_vm",
    "direction_mild",
    "direction_severe",
    "short",
    "unit_flow",
    "offset_mesh",
    "left",
    "right",
    "nu_high",
    "nu_low",
    "stiffer_void",
    "softer_void",
    "tight",
    "xy03",
    "xy02",
)
OPEN = ("p99", "p999", "ptail", "z99", "z999", "ztail")
PRICE = ("beam_seconds", "beam_grams", "thin_seconds", "thin_grams")
CONTROLS = ["2w-08-adaptivecubic", "3w-15-zig-zag", "4w-30-cubic", "6w-100-hilbertcurve"]
ACCEPT = {
    "zig-zag",
    "concentric",
    "archimedeanchords",
    "alignedrectilinear",
    "hilbertcurve",
    "octagramspiral",
}
ARMS = {"voxel": 8224, "integer": 22352, "one": 4368, "locked": 1386, "one_locked": 198}
FIELDS = ("shape", "pattern", "walls", "density", "seconds", "grams")
HEX = re.compile(r"^[0-9a-f]{64}$")


def rows(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        assert len(reader.fieldnames) == len(set(reader.fieldnames)), path
        for record in reader:
            assert None not in record and None not in record.values(), path
            yield record


def tag(r):
    return f"{int(r['walls'])}w-{int(r['density']):02d}-{r['pattern']}"


def case(key, s):
    w, d, p = key.split("-", 2)
    return f"{s}_w{int(w[:-1])}_d{int(d):03d}_{p}_r1"


def close(a, b, rtol=2e-10):
    x, y = float(a), float(b)
    assert (
        math.isfinite(x) and math.isfinite(y) and math.isclose(x, y, rel_tol=rtol, abs_tol=2e-12)
    ), (a, b)


def summary_line(group, **stats):
    for k, v in stats.items():
        yield dict(group=group, check=k, value=v)


def machine_logs():
    records = list(rows(D / "transport.csv"))
    assert sum(a["comparison"] == "pack_vs_direct" for a in records) >= 6
    assert any(a["comparison"] == "direct_repeat" for a in records)
    for x in records:
        assert HEX.fullmatch(x["paths_sha256"]) and HEX.fullmatch(x["encoded_sha256"])
        assert x["direct_warnings"] == ""
    assert len(list(rows(D / "plates.csv"))) == 56
    solver = list(rows(D / "solver_check.csv"))
    assert {r["solver"] for r in solver} == {"ccx_2.23", "scipy", "gpu"} and len(solver) == 6
    for k in ("disp_relative", "force_relative", "free_residual", "symmetry"):
        assert max(abs(float(r[k])) for r in solver) < 1e-6
    directional = next(rows(D / "direction_check.csv"))
    assert (
        float(directional["float64_relative"]) < 1e-12
        and float(directional["float32_relative"]) < 2e-6
    )
    checks = list(rows(D / "slit_check.csv"))
    assert len(checks) >= 8
    assert max(float(r["rel_u"]) for r in checks) < 1e-5
    for f in ("transfer_fea", "texture_external"):
        assert len(list(rows(D / (f + ".csv")))) == 74
    return list(
        summary_line(
            "independent",
            controls=len(records),
            ccx_etc=len(solver),
            same_gcode=sum(int(x["whole_gcode_equal"]) for x in records),
            slit_tests=len(checks),
        )
    )


def coverage(meta):
    pats = {p for s, w, d, p in meta}
    assert len(pats) == 22 and ACCEPT <= pats
    expected = set(itertools.product(SHAPES, range(1, 9), range(1, 100), pats)) | set(
        itertools.product(SHAPES, range(1, 9), [100], ACCEPT)
    )
    assert set(meta) == expected
    failed = []
    for f in ("dense", "one_rejected"):
        for r in rows(D / (f + ".csv")):
            if r["status"] != "ok":
                assert r["status"] == "cli_-18_twice"
                failed.append((r["shape"], int(r["walls"]), int(r["density"]), r["pattern"]))
    assert len(failed) == len(set(failed)) == 256
    assert set(failed) == set(itertools.product(SHAPES, range(1, 9), [100], pats - ACCEPT))


def solve_audit():
    log = []
    meta = {}
    pattern_hash = {}
    f0 = [r for r in rows(D / "fea.csv") if r["case"].startswith("ideal_")]
    o0 = [r for r in rows(D / "opening.csv") if r["case"].startswith("ideal_")]
    assert len(f0) == len(o0) == 2
    ref = {r["shape"]: r for r in f0}
    ori = {r["shape"]: r for r in o0}
    assert len({r["model"] for r in f0}) == len({r["opening_model"] for r in o0}) == 1
    metrics = {}
    duplicates = {}
    for arm, size in ARMS.items():
        suf = "" if arm == "voxel" else "_" + arm
        source = {r["case"]: r for r in rows(D / (arm + ".csv"))}
        coupled = arm.endswith("locked")
        assert len(source) == size
        if coupled:
            assert all(z["pattern"] == "lockedzag" for z in source.values())
        out = {}
        rmax = 0.0
        umax = 0.0
        smax = 0.0
        masserr = 0.0
        unusual = 0.0
        for r, t in zip(
            rows(D / ("fea" + suf + ".csv")), rows(D / ("opening" + suf + ".csv")), strict=True
        ):
            assert all(
                r[k] == t[k] for k in ("case", "shape", "model", "encoded_sha256", "ax", "bend")
            )
            sh = r["shape"]
            n = r["case"]
            assert r["model"] == ref[sh]["model"] and t["opening_model"] == ori[sh]["opening_model"]
            assert int(r["converged"]) == 1
            rmax = max(rmax, float(r["residual_axial"]), float(r["residual_bending"]))
            umax = max(umax, float(r["end_imbalance"]))
            smax = max(smax, float(r["symmetry"]))
            if n.startswith("ideal_"):
                assert arm == "voxel" and n == "ideal_" + sh
                continue
            z = source[n]
            assert z["shape"] == sh and z["encoded_sha256"] == r["encoded_sha256"]
            assert n == case(tag(z), sh) and n not in out
            for col in ("paths_sha256", "gcode_sha256", "encoded_sha256"):
                assert HEX.fullmatch(z[col])
            masserr = max(masserr, abs(float(z["mass_relative_error"])))
            unusual = max(unusual, float(z["unusual_mm3"]))
            if not coupled:
                i = (sh, int(z["walls"]), int(z["density"]), z["pattern"])
                assert i not in meta
                meta[i] = True
                pattern_hash[n] = z["paths_sha256"]
            stiff_a = float(r["ax"]) / float(ref[sh]["ax"])
            stiff_b = float(r["bend"]) / float(ref[sh]["bend"])
            post = [
                k * float(ref[sh][m + "_" + v]) / float(r[m + "_" + v])
                for v in POST
                for m, k in (("a", stiff_a), ("b", stiff_b))
            ]
            opened = [
                k * float(ori[sh][m + "_" + v]) / float(t[m + "_" + v])
                for m, k in (("x", stiff_a), ("top", stiff_b), ("base", stiff_b))
                for v in OPEN
            ]
            assert all(math.isfinite(a) and a > 0 for a in post + opened)
            close(post[10], opened[0], 2e-7)
            close(post[11], opened[6], 2e-7)
            for j in range(0, 18, 6):
                assert opened[j + 3] > 0
                assert (
                    float(t[("x", "top", "base")[j // 6] + "_p999"])
                    >= float(t[("x", "top", "base")[j // 6] + "_p99"]) - 1e-10
                )
            out[n] = (post, opened, int(z["seconds"]), float(z["grams"]), z["encoded_sha256"])
        assert set(out) == set(source) and rmax < 2e-5
        if coupled:
            duplicates.update(out)
        else:
            metrics.update(out)
        log.extend(
            summary_line(
                arm,
                cases=size,
                max_relative_residual=rmax,
                max_imbalance=umax,
                max_asymmetry=smax,
                max_mass_integration_error=masserr,
                max_collapsed_volume_mm3=unusual,
                clipped_cells=sum(int(z["clipped_cells"]) for z in source.values()),
            )
        )
    coverage(meta)
    for r in rows(D / "transport.csv"):
        n = r["case"]
        assert pattern_hash[n] == r["paths_sha256"] and metrics[n][4] == r["encoded_sha256"]
        assert int(r["seconds"]) == metrics[n][2]
        close(r["grams"], metrics[n][3])
    for folder, values in (("points", metrics), ("locked_points", duplicates)):
        seen = set()
        for r in rows(R / (folder + ".csv")):
            n = r["case"]
            assert n == case(tag(r), r["shape"]) and n not in seen
            seen.add(n)
            a = values[n]
            assert int(r["seconds"]) == a[2]
            close(r["grams"], a[3])
            for j, c in enumerate(POST):
                for b, m in enumerate(("a_", "b_")):
                    close(r[m + c], a[0][2 * j + b])
        assert seen == set(values)
    return metrics, pattern_hash, log


def costs_and_margins(metrics):
    records = list(rows(R / "pairs.csv"))
    labels = [r["setting"] for r in records]
    assert len(set(labels)) == len(labels) == 17472
    assert labels == [tag(r) for r in records]
    names = {s: i for i, s in enumerate(labels)}
    costs = np.array([[float(r[k]) for k in PRICE] for r in records])
    assert np.isfinite(costs).all() and costs.min() > 0
    post = np.zeros((len(records), 6, 4))
    opened = np.zeros((len(records), 36))
    roof = np.array([int(r["roof_ok"]) for r in records], dtype=bool)
    caps = {}
    for r in rows(R / "points.csv"):
        if tag(r) == CONTROLS[0]:
            caps[r["shape"]] = float(r["d99"]) + 0.15, float(r["max_gap_mm"]) + 0.2
    assert len(caps) == 2
    for r in rows(R / "points.csv"):
        s = tag(r)
        i = names[s]
        j = SHAPES.index(r["shape"])
        a, b, sec, g, _ = metrics[r["case"]]
        post[i, :, 2 * j : 2 * j + 2] = np.reshape(a, (6, 2))
        opened[i, 18 * j : 18 * (j + 1)] = b
        assert tuple(costs[i, 2 * j : 2 * j + 2]) == (sec, g)
        x, y = caps[r["shape"]]
        assert int(r["roof_ok"]) == int(
            float(r["d99"]) <= x + 1.0e-9 and float(r["max_gap_mm"]) <= y + 1.0e-9
        )
        assert bool(int(r["pair_ok"])) == roof[i]
    assert post.min() > 0 and opened.min() > 0
    for r in rows(R / "opening_pairs.csv"):
        i = names[r["setting"]]
        close(opened[i].min(), r["min_all"])
        for k, l in enumerate(TIERS[1:4], 1):
            close((opened[i] / opened[names[CONTROLS[k]]]).min(), r["ratio_" + l])
    return labels, names, costs, post, opened, roof


def wide_records():
    wide = {}
    for path in (
        S / "footprint.csv",
        S / "extra_tops.csv",
        S / "stress_tops.csv",
        D / "blocks_high.csv",
        D / "tops.csv",
        D / "challenge_tops.csv",
    ):
        if not path.exists():
            continue
        for r in rows(path):
            k = tag(r), r["shape"]
            if k in wide:
                assert r["config_sha256"] == wide[k]["config_sha256"]
            wide[k] = r

    def passes(t):
        ok = True
        for s in ("small", "panel", "block"):
            a = wide[t, s]
            b = wide[CONTROLS[0], s]
            passed = (
                float(a["D99"]) <= float(b["D99"]) + 0.15 + 1e-9
                and float(a["max_gap_mm"]) <= float(b["max_gap_mm"]) + 0.20 + 1e-9
            )
            assert passed == bool(int(a["eligible"]))
            ok &= passed
        return ok

    return passes


def certificate(pattern_hash, labels, names, costs, post, opened, roof):
    """Verify all rejection grounds, then solve a relaxation with known feasible witnesses."""
    wide_ok = wide_records()
    checks = list(rows(R / "guard_checks.csv"))
    data = {}
    for r in rows(D / "challenges.csv"):
        key = r["variant"], r["case"]
        assert key not in data and pattern_hash[r["case"]] == r["paths_sha256"]
        assert max(float(r["residual_axial"]), float(r["residual_bending"])) < float(r["tolerance"])
        data[key] = [float(r["a"]), float(r["b"])]
        assert all(math.isfinite(v) and v > 0 for v in data[key])
    used = set()

    def late(v, t):
        a = []
        for s in SHAPES:
            key = v, case(t, s)
            used.add(key)
            a.extend(data[key])
        return np.array(a)

    log = []
    for mode in ("guarded", "resistant"):
        proof = list(rows(R / (mode + ".csv")))
        strict = mode == "resistant"
        assert [r["level"] for r in proof] == list(TIERS)
        for j, level in enumerate(TIERS):
            p = proof[j]
            initial = roof.copy()
            width = 1 if strict or j != 1 else 2
            if j:
                target = post[names[CONTROLS[j]]] if j < 4 else np.full((6, 4), 0.95)
                target_op = opened[names[CONTROLS[j]]] if j < 4 else np.full(36, 0.95)
                initial &= (post[:, :, ::width] + 1e-12 >= target[:, ::width]).all(axis=(1, 2))
                if strict:
                    initial &= (opened / target_op).min(axis=1) >= 1.0 - 1e-12
            assert int(p["initial"]) == int(initial.sum()), (
                mode,
                level,
                p["initial"],
                initial.sum(),
            )
            pool = set(np.flatnonzero(initial).tolist())
            passed = set()
            tested = set()
            for x in checks:
                if x["protocol"] != mode or x["level"] != level:
                    continue
                t = x["setting"]
                i = names[t]
                assert i in pool and i not in tested
                tested.add(i)
                assert int(x["opening_checks"]) == (36 if strict and j else 0)
                minimum = math.inf
                count = 0
                if j:
                    if strict:
                        minimum = (opened[i] / target_op).min()
                    for u in range(len(POST) + len(LATER)):
                        if u < len(POST):
                            q = post[i, u]
                            b = target[u]
                        else:
                            v = LATER[u - len(POST)]
                            q = late(v, t)
                            b = late(v, CONTROLS[j]) if j < 4 else np.full(4, 0.95)
                        count += 1
                        minimum = min(minimum, min(q[::width] / b[::width]))
                        if minimum < 1 - 1.0e-12:
                            break
                    close(minimum, x["minimum_ratio"])
                assert int(x["checked"]) == count
                failed = "mechanical" if minimum < 1.0 - 1.0e-12 else "" if wide_ok(t) else "roof"
                assert x["reason"] == failed and bool(int(x["passed"])) == bool(not failed)
                if failed:
                    pool.remove(i)
                else:
                    passed.add(i)
            assert len(pool) == int(p["initial"]) - int(p["ruled_out"])
            log.extend(
                summary_line(
                    mode + "_" + level,
                    feasible_superset=len(pool),
                    tested=len(tested),
                    certified_controls_including_winner=len(passed),
                )
            )
            if not pool:
                assert p["status"] == "empty"
                continue
            assert p["status"] == "eligible"
            lower = [min(costs[i, k] for i in pool) for k in range(4)]
            for k, col in enumerate(PRICE):
                witness = names[p["witness_" + col]]
                assert witness in passed
                close(lower[k], costs[witness, k])
                close(lower[k], p["minimum_" + col])

            def rank(i):
                v = [costs[i, k] / lower[k] - 1.0 for k in range(4)]
                return max(v), sum(v) / 4, i

            least = min(rank(i) for i in pool)
            i = least[2]
            assert i in passed and labels[i] == p["setting"], (mode, level, labels[i], p["setting"])
            close(p["cost_excess"], least[0])
            for col, n in enumerate(PRICE):
                close(p[n], costs[i, col])
    assert set(data) == used
    return log


def other():
    log = []
    matches = list(rows(R / "opening_matches.csv"))
    for r in matches:
        if int(r["meets"]):
            assert float(r["fast_S"]) + 1.0e-12 >= float(r["target"])
            assert float(r["lightest_S"]) + 1.0e-12 >= float(r["target"])
        if r.get("interp_left"):
            x = r["interp_left"].split("-", 2)
            y = r["interp_right"].split("-", 2)
            assert x[0] == y[0] and x[2] == y[2] and int(y[1]) - int(x[1]) in (0, 1)
            assert int(x[1]) <= float(r["interp_density"]) <= int(y[1])
    assert sum(1 for _ in rows(R / "intervals.csv")) == 15840
    assert sum(1 for _ in rows(R / "shape_transfer.csv")) == 78
    assert sum(1 for _ in rows(R / "slit_drive.csv")) % 24 == 0
    for stage in ("pilot9", "confirmation"):
        plan = list(rows(R / (stage + "_order.csv")))
        form = list(rows(R / (stage + "_form.csv")))
        assert len(plan) == len(form) == len({r["id"] for r in plan})
        assert sorted(r["id"] for r in plan) == sorted(r["id"] for r in form)
        assert all("arm" not in r and not r["peak_N"] and not r["state"] for r in form)
        if stage == "pilot9":
            assert len(plan) == 9
        log.extend(summary_line(stage, planned_only=len(plan)))
    cpu = list(rows(R / "cpu_comparison.csv"))
    assert len(cpu) >= 22
    errors = {k: max(float(r[k]) for r in cpu) for k in ("K_max_rel", "Q_max_rel", "open_max_rel")}
    assert max(errors.values()) < 0.005
    log.extend(summary_line("cpu", n=len(cpu), **errors))
    return log


def main():
    p = argparse.ArgumentParser()
    p.add_argument(
        "--precheck", action="store_true", help="just the independent solver and CLI checks"
    )
    a = p.parse_args()
    if not __debug__:
        p.error("Assertions must be enabled")
    log = machine_logs()
    if a.precheck:
        print("Initial checks", log)
        return
    metrics, hashes, limits = solve_audit()
    log.extend(limits)
    args = costs_and_margins(metrics)
    log.extend(certificate(hashes, *args))
    log.extend(other())
    with (R / "audit.csv").open("w", encoding="utf8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["group", "check", "value"], lineterminator="\n")
        w.writeheader()
        w.writerows(log)
    print(
        "Validated",
        len(metrics),
        "individual cases and both ordered cost certificates",
        len(log),
        "audit fields",
    )


if __name__ == "__main__":
    main()
