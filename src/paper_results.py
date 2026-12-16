"""Typeset results from the release tables. Missing observations cannot silently turn into zero."""

from collections import Counter
from statistics import median

from coupons import TITLES
from fracture import DIMS
from paper_methods import background, external, methods, refs
from paper_v2 import (
    AXES,
    GH,
    LABELS,
    ONE,
    SRC,
    VERSION,
    WEB,
    C,
    H,
    Z,
    aim,
    call,
    chart,
    data,
    duration,
    effort,
    link,
    load,
    one,
    option,
    page,
    paper,
    paragraph,
    pct,
    small,
    tab,
    tabledata,
    val,
)
from rank import tag
from study import CONTROL, LEVELS, MODES, NAMES


def winners(name):
    rows = tabledata(name)
    return [one(rows, level=x) for x in LEVELS]


def final(name="resistant"):
    return one(tabledata(name), level="high")["setting"]


def valid(r):
    return r["status"] == "eligible"


def desc(r):
    return option(r["setting"]) if valid(r) else "无解"


def source(*names):
    return "　·　".join(data(k) for k in names)


def ratio(a, b):
    return float(a) / float(b)


def span(rows, k, n=1):
    x = [float(r[k]) for r in rows]
    return pct(min(x), n) + "–" + pct(max(x), n)


def diff(rows, k, n=1):
    x = [(float(r[k]) - 1) * 100 for r in rows]
    return f"{min(x):+.{n}f}% 至 {max(x):+.{n}f}%"


def winner_cost(r, sh):
    return effort(r, sh) if valid(r) else "—"


def high_controls():
    return [one(tabledata("vs_hilbert"), setting=k) for k in (ONE, H, Z, C)]


def title():
    res = winners("resistant")
    hi = res[3]
    h = one(tabledata("pairs"), setting=H)
    dt = float(h["beam_seconds"]) - float(hi["beam_seconds"])
    dm = float(hi["beam_grams"]) - float(h["beam_grams"])
    sign = "节省" if dt >= 0 else "多用"
    u = one(tabledata("ceilings"), scope="vm4", wall_filter=0, at_max=1)
    title = "PETG 填充图案、工时与抗裂筛选"
    yield page(
        "摘要与选型",
        title,
        link(GH + "/tree/" + VERSION, "公开代码与数据")
        + "　·　"
        + source("resistant", "guard_checks"),
        "<div class='cue'>技术研究报告　 /　 五种使用工况　 /　 PETG Basic　 /　 Icather</div>",
        aim(
            "同样用拓竹 A1，保留顶底各 5 层，怎样在满足使用要求后，尽量减少时间和耗材？对 22 种稀疏图案、8 档墙数和两种厚度做了 34,944 个主切片，用内部走线建立三维弹性模型。"
        ),
        "<h3>按抗裂条件筛选的候选</h3>",
        tab(
            ["工况", "墙圈、稀疏密度和图案", "12 mm 梁　时长 / g", "6 mm 梁　时长 / g"],
            [
                [n, desc(r), winner_cost(r, "beam"), winner_cost(r, "thin")]
                for n, r in zip(NAMES, res)
            ],
            "pick",
            marks=(3,),
        ),
        small(
            "时长按时、分、秒表示。两梁均长 160 mm、宽 24 mm，平放，0.4 mm 喷嘴、0.20 mm 层高、内部实心为直线。数字是整件切片估计，不能当作其他几何的工时。"
        ),
        "<h3>三条主要结论</h3>",
        paragraph(
            f"<i>高载。</i> 以 6 圈 100% 希尔伯特为参照。{desc(hi)} 在 12 mm 梁上{sign} {duration(abs(dt))}，耗材变化 {dm:+.2f} g。这个选择要求两种厚度的多项拉伸和弯曲指标都达到各自的参照。"
        ),
        paragraph(
            f"<i>超高载。</i> 以同一模型中无孔实心体的 95% 为工程筛选线。仅查四个主指标时，最好的最弱项达到 {pct(u['maximum'], 2)}。这条线与 PETG 分子层面的理论极限没有换算关系。"
        ),
        paragraph(
            "<i>异形件。</i> 孔、缺口和窄臂改变了壁线比例及拉力路径。按零件外形和受力方向复核同心与直线，单看规则梁的排序容易选错。"
        ),
        call(
            "结果用于试打排序。模型没有直接计算首裂载荷，也没有作者实测的破坏数据。外观档只检查封顶支撑，其余档的参照和阈值见下页。",
            True,
        ),
        small(
            "关键词　材料挤出　/　聚对苯二甲酸乙二醇酯共聚物　/　填充曲线　/　三维有限元　/　成本优化"
        ),
    )


