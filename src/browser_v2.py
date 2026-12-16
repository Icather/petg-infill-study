"""Open the real, offline explorer, including interaction, mobile and CSV checks."""

import argparse
import csv
import io
from pathlib import Path
from tempfile import TemporaryDirectory

from playwright.sync_api import sync_playwright


def check(path, shots=None, channel="msedge"):
    if shots:
        shots.mkdir(exist_ok=True, parents=True)
    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            channel=channel if channel != "chromium" else None, headless=True
        )
        errs = []
        context = browser.new_context(accept_downloads=True, device_scale_factor=0.85, offline=True)
        page = context.new_page()
        page.on("pageerror", lambda exc: errs.append(str(exc)))
        page.set_default_timeout(6000)
        page.goto(path.resolve().as_uri())
        page.evaluate("document.fonts.ready")
        print("Title", page.title(), "errors", errs, flush=True)
        assert not errs, errs
        preview = page.evaluate("data.preview")
        assert page.locator(".tile").count() == 22 and page.locator(".tier").count() == 5
        assert page.locator("#matches tbody tr").count() == 22
        if not preview:
            assert page.evaluate("data.rows.length===17472 && data.locked.length===792")
            assert page.evaluate("data.rows.every(r=>r.length===31 && r.every(Number.isFinite))")
        for w in (1440, 1024, 730, 390, 320):
            page.set_viewport_size({"width": w, "height": 980})
            page.evaluate("drawScatter();drawCost()")
            limits = page.evaluate("""()=>[document.documentElement.scrollWidth, innerWidth, Array.from(
            document.querySelectorAll("button.tier,.controls,header,.summary,nav,#tiles,.tile"))
            .filter(x=>x.scrollWidth>x.clientWidth+2).map(x=>x.id||x.className)]""")
            print(w, limits, flush=True)
            assert limits[0] <= limits[1] + 1 and not limits[2]
            if shots and w in (390, 1440):
                for id in ("hero", "study", "match"):
                    page.locator("#" + id).screenshot(path=str(shots / (f"交互_{id}_{w}.png")))
        page.set_viewport_size({"width": 1300, "height": 900})
        for method in ("main",) if preview else ("main", "robust", "resistant"):
            page.select_option("#methodChoice", method)
            for i in range(5):
                page.locator(f'[data-level="{i}"]').click()
                assert page.locator(".tier.active").get_attribute("data-level") == str(i)
                assert page.locator("#matches tbody tr").count() == 22
                assert not errs, errs
        page.click("#reset")
        page.select_option("#walls", "0")
        page.select_option("#shape", "1")
        page.select_option("#measure", "joint")
        assert page.locator("#rule option[value=interp]").is_disabled()
        page.select_option("#measure", "px")
        page.select_option("#rule", "band")
        page.fill("#target", "60")
        assert page.evaluate("matching.every(a=>Math.abs(a.s-0.60)<0.0200001)")
        page.select_option("#rule", "interp")
        assert page.evaluate(
            "matching.every(a=>a.r[1]===a.b[1]&&a.b[2]-a.r[2]<=1&&Math.abs(a.s-0.60)<0.0000001)"
        )
        if not preview:
            assert page.locator("#iTable tbody tr").count() == 22
            assert "八角螺旋" in page.locator("#iSummary").inner_text()
            page.select_option("#irule", "8")
            assert not page.locator("#iTable .pass").count()
            page.fill("#idensity", "100")
            assert page.locator("#iTable tbody tr").count() == 0
            page.click("#iReset")
            for key in ("hole", "waist", "slot", "elbow"):
                page.select_option("#ig", key)
                for code in ("regular", "oriented", "fine"):
                    page.select_option("#iv", code)
                    assert page.locator("#sTable tbody tr").count() == 3
            page.select_option("#ih", "6")
            page.select_option("#im", "down")
            page.select_option("#itest", "ztail")
            assert page.locator("#shape6").is_visible()
            page.select_option("#iv", "regular")
            page.select_option("#igroup", "all")
            assert page.locator("#sTable tbody tr").count() >= 59
            assert not errs, errs
        page.click("#general")
        page.select_option("#rule", "min")
        page.select_option("#preference", "mass")
        if not preview:
            page.select_option("#walls", "1")
            page.select_option("#measure", "pb")
            page.check("#lock")
            page.uncheck("#roof")
            assert page.evaluate("cloudRows.length") == 2184
            page.select_option("#measure", "jointP")
            assert page.evaluate("cloudRows.every(r=>value(r)>0)")
        page.locator('[data-pat="2"]').click()
        assert page.locator("#axis").input_value() == "density"
        page.click("#reset")
        if page.locator("#matches tbody button").count():
            page.locator("#matches tbody button").first.click()
            assert page.locator("#matches tbody .active").count() == 1
        for selector, key in (("#csvMatch", "matching"), ("#download", "rendered")):
            with page.expect_download() as dl:
                page.click(selector)
            with TemporaryDirectory() as folder:
                dest = Path(folder) / "data.csv"
                dl.value.save_as(dest)
                lines = list(csv.reader(io.StringIO(dest.read_text("utf-8-sig"))))
                assert len(lines) == page.evaluate(key + ".length") + 1 and len(lines) > 1
                assert len({len(a) for a in lines}) == 1
        page.fill("#target", "499")
        assert page.evaluate("matching.length") == 0
        assert not errs, errs
        print("Offline, tiers, settings, band, no extrapolation, exports and empty search passed.")
        browser.close()


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument(
        "path",
        nargs="?",
        type=Path,
        default=Path(__file__).resolve().parents[1] / "docs/strength.html",
    )
    p.add_argument("--shots", type=Path)
    p.add_argument("--channel", default="msedge")
    a = p.parse_args()
    check(a.path, a.shots, a.channel)
