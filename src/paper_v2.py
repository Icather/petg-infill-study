"""Compile the Chinese technical paper directly from tables, figures and links."""

import argparse
import csv
import html
import re
from functools import lru_cache
from pathlib import Path

from all_patterns import LABELS
from study import setting_from_label

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
OUT = ROOT / "results/v2"
SRC = ROOT / "data/v2"
ART = ROOT / "assets/v2"
GH = "https://github.com/Icather/petg-infill-study"
VERSION = "v2.0.0"
WEB = GH + "/blob/" + VERSION + "/"
H = "6w-100-hilbertcurve"
C = "6w-100-concentric"
Z = "6w-100-zig-zag"
ONE = "1w-100-hilbertcurve"
PAPERS = [
    ("Košťál 等", "PETG 不同图案和密度的拉伸组均值", "10.1088/1742-6596/3153/1/012008"),
    ("Bembenek 等", "打印方向、层高与内部结构共同变化", "10.3390/polym14122446"),
    ("Lopes 等", "两方向弯曲破坏力与另行归一化的打印时间", "10.3390/polym15102268"),
    ("Menargues 等", "20% 网格下 1 至 5 圈墙的最大拉力", "10.3390/pr13092733"),
    ("Islam 等", "不同载荷模式下的图案变化", "10.1007/s11665-026-15100-6"),
    ("Saedan 与 Tachajapong", "111 组 PETG 拉伸及其公开数据", "10.3390/jmmp10100411"),
    ("Iacob 等", "直线填充三点弯曲及密度趋势", "10.3390/polym17121645"),
    ("Purba 等", "同机型的 30% 填充图案、极限拉伸和时间", "10.2991/978-94-6463-982-7_24"),
    ("Rivet 等", "按打印路径构造有限元模型的先例", "10.1016/j.addma.2022.103348"),
    ("Mercado-Colmenero 等", "PETG 压缩模型与泊松比假设", "10.3390/polym12102202"),
    ("Azcaray 等", "路径方向、弹性模量、拉伸与带缺口弯曲", "10.3390/app16199401"),
    ("Rihar 与 Hozdić", "未浸油、无碳纤维的 PETG 组对照", "10.3390/polym18050654"),
    ("Liu 等", "16 组工艺的拉伸、时间及材料利用率", "10.53941/jimme.2026.100006"),
    ("Wakefield 等", "弯曲试验中白化与裂纹的观测", "10.3390/jmmp10080266"),
    ("Özen 等", "拉伸试验的几何、夹持过渡与应力集中", "10.3390/ma14102556"),
    ("Piroh 等", "V 形缺口 PETG 试件断裂前的变形定位", "10.1016/j.rineng.2026.113795"),
]
TDS = "https://store.bblcdn.com/s7/default/696ec1d873084d049c735f3defc4610c/Bambu_PETG_Basic_Technical_Data_Sheet.pdf"
CONFIG = "https://github.com/bambulab/BambuStudio/blob/7aff212e8ab491fb29065973e65de5e5fe0918b8/src/libslic3r/PrintConfig.cpp"
AXES = ["12 mm 拉伸", "12 mm 弯曲", "6 mm 拉伸", "6 mm 弯曲"]