def selection():
    items = [winners(k) for k in ("five_levels", "guarded", "resistant")]
    finalrows = items[-1]
    checks = tabledata("guard_checks")
    rows = []
    for j, n in enumerate(NAMES):
        r = finalrows[j]
        if valid(r):
            check = one(checks, protocol="resistant", level=r["level"], setting=r["setting"])
            assert int(check["passed"]) == 1
            margin = pct(float(check["minimum_ratio"]) - 1, 3) if j else "仅封顶"
            rows.append(
                [n, r["initial"], r["ruled_out"], r["cycles"], pct(r["cost_excess"], 2), margin]
            )
        else:
            rows.append([n, r["initial"], r["ruled_out"], r["cycles"], "—", "—"])
    yield page(
        "使用门槛",
        "改变抗裂要求，最省的参数会怎样变",
        source("five_levels", "guarded", "resistant"),
        paragraph(
            "先用封顶几何筛掉支撑不足的设置。外观档没有力学下限。后三个相对档用打印组合定义，只有高载参照的图案和满填要求由使用者指定。六圈墙、其他参照与超高载线均是研究设定。"
        ),
        tab(
            ["工况", "比较基线", "主分析", "跨模型", "加查张开与层向"],
            [
                [
                    n,
                    option(tag(CONTROL[j])) if j < 4 else "实心体 95%",
                    *[desc(a[j]) for a in items],
                ]
                for j, n in enumerate(NAMES)
            ],
            "compact",
            marks=(3,),
        ),
        small(
            "主分析按等效应力 Q99。跨模型版再查网格、材料和丝路方向。抗裂版增加 36 项局部指标，并给轻载加入弯曲约束。外观行第二列表示封顶参考。"
        ),
        "<h3>每档是怎样确定的</h3>",
        tab(
            ["工况", "初始候选", "补查排除", "轮次", "成本最大超额", "最小相对余量"],
            rows,
            "compact",
            marks=(3,),
        ),
        paragraph(
            "初始候选已通过两梁的必要条件。优先补查最有可能赢的点与时间、耗材的最低点，任一失败即重新选点。排除数只计实际检查过的失败者，未逐一验证其余全部候选。"
        ),
        paragraph(
            "成本最大超额越小，方案离四个单项最低成本越近。最小相对余量是最紧的力学比值减一。余量为零可能是恰好选中参照，不能作为实物安全系数。"
        ),
        call(
            "数字变化小于网格、统计量或材料批次可能造成的偏差时，可同时试打竞争方案。先确定失效位置和允许载荷，再选实际零件参数。"
        ),
        small(
            "限制项可追溯到 "
            + data("guard_checks", "各候选检验记录")
            + "，四个最低成本及取得者保存在 "
            + data("resistant", "抗裂优选表")
            + "。"
        ),
    )
    v = high_controls()
    w = one(tabledata("vs_hilbert"), setting=final())
    if w not in v:
        v.append(w)
    x, h, z, c = v[:4]
    yield page(
        "高载消融",
        "满填时，能用内部走线替代外墙吗",
        source("vs_hilbert", "probes") + "　·　" + link(WEB + "docs/v2-wall-plan.md", "单墙设计"),
        aim(
            "把 6 圈满填希尔伯特固定为 100%。先只减墙，再只换满填图案。每一项都按同一梁厚、同一方向、同一统计量配对。"
        ),
        tab(
            ["设置", "厚梁时间 / g", "薄梁时间 / g", "S 达标", "张开达标", "最弱比值"],
            [
                [
                    option(r["setting"]),
                    effort(r),
                    effort(r, "thin"),
                    r["vm_met"] + "/4",
                    r["opening_met"] + "/36",
                    pct(r["opening_min"], 2),
                ]
                for r in v
            ],
            "compact",
            marks=(1, 3),
        ),
        small(
            "S 栏为四个等效应力主指标。张开栏和最弱比值覆盖 36 个正主应力及层向比较，含两个弯曲方向和三种统计量。计数是通过条件数。"
        ),
        "<h3>将墙从六圈减到一圈</h3>",
        paragraph(
            f"只留一圈时，厚梁时间由 {effort(h).split(' /')[0]} 变为 {duration(x['beam_seconds'])}，用料变化 {float(x['beam_extra_g']):+.2f} g。36 项中有 {36 - int(x['opening_met'])} 项低于六圈版本。仅凭 100% 的设置值不足以认定一圈墙等强。"
        ),
        tab(
            ["满填组合", *AXES],
            [[option(r["setting"]), *[pct(r[k]) for k in MODES]] for r in v],
            "compact",
        ),
        small(
            "第二张表按相同几何的理想连续实心体归一化。第一张表相对六圈希尔伯特，两者的分母不同。"
        ),
        "<h3>保持六圈只换稀疏图案</h3>",
        paragraph(
            f"同心和直线在厚梁上分别比希尔伯特节省 {duration(c['beam_saved_s'])}、{duration(z['beam_saved_s'])}，耗材分别变化 {float(c['beam_extra_g']):+.2f} g、{float(z['beam_extra_g']):+.2f} g。"
        ),
        call(
            "这里仅改稀疏填充。外墙、顶面、底面和内部实心均由各自设置控制。若把它们一起改成同心，比较条件已经改变。"
        ),
    )


