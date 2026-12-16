"""Compose the Chinese report directly from the analysis tables."""

import argparse
from pathlib import Path
import math

from all_patterns import LABELS
from build import read
from paths import ROOT
from rank import LEVELS, tag, dataset

HERE = ROOT / "src"
URL = "https://github.com/Icather/petg-infill-study"
NAMES = ["外观试装", "轻载", "一般承力", "高载"]
DOI = [
    "10.1088/1742-6596/3153/1/012008",
    "10.3390/polym14122446",
    "10.3390/polym15102268",
    "10.3390/pr13092733",
    "10.1007/s11665-026-15100-6",
    "10.3390/jmmp10100411",
    "10.3390/polym17121645",
    "10.2991/978-94-6463-982-7_24",
]


def ref(n, label=None):
    return f'<a href="https://doi.org/{DOI[n - 1]}">{label or f"[{n}]"}</a>'


def table(columns, rows, style="", colors=None):
    h = "".join(f"<th>{c}</th>" for c in columns)
    colors = colors or {}
    r = "".join(
        '<tr class="'
        + colors.get(i, "")
        + '">'
        + "".join("<td>" + str(x) + "</td>" for x in row)
        + "</tr>"
        for i, row in enumerate(rows)
    )
    return f'<table class="{style}"><thead><tr>{h}</tr></thead><tbody>{r}</tbody></table>'


def caption(s):
    return '<div class="caption">' + s + "</div>"


def stats(items):
    return (
        '<div class="statline">'
        + "".join(f"<div><b>{b}</b><span>{s}</span></div>" for b, s in items)
        + "</div>"
    )


def title(section, name, lead):
    return f'<div class="k">{section}</div><h2>{name}</h2><p class="lead">{lead}</p>'


def note(s, style="note"):
    return '<div class="' + style + '">' + s + "</div>"


def hm(t):
    t = int(float(t))
    return f"{t // 3600:02}:{t // 60 % 60:02}:{t % 60:02}"


def name(k, short=False):
    if isinstance(k, str):
        w, d, p = k.split("-", 2)
        k = (int(w[:-1]), int(d), p)
    return f"{k[0]}{'墙' if not short else ''} · {k[1]}% {LABELS[k[2]]}"


def lineplot(items, maximum, step, unit, colors=None):
    colors = colors or {}
    start = 168
    total = 455
    last = 26 * len(items) + 16
    svg = f'<svg viewBox="0 0 704 {last + 37}">'
    for j in range(round(maximum / step) + 1):
        x = start + total * j * step / maximum
        svg += f'<path d="M{x} 4 V{last}" stroke="#d9e4e5"/><text font-size="11.5" x="{x}" y="{last + 18}" fill="#426073" text-anchor="middle">{step * j:g}</text>'
    for i, (k, v) in enumerate(items):
        y = 10 + 26 * i
        a = v * total / maximum
        col = colors.get(i, "#278b7c")
        svg += f'<text x="0" y="{y + 12}" font-size="13" fill="#153446">{k}</text><rect x="{start}" y="{y}" width="{a}" height="15" rx="3" fill="{col}"/><text x="{start + a + 6}" y="{y + 12}" font-size="12" fill="#193d4f">{v:.2f}</text>'
    return (
        svg
        + f'<text x="699" y="{last + 18}" text-anchor="end" font-size="12" fill="#496475">{unit}</text></svg>'
    )


def geometry():
    svg = '<svg viewBox="0 0 712 140"><rect x="0" y="0" width="712" height="140" rx="8" fill="#f1f6f7"/>'
    svg += '<g stroke="#29647a" fill="none" stroke-width="1.4"><rect x="28" y="47" width="448" height="58"/><rect x="84" y="52" width="336" height="48" fill="#d4f0e8" stroke="#158774" stroke-dasharray="3 2"/>'
    for i in range(13):
        svg += f'<path d="M{84 + i * 28} 47v58" stroke="#399080" stroke-width="1"/>'
    return (
        svg
        + """<path d="M28 38V25H476V38M28 25l7 -3M28 25l7 3M476 25l-7 -3M476 25l-7 3M84 110v6H420v-6"/>
      <rect x="548" y="39" width="114" height="67" fill="#e1edee"/><path d="M548 45H662M548 100H662" stroke="#007b69" stroke-width="6"/>
      <path d="M555 94l30 -43l29 43l31 -43l11 18M678 39v67m-5 0h10m-10 -67h10" stroke="#498699"/>
      </g><g font-size="12" fill="#244655" text-anchor="middle">
      <text x="252" y="20">沿 X 的 160 mm 长梁 · 俯视</text><text x="252" y="133">中央 120 mm ／ 12 个分箱，每箱 10 mm</text>
      <text x="607" y="22">截面示意</text><text x="694" y="76">H</text><text x="607" y="127">宽 24 mm</text>
      <text x="50" y="80">端部</text><text x="449" y="80">端部</text></g></svg>"""
    )