def load(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


@lru_cache(maxsize=12)
def tabledata(name):
    return load(OUT / (name + ".csv"))


def one(rows, **filters):
    r = [r for r in rows if all(str(v) == r[k] for k, v in filters.items())]
    if len(r) != 1:
        raise ValueError(filters, len(r))
    return r[0]


def option(name):
    if not name:
        return "未找到"
    w, d, p = setting_from_label(name)
    return f"{w} 圈 · {d}% {LABELS[p]}"


def pct(x, n=1):
    return f"{100 * float(x):.{n}f}%"


def val(x, n=3):
    return f"{float(x):.{n}f}"


def duration(s):
    s = round(float(s))
    return f"{s // 3600}:{s // 60 % 60:02}:{s % 60:02}"


def effort(r, shape="beam"):
    return f"{duration(r[shape + '_seconds'])} / {float(r[shape + '_grams']):.2f}"


def tab(head, body, style="", marks=()):
    def row(elems, heading=False, mark=False):
        o = "th" if heading else "td"
        content = "".join(f"<{o}>{e}</{o}>" for e in elems)
        return ("<tr class='mark'>" if mark else "<tr>") + content + "</tr>"

    return (
        f"<table class='{style}'><thead>"
        + row(head, True)
        + "</thead><tbody>"
        + "".join(row(r, mark=i in marks) for i, r in enumerate(body))
        + "</tbody></table>"
    )


def chart(key, caption="", small=False):
    text = (ART / (key + ".svg")).read_text("utf8")
    svg = text[text.index("<svg") :].strip()
    desc = f"<figcaption class='cap'>{caption}</figcaption>" if caption else ""
    return (
        f"""<figure><div class="chart{" shortchart" if small else ""}">{svg}</div>{desc}</figure>"""
    )


def paragraph(s, style=""):
    return f"<p class='{style}'>{s}</p>"


def call(s, warning=False):
    return f"<div class='note{' warning' if warning else ''}'>{s}</div>"


def aim(s):
    return paragraph(s, "intro")


def small(s):
    return paragraph(s, "small")


def link(href, body):
    return f'<a href="{html.escape(href, quote=True)}">{body}</a>'


def paper(no):
    return link("https://doi.org/" + PAPERS[no - 1][2], f"[P{no:02}]")


def data(name, body=None):
    return link(WEB + "results/v2/" + name + ".csv", body or name + ".csv")


def page(topic, title, source, *parts):
    return topic, title, source, "".join(parts)


def compose(pages, draft=False):
    articles = []
    for i, (topic, title, source, body) in enumerate(pages, 1):
        title_tag = "h1" if i == 1 and not draft else "h2"
        banner = "方法排版检查，非发布稿" if draft else "PETG　/　拓竹 A1　　" + topic
        articles.append(f"""<article>
<header><span>{banner}</span><small>ICATHER　 /　 PETG INFILL STUDY　　2.0.0</small></header>
<main><{title_tag}>{title}</{title_tag}>{body}</main>
<footer><span>{source}</span><strong>{i:02}　/　{len(pages):02}</strong></footer></article>""")
    styles = (HERE / "edition_v2.css").read_text(encoding="utf-8-sig")
    doc = f"""<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<title>拓竹 A1 的 PETG 填充、打印时间与起裂风险 · Icather · v2.0.0</title>
<style>{styles}</style><body>{"".join(articles)}</body></html>"""
    assert "@@" not in doc and "nan%" not in doc and "None" not in doc
    return doc


def render(pages, pdf, channel, snapshot=None, draft=False):
    from playwright.sync_api import sync_playwright
    from pypdf import PdfReader

    doc = compose(pages, draft=draft)
    if snapshot:
        snapshot.write_text(doc, "utf8", newline="\n")
    pdf.parent.mkdir(exist_ok=True, parents=True)
    with sync_playwright() as pw:
        b = pw.chromium.launch(channel=None if channel == "chromium" else channel, headless=True)
        ctx = b.new_context(offline=True)
        page = ctx.new_page()
        page.emulate_media(media="print")
        page.set_content(doc)
        page.evaluate("document.fonts.ready")
        layout = page.evaluate("""[...document.querySelectorAll('article')].map(a=>{
          const m=a.querySelector('main'),f=a.querySelector('footer');
          const gap=f.getBoundingClientRect().top-m.getBoundingClientRect().bottom;
          const overflow=Math.max(...[...a.querySelectorAll('table, p, h1, h2, h3, div, td, header, footer')].map(x=>x.scrollWidth-x.clientWidth));
          const side=m.getBoundingClientRect().right;
          const clips=[...a.querySelectorAll('td,th,table,figure')].filter(x=>x.getBoundingClientRect().right>side+2);
          const over=[...a.querySelectorAll('svg text')].filter(t=>{
              const o=t.ownerSVGElement.getBoundingClientRect(),r=t.getBoundingClientRect();
              return r.left<o.left-1 || r.right>o.right+1 || r.top<o.top-1 || r.bottom>o.bottom+1});
          return [Math.floor(gap),overflow,clips.length,over.map(t=>t.textContent.slice(0,64))]
        })""")
        bad = []
        for i, (gap, overflow, clips, outer) in enumerate(layout):
            print(i + 1, "gap", gap, "excess", overflow, clips, outer[:2], pages[i][1])
            if gap < 10 or overflow > 2 or clips or outer:
                bad.append(i + 1)
        if bad:
            raise ArithmeticError(f"Layout failed on pages {bad}")
        page.pdf(
            path=str(pdf),
            prefer_css_page_size=True,
            tagged=True,
            outline=True,
            print_background=True,
        )
        b.close()
    reader = PdfReader(pdf)
    assert len(reader.pages) == len(pages)
    for i, p in enumerate(reader.pages):
        t = re.sub(r"\s", "", p.extract_text())
        assert len(t) > 95 and "�" not in t, (i, len(t))
        assert 590 < float(p.mediabox.width) < 600 and 838 < float(p.mediabox.height) < 847
    print("PDF", pdf.name, len(pages), pdf.stat().st_size, "bytes")


def main():
    import sys

    sys.modules["paper_v2"] = sys.modules[__name__]
    p = argparse.ArgumentParser()
    p.add_argument("--channel", default="msedge")
    p.add_argument("--html", type=Path)
    p.add_argument("--pdf", type=Path, default=ROOT / "docs/strength.pdf")
    p.add_argument("--method-only", action="store_true")
    args = p.parse_args()
    from paper_methods import background, external, methods, refs

    if args.method_only:
        if args.pdf.resolve().is_relative_to(ROOT):
            p.error("Use an external proof path")
        pages = [*methods(), *background(), *external(), *refs()]
    else:
        from paper_results import manuscript

        pages = manuscript()
    render(pages, args.pdf, args.channel, args.html, args.method_only)


if __name__ == "__main__":
    main()