def between():
    line = [r for r in tabledata("intervals") if r["walls"] == "6" and r["density"] == "25"]
    assert len(line) == 20
    selected = [r for r in line if int(r["principal"])]
    yes = [tag((6, 25, r["pattern"])) for r in selected]
    series = [tag((6, 25, p)) for p in ("grid", "hilbertcurve")]
    ref = tabledata("opening_pairs")
    rows = []
    for k in (series[0], *yes, series[-1]):
        r = one(ref, setting=k)
        c = one(tabledata("pairs"), setting=k)
        rows.append(
            [
                LABELS[c["pattern"]],
                int(float(c["beam_seconds"])),
                int(float(c["thin_seconds"])),
                *[val(100 * float(r[m]), 2) for m in DIMS],
            ]
        )
    result = "、".join(LABELS[r["pattern"]] for r in selected) or "没有图案"
    text = ""
    if len(selected) == 1:
        a = selected[0]
        text = f"最紧的主拉差仅 {val(a['min_pp'], 3)} 个百分点，四个等效指标中最小的区间内余量为 {val(a['min_equivalent_pp'], 3)} 个百分点。负数表示越过边界。"
    yield page(
        "区间筛选",
        "同密度时，哪些图案处在两者之间",
        source("intervals", "interval_counts"),
        paragraph(
            "将每个候选与同墙数、同密度的网格和希尔伯特逐项对照。两端大小关系可以随方向翻转，每项都取较小与较大者为开区间端点。等于端点时不计入。"
        ),
        chart("between_w6"),
        "<h3>举例　6 圈墙、25% 填充</h3>",
        tab(
            ["稀疏图案", "厚 s", "薄 s", "厚拉", "厚顶", "厚底", "薄拉", "薄顶", "薄底"],
            rows,
            "compact",
            marks=range(1, len(rows) - 1),
        ),
        small(
            "两列时间为切片秒数，其余为主拉 P 的百分数。顶、底表示该面受拉。表内列出两个参照与满足时间及六项主拉条件的中间点。"
        ),
        call(f"在两种厚度、同一密度下，满足上述区间条件的结果为{result}。{text}"),
    )
    counts = [r for r in tabledata("interval_counts") if r["walls"] == "0"]
    assert len(counts) == 20 and all(int(r["pairs"]) == 792 for r in counts)
    fields = ("time_both", "principal", "combined", "tail36", "principal_room", "supported")
    yield page(
        "区间筛选",
        "把墙数改为 1 至 8 圈后还成立吗",
        source("interval_counts") + "　·　" + link(WEB + "src/bracket_v2.py", "区间算法"),
        paragraph(
            "每个图案共 8 × 99 = 792 个墙数和密度组合。数值表示同时落在区间内的组合数。100% 时网格不在可选集内。下表按满足时间及主拉条件的次数排序。"
        ),
        tab(
            ["图案", "时间", "主拉", "加等效", "尾部", "留余量", "加封顶"],
            [[LABELS[r["pattern"]], *[r[k] for k in fields]] for r in counts],
            "compact",
            marks=(0,),
        ),
        small(
            "“时间”只要求两梁用时都在区间内。后续列都含这一要求。“主拉”另加六个 P。“加等效”同时加四个 S。“尾部”将张开和层向的 36 项全部纳入。"
        ),
        paragraph(
            "“留余量”要求每项时间到两端至少差 30 秒，每个 P 到两端至少差 1 个百分点。“加封顶”要求主拉成立且三个图案在两梁上均通过封顶。两列独立施加。"
        ),
        call(
            "这里的计数描述这一张网格。密度每改 1 个百分点，外壳附近就可能增减一条走线。相邻条件强相关，不能将次数除以 792 当作下一次打印成功的概率。"
        ),
    )


def figures():
    for cut, label, desc0, cap in [
        (
            "",
            "12 mm",
            "拉伸与两个弯曲方向",
            "同一图案内，曲线局部下降提示走线布局或局部应力发生改变。成本最省的点可能位于曲线中段。",
        ),
        (
            "_thin",
            "6 mm",
            "减薄一半后的拉伸和弯曲",
            "顶底层总计 2 mm，名义厚度占比由六分之一升至三分之一。每个切片都重新求解，没有把厚梁结果按厚度比例缩放。",
        ),
    ]:
        yield page(
            "密度响应",
            label + " 厚梁的" + desc0,
            source("opening_pairs", "points"),
            chart("p_curves" + cut),
            small(
                "每个小图只连接同一图案的结果。横轴为名义密度。纵轴 P 以同厚度实心体为 100%。每一点来自实际切片对应的数值求解。"
            ),
            call(cap),
        )
    yield page(
        "承载与工时",
        "增加打印时间能换来多少承载",
        source("points", "opening_pairs"),
        chart("p_time_tension", small=True),
        chart("p_time_top", small=True),
        small("同一批切片，横轴相同。拉伸和顶面受拉时的排序不同。底面受拉散点可在交互图集中切换。"),
    )
    eq = [r for r in tabledata("equal_response") if r["time_beam"] == "beam" and r["walls"] == "0"]
    assert len(eq) == 22
    freq = Counter(r["source"] for r in eq)
    yield page(
        "相同目标",
        "先固定拉伸指标，再比较时间和耗材",
        source("equal_response", "opening_matches"),
        chart("p_matched", small=True),
        chart("equal_beam_w0", small=True),
        small(
            f"上图取 6 圈离散点。下图可换墙数，寻找恰好穿过同一目标的折线。22 种图案中 {len(eq) - freq['no_crossing']} 种有交点，其中 {freq['observed']} 种选中的最快交点恰为整数切片点。"
        ),
    )
    acc = tabledata("opening_pairs")
    flags = {r["setting"]: int(r["roof_ok"]) for r in tabledata("pairs")}
    potential = [r for r in acc if float(r["ratio_high"]) >= 1 - 1e-12 and flags[r["setting"]]]
    assert potential
    n = len({r["setting"].split("-", 2)[-1] for r in potential})
    yield page(
        "相同目标",
        "六类受力都要达到指定的满填参照",
        source("opening_matches", "guard_checks"),
        paragraph(
            f"把两梁拉伸、顶面和底面受拉的每项局部指标都与 6 圈满填希尔伯特比较。以 36 项之中最小的比值作为合格线的判断依据。两梁封顶合格后，{len(potential):,} 个组合达到该条件，涉及 {n} 种图案。"
        ),
        chart("p_high_any"),
        paragraph(
            "图内每种图案只显示一个 12 mm 梁最快的离散切片点。相同工时时选用料较少者。这些点可帮助识别接近目标的密度区间。"
        ),
        call(
            "图中通过 36 项只能说明通过这一组检查。第一张表还要求跨模型和宽面封顶均合格，并同时优化厚梁和薄梁的四项成本。"
        ),
    )