def scatter():
    samples = read("data/external/reconstructed.csv")
    measured = {r["exp"]: float(r["mean_MPa"]) for r in read("results/external_predictions.csv")}
    out = '<svg viewBox="0 0 702 220">'
    for j, ori in enumerate(["X", "Y"]):
        x0 = 35 + j * 355
        part = [(float(r["A1"]), measured[r["exp"]]) for r in samples if r["orientation"] == ori]
        hi = math.ceil(max(x for x, _ in part) / 10) * 10
        lo = math.floor(min(x for x, _ in part) / 10) * 10
        yhi = math.ceil(max(y for _, y in part) / 10) * 10
        col = ["#168675", "#386e8c"][j]
        out += f'<text x="{x0}" y="14" font-size="13" font-weight="bold" fill="{col}">{["平放 X", "侧放 Y"][j]}　·　37 组</text>'
        for k in range(5):
            px = x0 + 70 * k
            py = 175 - k * 36
            out += f'<path stroke="#d9e5e6" d="M{px} 31 V175M{x0} {py}h280"/><g font-size="11" fill="#486476"><text x="{px}" y="191" text-anchor="middle">{lo + (hi - lo) * k / 4:g}</text><text x="{x0 - 6}" y="{py + 3}" text-anchor="end">{yhi * k / 4:g}</text></g>'
        for x, y in part:
            out += f'<circle cx="{x0 + (x - lo) / (hi - lo) * 280}" cy="{175 - y / yhi * 144}" r="3.7" fill="{col}" opacity=".8"/>'
        out += f'<text x="{x0 + 145}" y="211" text-anchor="middle" font-size="12" fill="#3d5968">仿切 A（mm²）</text>'
    return out + "</svg>"


class Study:
    def __init__(self):
        from fine_rank import combined

        self.runs = dataset()[0] + read("data/slice/fine.csv")
        self.g = combined()
        assert len(self.g) == 3153
        self.index = {tag(k): k for k in self.g}
        self.sens = {
            (r["pool"], r["level"], r["scenario"]): r for r in read("results/sensitivity.csv")
        }
        self.diag = {(r["level"], r["scenario"]): r for r in read("results/diagnostics.csv")}
        self.win = [self.index[self.sens["full", l, "primary"]["winner"]] for l in LEVELS]
        self.direct = {(r["level"], r["scenario"]): r for r in read("results/directions.csv")}
        self.joint = [self.index[self.direct[l, "joint"]["winner"]] for l in LEVELS]
        self.fine = [
            self.index[r["winner"]] for r in read("results/fine.csv") if r["scenario"] == "joint"
        ]
        self.final = [self.index[r["winner"]] for r in read("results/final.csv")]
        self.finish = read("results/final.csv")
        self.foot = (
            read("data/slice/footprint.csv")
            + read("data/slice/extra_tops.csv")
            + read("data/slice/stress_tops.csv")
        )
        self.blocks = read("data/slice/block_check.csv")
        self.open = (
            read("data/slice/open_check.csv")
            + read("data/slice/walls.csv")
            + read("data/slice/cooling.csv")
        )
        self.size = read("data/slice/size_check.csv")
        self.ids = {
            r["case"]
            for tb in [self.runs, self.blocks, self.open, self.size, self.foot]
            for r in tb
        }
        self.count = len(self.ids) + len(read("data/external/reconstructed.csv"))
        self.margin = read("results/margins.csv")
        self.pilot = read("protocols/pilot.csv")
        self.roof = {
            r["case"]: r for r in read("data/slice/roof.csv") + read("data/slice/fine_roof.csv")
        }

    def choice(self, level, variant="primary", pool="full"):
        return self.sens[pool, level, variant]

    def alt(self, i, option):
        return self.diag[LEVELS[i], option]["winner"]

    def tier(self, i):
        return self.g[self.win[i]]

    def cost(self, k, s):
        a = self.g[k][s]
        return hm(a["seconds"]) + " / " + f"{a['grams']:.2f}"


def compose():
    from report_pages import pages

    s = Study()
    entries = pages(s)
    body = []
    for ix, (label, html) in enumerate(entries):
        body.append(f"""<article><header><b>PETG　/　A1　·　INFILL STUDY</b><span>{label}　/　技术报告　PETG-01</span></header>
        <main>{html}</main><footer><span>Icather　 ·　 2026-12-16　 ·　 v1.0　 ·　 计算研究与外部试验再分析</span><span>{ix + 1:02}　/　{len(entries):02}</span></footer></article>""")
    return (
        '<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>拓竹 A1 的 PETG 稀疏填充研究 · 四档工艺选择</title><style>'
        + (HERE / "paper.css").read_text("utf8")
        + "</style><body>"
        + "".join(body)
        + "</body></html>"
    )


def main():
    import sys
    from playwright.sync_api import sync_playwright

    sys.modules["report"] = sys.modules[__name__]
    p = argparse.ArgumentParser()
    p.add_argument("--channel", default=None)
    p.add_argument("--html", type=Path)
    p.add_argument("--pdf", type=Path, default=ROOT / "docs/report.pdf")
    args = p.parse_args()
    doc = compose()
    if args.html:
        args.html.write_text(doc, "utf8")
    with sync_playwright() as pl:
        b = pl.chromium.launch(channel=args.channel, headless=True)
        page = b.new_page()
        page.emulate_media(media="print")
        page.set_content(doc)
        page.evaluate("document.fonts.ready")
        free = page.evaluate("""[...document.querySelectorAll('article')].map(a=>{
          let m=a.querySelector('main'),f=a.querySelector('footer');
          return [Math.floor(f.getBoundingClientRect().top-m.getBoundingClientRect().bottom),
             Math.max(0,...[...a.querySelectorAll('table, p, h1, h2, h3, div')].map(el=>el.scrollWidth-el.clientWidth))]})""")
        print("Clearance and overflow px", free)
        assert min(e[0] for e in free) > 9 and max(e[1] for e in free) < 3
        page.pdf(
            path=str(args.pdf),
            prefer_css_page_size=True,
            print_background=True,
            tagged=True,
            outline=True,
        )
        b.close()


if __name__ == "__main__":
    main()
