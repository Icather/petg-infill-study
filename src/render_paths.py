"""Export the last internal layer below the roof as anonymized SVG."""

import argparse
import gzip
from pathlib import Path

from build import read
from paths import strokes
from slice_cases import ROOT, sha


def render(cache):
    rows = read("data/slice/footprint.csv") + read("data/slice/extra_tops.csv")
    items = [
        ("1% 自适应立方体", "block_w2_d001_adaptivecubic_r1", "#ae530c"),
        ("8% 自适应立方体", "block_w2_d008_adaptivecubic_r1", "#325b72"),
        ("4% Cross Zag", "block_w2_d004_crosszag_r1", "#006f5d"),
    ]
    svg = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1134 508" width="1134" height="508">
    <title>160 mm 方块封顶前的实际正挤出路径</title>
    <rect x="0" y="0" width="1134" height="508" fill="#f3f7f8" rx="15"/>
    <g font-family="Microsoft YaHei, Noto Sans CJK SC, sans-serif" fill="#16384b">
    <text x="29" y="37" font-size="22" font-weight="bold">封顶前一层的切片路径</text>
    <text x="1104" y="36" font-size="16" text-anchor="end">160 × 160 × 40 mm　/　2 圈墙　/　第 195 层</text>"""
    for i, (label, case, color) in enumerate(items):
        row = next(r for r in rows if r["case"] == case)
        raw = gzip.open(cache / (case + ".gz"), "rb").read()
        assert sha(raw) == row["gcode_sha256"]
        layer = raw.split(b"; CHANGE_LAYER")[195]
        lines = strokes(b"; CHANGE_LAYER" + layer)[0]
        d = " ".join(f"M{x:.3f},{y:.3f}L{xx:.3f},{yy:.3f}" for x, y, xx, yy, *_ in lines)
        gap = float(row["max_gap_mm"])
        x = 202 + i * 365
        svg += f"""<g transform="translate({x},0)">
        <text x="0" y="78" text-anchor="middle" font-size="21" font-weight="bold" fill="{color}">{label}</text>
        <rect x="-165" y="94" width="330" height="330" fill="white"/>
        <path d="{d}" fill="none" stroke="{color}" stroke-width=".82" transform="translate(0,259) scale(2.05,-2.05)"/>
        <text x="0" y="457" text-anchor="middle" font-size="18">最长连续无支承段约 {gap:.1f} mm</text></g>"""
    svg += '<text x="567" y="490" text-anchor="middle" font-size="15" fill="#476072">线条表示下层的路径中心，已加粗以便阅读。所列弧长沿上方首个封顶层的走线计算。</text></g></svg>'
    (ROOT / "assets").mkdir(exist_ok=True)
    (ROOT / "assets/roof.svg").write_text(svg, encoding="utf8", newline="\n")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--cache", type=Path, required=True)
    render(p.parse_args().cache)