def gradients():
    matrix = tabledata("wall_density")
    lines = []
    for h, sh in ((12, "beam"), (6, "thin")):
        for w0, d0, w1, d1 in (
            (2, 10, 6, 10),
            (2, 25, 6, 25),
            (2, 50, 6, 50),
            (2, 90, 6, 90),
            (2, 15, 2, 30),
            (6, 15, 6, 30),
        ):
            sample = [
                r
                for r in matrix
                if (r["shape"], *map(int, (r["w0"], r["d0"], r["w1"], r["d1"])))
                == (sh, w0, d0, w1, d1)
            ]
            assert len(sample) == 22
            change = f"{w0} → {w1} 圈，{d0}%" if d0 == d1 else f"{w0} 圈，{d0} → {d1}%"
            stats = []
            for field in ("delta_seconds", "delta_grams", "delta_a_pp", "delta_b_pp"):
                v = median(float(r[field]) for r in sample)
                stats.append(f"{v:+.2f}" if field != "delta_seconds" else f"{v:+.1f}")
            lines.append([str(h), change, *stats])
    rr = tabledata("reversals")
    metrics = ("beam_x", "beam_top", "thin_x", "thin_top")
    freq = []
    for m in metrics:
        selected = [r for r in rr if r["metric"] == m]
        freq.append(sum(int(r["declines_over"]) for r in selected))
        comparisons = sum(int(r["pairs"]) for r in selected)
        assert comparisons == 17472 - 8 * 22
    yield page(
        "墙数与密度",
        "加墙和提高密度，各自改变了什么",
        source("wall_density", "reversals"),
        paragraph(
            "每一次比较都固定梁厚和图案。分别让墙数或密度变化。按图案先作差，再取 22 个差值的中位数。时间、质量和承载差各自取中位数，不对应某个具体图案。"
        ),
        tab(
            ["厚 mm", "变化", "时间差 s", "质量差 g", "拉伸 S 差", "弯曲 S 差"],
            lines,
            "compact",
            marks=(1, 7),
        ),
        small(
            "S 差为百分点，正号表示后一个组合的相应量较大。两列成本显示改动所付的代价。没有强制两种改法消耗同样多的材料。"
        ),
        "<h3>密度提高 1 个百分点后的局部下降</h3>",
        paragraph(
            f"每一受力项有 {comparisons:,} 对相邻切片。包括封顶筛查未通过的采样点。厚梁拉伸和顶面受拉的 P 下降超过 0.5 个百分点，分别出现 {freq[0]:,}、{freq[1]:,} 次。薄梁相应为 {freq[2]:,}、{freq[3]:,} 次。"
        ),
        call(
            "曲线局部变化可能来自分配走线、封顶层和网格离散。单点降低不证明提高密度会削弱实物。相邻参数下都接近目标的方案更值得安排复试。"
        ),
    )
    role = load(SRC / "roles.csv")

    def share(m, k):
        return pct(one(role, case="beam_w6_d100_hilbertcurve_r1", mode=m, role="infill")[k])

    yield page(
        "材料分工",
        "哪部分在承担拉力和弯矩",
        link(WEB + "data/v2/roles.csv", "分区数值")
        + "　·　"
        + link(WEB + "src/roles_run.py", "分区求解"),
        chart("energy"),
        paragraph(
            f"对 12 mm 厚梁，6 圈满填希尔伯特的内芯占中央模型材料量的 {share('x', 'material_share')}。拉伸时贡献 {share('x', 'energy_share')} 的弹性能，弯曲时贡献 {share('top', 'energy_share')}。"
        ),
        paragraph(
            "线性弹性下，区域的弹性能份额对应总刚度对该区弹性模量相对小扰动的一阶敏感度。某区用料多，承担总能量也可能更多。这与单位材料的抗裂强度是不同的量。"
        ),
        call(
            "不能从总弹性能推导出希尔伯特内芯比外墙强。弯曲时外层离中性轴较远，窄肋也可能已经由墙填满。先在切片预览中只显示稀疏填充，确认裂纹风险区确实有可换的内部走线。"
        ),
    )
    yield page(
        "局部场",
        "墙和内芯交界处的应力分布",
        link(WEB + "data/v2/fields.csv", "截面采样")
        + "　·　"
        + link(WEB + "src/maps_v2.py", "作图脚本"),
        chart("field", small=True),
        chart("field25", small=True),
        small(
            "每幅图内部使用统一尺度。上下两幅的图例范围不同。两图按相同轴力归一化，亮点给出检查位置，无法由此判定首裂的实际起点。"
        ),
    )


