"""Optional browser integration test. Run after build.py. No external page requests."""

import argparse
from itertools import product
from pathlib import Path

from playwright.sync_api import sync_playwright
from rank import ROOT, SH, LEVELS, assess, dataset, tag, BASELINES
from all_patterns import LABELS
from build import read
from slice_cases import key


def test(browser, screen):
    from fine_rank import combined

    _, g = dataset()
    complete = combined()
    roofs = {
        r["case"]: float(r["max_gap_mm"])
        for r in read("data/slice/roof.csv") + read("data/slice/fine_roof.csv")
    }
    ratios = {
        (r["setting"], r["shape"], r["level"]): float(r["min_ratio"])
        for r in read("results/fine_ratios.csv")
    }
    page = browser.new_page(viewport={"width": 1270, "height": 1000})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto((ROOT / "docs/index.html").as_uri())
    page.wait_for_selector("#best tr", timeout=15000)
    assert not errors, errors
    if screen:
        page.screenshot(path=str(screen))
    assert page.locator("#block tr").count() == len(
        {
            r["case"]
            for p in ["block_check", "footprint", "extra_tops", "stress_tops"]
            for r in read("data/slice/" + p + ".csv")
            if r["shape"] == "block"
        }
    )
    interface = """([tier0,shape,cost,scale,roof,other,multi,fine])=>{
        tier=tier0;
        $('shape').value=shape;$('cost').value=cost;$('scale').value=scale;
        $('fine').checked=fine;$('multi').checked=multi;$('roof').checked=roof;$('special').checked=other;
        show();
        return [$('pick').textContent,Number($('metrics').querySelector('strong')?.textContent??0),
           $('best').querySelector('tr>td:last-child')?.textContent]
    }"""
    tests = 0
    for level in range(4):
        page.locator("#reset").click()
        page.locator("#tabs button").nth(level).click()
        assert page.locator("#tabs button[aria-pressed=true]").count() == 1
        final = read("results/final.csv")[level]
        assert page.evaluate("data.final[tier].winner") == final["winner"]
        assert LABELS[final["pattern"]] in page.locator("#finalCard").inner_text()
        page.locator("#risk").evaluate("x=>x.open=true")
        scenarios = [q for q in read("results/stress.csv") if q["level"] == final["level"]]
        assert page.locator("#stress tr").count() == len(scenarios)
        for j, q in enumerate(scenarios):
            assert (
                LABELS[q["winner"].split("-", 2)[2]]
                in page.locator("#stress tr").nth(j).inner_text()
            )
        near = sum(
            int(q["passed"]) for q in read("results/near.csv") if q["level"] == final["level"]
        )
        assert f"有 {near} 项" in page.locator("#ties").inner_text()
        for shape, scale, fine in product(["both", *SH], [1, 0.95, 1.05], [False, True]):
            grid = complete if fine else g
            shapes = SH if shape == "both" else (shape,)
            variants = [
                (w, q, False, q) for w in [None, 0, 0.25, 0.5, 0.75, 1] for q in (False, True)
            ]
            if scale == 1:
                variants.extend(
                    [
                        (None, True, False, False),
                        (None, False, True, False),
                        (None, True, True, True),
                        (None, False, False, True),
                    ]
                )
            for weight, roof, other, multi in variants:
                candidates = {
                    k
                    for k in grid
                    if (
                        not level
                        or not multi
                        or all(ratios[tag(k), s, LEVELS[level]] >= scale - 1e-10 for s in shapes)
                    )
                    and (not other or k[2] not in ("lightning", "supportcubic"))
                    and (
                        not roof
                        or all(
                            roofs[key((s, *k, 1))] <= roofs[key((s, *BASELINES[0], 1))] + 0.2
                            for s in shapes
                        )
                    )
                }
                sol = assess(
                    grid, level, shapes=shapes, scale=scale, weight=weight, candidates=candidates
                )
                args = [
                    level,
                    shape,
                    "balance" if weight is None else str(weight),
                    str(scale),
                    roof,
                    other,
                    multi,
                    fine,
                ]
                name, n, score = page.evaluate(interface, args)
                assert len(sol) == n, (args, len(sol), n)
                if sol:
                    (w, d, p), expected, _ = sol[0]
                    assert name.endswith(f"{w} 圈 · {d}% {LABELS[p]}"), (args, name, w, d, p)
                    assert abs(float(score[:-1]) - expected * 100) < 0.00501, (
                        args,
                        name,
                        score,
                        expected,
                    )
                tests += 1
        print("UI scenarios", tests, flush=True)
    page.locator("#reset").click()
    page.locator("#plane").select_option("thin")
    assert page.locator("#plot circle").count() == 2472
    for edge, density in product((40, 160), (15, 25, 30, 50)):
        page.locator("#filter").select_option("all")
        page.locator("#edge").select_option(str(edge))
        page.locator("#pct").select_option(str(density))
        assert page.locator("#ordered tr").count() == 22
        w = [
            r
            for r in read("results/wall_pairs.csv")
            if r["shape"] == "short" + str(edge) and int(r["density"]) == density
        ]
        assert len(w) == page.locator("#wallTable tr").count() == 4
        for j, q in enumerate(w):
            got = page.locator("#wallTable tr").nth(j).locator("td").all_text_contents()
            assert got[2] == f"{float(q['triangles_s_layer']):.2f}"
            assert got[5] == ("是" if int(q["triangles_between"]) else "否")
            cool = next(
                y
                for y in read("results/cooling.csv")
                if y["shape"] == q["shape"] and y["walls"] == q["walls"] and y["density"] == "0"
            )
            assert (
                page.locator("#coolingTable tr").nth(j).locator("td").nth(1).text_content()
                == cool["on_minus_off_s"] + " 秒"
            )
        r = [
            row
            for row in read("results/size_between.csv")
            if row["shape"] == "short" + str(edge) and int(row["density"]) == density
        ]
        assert len(r) == 22
        n = sum(int(row["between"]) for row in r)
        assert page.locator("#ordered .mid").count() == n
        page.locator("#filter").select_option("mid")
        assert page.locator("#ordered tr").count() == n + 2
    for width in (375, 768, 1024, 1366):
        page.set_viewport_size({"width": width, "height": 980})
        assert page.evaluate("document.documentElement.scrollWidth") <= width, (
            width,
            "page overflow",
        )
    assert not errors, errors
    page.close()
    print("Verified", tests, "scenarios and 8 size/density comparisons in 4 viewport sizes")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument(
        "--channel", default=None, help="e.g. msedge or chrome, default Playwright Chromium"
    )
    p.add_argument("--screenshot", type=Path)
    args = p.parse_args()
    with sync_playwright() as pl:
        b = pl.chromium.launch(channel=args.channel, headless=True)
        test(b, args.screenshot)
        b.close()