def ceilings():
    cs = tabledata("ceilings")
    items = [
        one(cs, wall_filter=0, scope=k, at_max=1)
        for k in ("vm4", "positive6", "opening36", "post_and_opening")
    ]
    st = [(1, "一圈"), (3, "三圈"), (6, "六圈"), (8, "八圈"), (0, "不限")]
    cells = []
    for w, wall in st:
        r = [one(cs, wall_filter=w, scope=x["scope"], at_max=1) for x in items]
        cells.append([wall, *[pct(a["maximum"], 2) for a in r], option(r[3]["setting"])])
    room = tabledata("margins")
    table = []
    for m in (0, 0.001, 0.005, 0.01, 0.02, 0.05, 0.1):
        c = [one(room, margin=str(float(m)), level=x) for x in LEVELS[1:]]
        table.append([pct(m), *[r["eligible"] for r in c], option(c[2].get("setting"))])
    yield page(
        "理想上限",
        "超高载距离连续实心体还有多远",
        source("ceilings", "margins"),
        aim(
            "对每个方案先取全部指定指标中的最低值，再在可用方案中寻找最高的最低值。只做两梁封顶筛查，未加宽面和额外求解，得到后续严格条件的上界。"
        ),
        tab(
            ["墙圈数", "四项 S", "六项 P", "张开 36 项", "合并 60 项", "合并最高点"],
            cells,
            "compact",
            marks=(4,),
        ),
        small(
            "合并为六个后处理定义 × 四种厚度和载荷组合，再加 36 项张开与层向条件。定义间有重叠。合并列的最优工艺未必也是单独各列的最优工艺。"
        ),
        paragraph(
            f"仅查四项 S，最高点为 {option(items[0]['setting'])}。合并全部初筛定义后，上界为 {pct(items[3]['maximum'], 2)}。下表将各档每个指标的相对门槛共同提高。"
        ),
        tab(
            ["额外余量", "轻载", "一般", "高载", "超高", "高载最低超额点"],
            table,
            "compact",
            marks=(0,),
        ),
        small(
            "表中数字为仅在两梁上满足上述六十个条件的组合数。此处的成本优选没有经宽面封顶及全部材料扰动复查。不同用途分别立标，不假定三套参照的每一个分量都依次递增。"
        ),
        call(
            "材料数据表给出特定打印试样的实验结果。连续实心的 95% 也是人为设置的对照。要讨论接近材料上限，需要同一批次、同一含水状态的致密参考试样以及打印件在各方向的起裂试验。",
            True,
        ),
    )
    z = tabledata("locked_sensitivity")
    out = []
    for level, n in zip(LEVELS, NAMES):
        a = []
        for c in ("default", "coupled"):
            row = one(z, scope="locked", level=level, configuration=c)
            a += [
                row["eligible"],
                option(row.get("setting")),
                effort(row) if int(row["eligible"]) else "—",
            ]
        out.append([n, *a])
    yield page(
        "专用参数",
        "改变一个密度滑块，内芯一定会变吗",
        source("locked_sensitivity", "locked_points", "shape_response"),
        paragraph(
            "Locked Zag 另有表皮和骨架两个密度参数。除默认处理外，再做了 1,584 个切片，把两个专用参数和名义稀疏密度同时调到相同数值。其他图案保持原设置。"
        ),
        tab(
            ["工况", "默认数", "默认最佳", "厚梁时间 / g", "同步数", "同步最佳", "厚梁时间 / g"],
            out,
            "compact",
        ),
        small(
            "只在 Locked Zag 内比较。计数为按原始等效应力主模型并检查两梁封顶后可用的墙数和密度组合数。不同组合也可能产生相同内部走线。该独立消融未重跑全部跨模型筛选。"
        ),
        "<h3>怎么复查图案与软件版本</h3>",
        paragraph(
            "先记录工艺预设、喷嘴、材料、流量和机器版本。比较稀疏填充时保持内外墙、顶底层、内部实心和顶部图案不变。将填充改为 100% 后再次检查软件有没有要求换图案。"
        ),
        paragraph(
            "从切片回读实际的工艺字段，并在同一层检查线型、克重和走线方向。用户界面的百分数可能受到专有参数、窄区处理及实心回填影响。确认比较的是同一个区域后再使用曲线。"
        ),
        call(
            "本报告把每一种可用设置保留在选择集合里。走线相同的设置并非独立重复。估时和力学曲线没有因此得到更小的实验误差。"
        ),
    )


def numerical():
    rows = load(SRC / "variants.csv")

    def mesh(sh, p, model):
        return one(rows, shape=sh, walls=6, density=100, pattern=p, variant=model)

    vc = ("xy06", "primary", "xy03", "xy02")
    data0 = []
    for sh, h in (("beam", 12), ("thin", 6)):
        for p in ("hilbertcurve", "zig-zag", "concentric"):
            nums = [float(mesh(sh, p, v)["a_q99"]) for v in vc]
            data0.append(
                [
                    str(h),
                    LABELS[p],
                    *[pct(x, 2) for x in nums],
                    f"{100 * (nums[-1] - nums[1]):+.2f}",
                ]
            )
    compare = tabledata("cpu_comparison")
    errors = [max(float(r[k + "_max_rel"]) for r in compare) for k in ("K", "Q", "open")]
    yield page(
        "数值核验",
        "求解器一致，网格误差仍然重要",
        source("cpu_comparison")
        + "　·　"
        + link(WEB + "data/v2/variants.csv", "逐项扰动")
        + "　·　"
        + link(WEB + "data/v2/solver_check.csv", "单元对照"),
        aim("同一份输入能否算出相同答案，与粗网格能否代表真实挤出丝，是两项不同的检查。"),
        "<h3>收紧网格后的变化</h3>",
        tab(
            ["厚 mm", "6 圈满填", "0.6 mm", "0.4 mm", "0.3 mm", "0.2 mm", "最细 − 主"],
            data0,
            "compact",
            marks=(0,),
        ),
        small(
            "表中是 S 的轴向分量，最后一列为百分点。层高方向保持 0.2 mm。改变面内网格后重新栅格化同一组打印路径，并重建各自的无孔基准。"
        ),
        paragraph(
            "这里的网格同时承担几何重建和有限元离散。减小网格会改变缝隙与相邻丝的连接状态，局部恢复应力也会随之改变。因此不作收敛外推，不把任一分辨率的值折算成保证载荷。"
        ),
        "<h3>独立计算对照</h3>",
        paragraph(
            f"主矩阵由 GPU 求解三维实体。内迭代用单精度，重启和验收用双精度。以小网格对比 SciPy 显式装配和 CalculiX 2.23。再抽取 {len(compare)} 个完整尺寸算例，以 CPU 单独实现的矩阵运算复算。相对误差取 |CPU/GPU − 1|。"
        ),
        tab(
            ["复核量", "广义刚度", "等效与主拉分位数", "张开与层向统计量"],
            [["最大相对差", *[f"{a:.3g}" for a in errors]]],
            "compact",
        ),
        call(
            "后处理、边界和材料设定中仍可能存在共同错误。复核只说明数值实现相容。网格差异明显大于求解误差时，应优先做几何和首裂试验。",
            True,
        ),
    )
    probes = tabledata("probes")
    pool = list(
        dict.fromkeys([ONE, H, Z, C, *[r["setting"] for r in winners("resistant") if valid(r)]])
    )
    grid = []
    for k in pool:
        r = one(probes, setting=k)
        grid.append(
            [
                option(k),
                *[pct(r[s + "_" + a + "_P_over_H"], 1) for s in ("beam", "thin") for a in "XYZ"],
            ]
        )
    yield page(
        "方向检查",
        "同一段走线沿三个方向拉伸",
        source("probes") + "　·　" + link(WEB + "src/probes.py", "边界定义"),
        paragraph(
            "保留打印方向不变，在相同的 48 × 24 mm 中段上把载荷轴从 X 依次换成 Y 和 Z。每次都取相应端面施加均匀拉伸位移，并以同载荷方向和同厚度的 6 圈满填希尔伯特为 100%。"
        ),
        tab(["设置", "厚 X", "厚 Y", "厚 Z", "薄 X", "薄 Y", "薄 Z"], grid, "compact", marks=(1,)),
        small(
            "指标为正主应力 Q99 的 P 比值。X 为长度方向，Y 为宽度方向，Z 穿过打印层。此处端面施加的是直接拉伸探针，边界与主试验消去耦合后的广义轴力有所区别。"
        ),
        "<h3>方向的两种含义</h3>",
        paragraph(
            "改变受力轴能检验几何路径的方向性。另一个问题是熔丝和焊缝本身的性能差异。单纯轮换边界没有建模层间界面裂纹，因此 Z 列仅用于同方向的相对比较。"
        ),
        paragraph(
            "为检查材料取向，另在两梁的拉伸与弯曲上按切片线段方向建立四阶取向矩，用沿丝方向弹性增量和横向强度折减重算。方向参数来自文献量级，缺少同批材料标定。"
        ),
        call(
            "把试样竖起来打印将改变所有内部路径和层间接缝，不等于把本表的 X、Y、Z 三列交换。存在层间剥离时，应先复核摆放方向、接头和局部厚度。"
        ),
    )
    slit = tabledata("slit_vs_h_summary")
    rows = []
    for k in dict.fromkeys([ONE, Z, C, final()]):
        for step in (0.4, 0.2):
            g = [r for r in slit if r["setting"] == k and float(r["xy_mm"]) == step]
            if not g:
                continue

            def cell(n):
                r = one(g, area=n)
                return [
                    r["met"] + "/" + r["comparable"],
                    pct(r["min_ratio"], 2) if int(r["comparable"]) else "—",
                ]

            rows.append([option(k), step, *cell("gross"), *cell("product")])
    yield page(
        "已有缺陷",
        "已有短裂口时，排序还能保留吗",
        source("slit_vs_h_summary", "slit_vs_h")
        + "　·　"
        + link(WEB + "docs/v2-opening-plan.md", "裂口假设"),
        paragraph(
            "在梁中部预置贯穿裂纹前缘的理想切口。四个表面分别切入 0.8、1.6、3.2 mm。计算两段增量。两侧只查轴向载荷，顶底面再加对应的受拉弯曲。每一厚度 12 个区间，合计 24 个。"
        ),
        '<div class="eq">G / F² ≈ Δ(1/K) / (2 B Δa)　　Fᶜ / Fᵣᵉᶠ = √[(Gᵣᵉᶠ / G) × η]</div>',
        paragraph(
            "K 是广义刚度，B 是名义裂纹前缘长度。在相同广义力 F 下比较能量释放率 G。按同一材料韧性算时 η 取 1。另以裂缝两侧材料量乘积估计有效连接面积，按该面积的相对比例修正 η。"
        ),
        tab(
            ["对照 6 圈满填希尔伯特", "网格 mm", "名义达标", "最小比", "面积达标", "最小比"],
            rows,
            "compact",
        ),
        small(
            "分母是与同网格参照均有明确张开且驱动力可解析的有效配对数。出现闭合、潜在接触或负驱动力时保留异常标记，不当作抗裂优势。面积上下界另见逐项表。"
        ),
        call(
            "这是预置裂纹继续扩展的线弹性驱动力比较。没有接触、塑性、疲劳、断裂能标定或真实熔合缺陷。不得据此预言完整零件的第一条裂纹会在几牛时出现。",
            True,
        ),
    )


def shapes():
    from coupon_summary import NAMES as modes

    items = tabledata("shape_transfer")
    assert len(items) == 78
    for h in (6, 12):
        rows = [r for r in items if int(r["height"]) == h]
        assert len(rows) == 39
        q = []
        for k, n in TITLES.items():
            xs = [r for r in rows if r["geometry"] == k]
            count = sum(float(r["p99_c_over_line"]) > 1 for r in xs)
            q.append(
                [
                    n,
                    f"{count}/{len(xs)}",
                    span(xs, "p99_c_over_line"),
                    span(xs, "p99_c_over_h"),
                    span(xs, "ptail_c_over_line"),
                ]
            )
        yield page(
            "形状迁移",
            f"{h} mm 异形件里，同心和直线谁更占优",
            source("shape_transfer", "coupons")
            + "　·　"
            + link(WEB + "docs/v2-shapes-plan.md", "建模约定"),
            chart("shape_" + str(h)),
            tab(
                ["位置", "主拉胜线", "主拉比直线", "主拉比希尔伯特", "局部高值比直线"], q, "compact"
            ),
            small(
                "固定 6 圈墙和 100% 稀疏填充。每行合并该形状各受力方向的主网格、细网格与走线取向模型。主拉为正最大主应力 Q99，局部高值为最高 1 mm³ 加权平均。比值高于 100% 表示同心较高。"
            ),
            call(
                "孔缘有独立的环形轮廓。缩颈改变了最窄截面的墙占比。偏心开槽还改变了载荷传递方向。表中每次只用相同外形、相同边界配对。"
                if h == 6
                else "直角臂固定上端短边，右端依次做平面内张开、合拢和两个出平面方向的位移。实际螺钉、轴承和接触面的约束要按零件重新建模。"
            ),
        )

    def describe(r):
        return f"{r['height']} mm {TITLES[r['geometry']]} · {modes[r['mode']]}"

    def score(r):
        return float(r["p99_c_over_line"])

    p = [r for r in items if r["variant"] == "regular"]
    good = max(p, key=score)
    bad = min(p, key=score)
    counts = [
        sum(float(r[k]) > 1 for r in items)
        for k in (
            "p99_c_over_line",
            "p999_c_over_line",
            "ptail_c_over_line",
            "z99_c_over_line",
            "p99_c_over_h",
        )
    ]
    cases = tabledata("coupons")
    ids = [r for r in cases if r["variant"] == "regular" and r["setting"] == C]
    group = []
    for r in sorted(ids, key=lambda a: (int(a["height"]), a["geometry"])):
        if group and group[-1][0:2] == [r["height"], TITLES[r["geometry"]]]:
            continue
        others = [
            one(
                cases,
                variant="regular",
                height=r["height"],
                geometry=r["geometry"],
                setting=k,
                mode=r["mode"],
            )
            for k in (Z, H)
        ]
        group.append(
            [
                r["height"],
                TITLES[r["geometry"]],
                *[duration(a["seconds"]) + " / " + val(a["grams"], 2) for a in [r, *others]],
            ]
        )
    assert len(group) == 8
    yield page(
        "形状迁移",
        "同心的优势随形状和载荷改变",
        source("coupons", "shape_transfer"),
        paragraph(
            "主网格中，同心相对直线的 P 比值最小出现在 "
            + describe(bad)
            + f"（{pct(score(bad), 2)}），最大出现在 "
            + describe(good)
            + f"（{pct(score(good), 2)}）。下面是对应切片的整件估时与耗材。"
        ),
        tab(
            ["厚 mm", "形状", "同心　时长 / g", "直线　时长 / g", "希尔伯特　时长 / g"],
            group,
            "compact",
        ),
        small(
            "圆孔 Ø10 mm，平滑缩颈最窄 12 mm。单边槽宽 12、深 10、根部 R2 mm。直角臂外廓 36 × 36 mm、臂宽 14 mm，内角 R3。前三类保留原梁两端导向约束。"
        ),
        "<h3>改变统计量后，有多少次同心较高</h3>",
        tab(
            ["参照", "主拉 Q99", "主拉 Q99.9", "最高 1 mm³", "层向 Q99"],
            [
                ["直线", *[str(i) + "/78" for i in counts[:4]]],
                [
                    "希尔伯特",
                    str(counts[4]) + "/78",
                    *[
                        str(sum(float(r[k + "_c_over_h"]) > 1 for r in items)) + "/78"
                        for k in ("p999", "ptail", "z99")
                    ],
                ],
            ],
            "compact",
        ),
        paragraph(
            "包括 26 个几何与方向组合，各做 3 种模型。78 个数值相关，不构成对总体零件的胜率估计。没有强制同质量或同工时。"
        ),
        call(
            "异形件先定位窄颈、孔边和筋根，再看最薄截面有多少稀疏线。若截面已被墙和实心层填满，单换图案很难直接增强该处。几何过渡和缺口变形的独立观测见 "
            + paper(15)
            + "、"
            + paper(16)
            + "。"
        ),
    )


def protocol():
    trial = tabledata("trial_costs")
    grid = []
    for s, n in (("pilot9", "九件先导"), ("confirmation", "联合检验示例")):
        r = one(trial, stage=s)
        grid.append([n, r["count"], duration(r["seconds"]), val(r["grams"], 2)])
    power = tabledata("power")
    mt = []
    for n in (10, 20, 25, 30, 40):
        p = one(power, n_pairs_per_stratum=n, assumed_clear_win="0.8")
        mt.append(
            [
                n,
                p["required_wins"],
                p["pieces_all"],
                pct(p["alpha_one_sided"], 2),
                pct(p["individual"], 2),
                pct(p["all_six_lower"], 2),
            ]
        )
    yield page(
        "实物验证计划",
        "怎样实测第一条可见裂纹",
        link(WEB + "docs/v2-trial.md", "试验细则") + "　·　" + source("trial_costs", "power"),
        aim("下列是未来试验设计。全部记录表为空白。作者尚未运行这些实体试验。"),
        tab(["阶段", "件数", "逐件估时总和", "逐件耗材合计 g"], grid, "compact"),
        paragraph(
            "先用 6 mm 厚梁，底面受拉。6 圈满填希尔伯特、1 圈满填希尔伯特、6 圈满填同心各 3 件。按随机顺序单件打印。检查尺寸、含水、批次、质量、载荷和视频时间能否对齐。"
        ),
        "<h3>观测首裂，单独记录白化与极限力</h3>",
        paragraph(
            "用四点弯曲或轴向加载，固定取景、照明和标尺。预设表面可辨的连续开口长度至少 0.5 mm，经连续两帧确认后取首帧。以最后无裂和首次开裂时的累计最大力记录区间。内部微裂纹仍可能更早出现。"
        ),
        paragraph(
            "正式比较候选与参照。候选区间下限严格大于参照上限才算明确胜出。两件都到停机仍未裂、区间交叠或试验无效均不计胜出。每一对保留在分母中，按计划分层复核。"
        ),
        tab(
            ["每层别对数", "至少胜出", "总件数", "单层别误拒", "单层别功效", "六层联合下界"],
            mt,
            "compact",
            marks=(3,),
        ),
        small(
            "两厚度各做拉伸及两个弯曲方向，共六层别。单侧精确二项检验，零假设为明确胜出概率不超过 0.5。功效示例假定该概率为 0.80，联合声明需六层别分别通过。"
        ),
        call(
            "九件只用来检查流程。即使三对全胜，单侧 p 值仍为 0.125。大样本一行用于展示预算，未建议直接下单。白化和渐进裂纹的区别可参考 "
            + paper(14)
            + "。"
        ),
    )
    yield page(
        "讨论与边界",
        "拿到一个新零件，先看最容易开裂的截面",
        link(WEB + "docs/v2-data.md", "数据字典")
        + "　·　"
        + link(WEB + "docs/v2-reproduce.md", "复现步骤"),
        "<h3>一　定位受力路径</h3>",
        paragraph(
            "先画出外力从哪里进入、经过哪些孔座或薄颈、在哪里被固定。外观试装通常先查顶面和装配。需要抗裂时，先检查最大弯矩处、穿层拉开处与孔缘。载荷不同，候选的排序也会变。"
        ),
        "<h3>二　在实际切片中识别可改变的部分</h3>",
        paragraph(
            "在最窄路径逐层切换外墙、内墙、内部实心和稀疏填充。若稀疏走线很少，优先比较墙圈数和成形方向。若稀疏区域足够宽，先从同心和直线开始，按实际时间和重量增加第三个图案。"
        ),
        "<h3>三　对照成本和失效模式</h3>",
        paragraph(
            "同一外力下更结实的重件，在相同加速度下也承受更大的自身惯性。打印时间和材料恰好相同也不意味着局部应变相同。运动件应同时复核附属质量、安装方式、角速度和启停条件。"
        ),
        "<h3>研究结论的适用范围</h3>",
        """<ul><li>这里的价格代理为切片估时和克重。没有计入失败率、干燥、换料、装拆及多件同盘的调度。</li>
        <li>模型使用静态线弹性近似。没有标定焊缝缺陷、温度史、残余应力、拉压不对称、屈服、大变形、蠕变或疲劳。</li>
        <li>挤出带重建保留走线方向和相对材料量。体素平均可能将互不接触的丝路误作粘接，也可能削弱真实熔合。</li>
        <li>打印批次和换机效应没有从本机实物抽样。公开数据的检验反映跨研究迁移风险，不是本机首裂校准。</li></ul>""",
        call(
            "最有价值的下一步是用同一卷 PETG、实测载荷和断口照片，验证候选在真实受力下是否延迟首裂。只有在材料、受力、制造条件均可追溯时，才适合进一步给出允许载荷。",
            True,
        ),
    )


def manuscript():
    pages = [
        *title(),
        *selection(),
        *background(),
        *methods(),
        *between(),
        *figures(),
        *gradients(),
        *ceilings(),
        *numerical(),
        *shapes(),
        *external(),
        *protocol(),
        *refs(),
    ]
    assert len({p[1] for p in pages}) == len(pages)
    return pages
