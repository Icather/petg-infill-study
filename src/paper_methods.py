"""Methods, published comparisons and citations. No mechanical results hard-coded here."""

from figures_v2 import tensile
from paper_v2 import (
    CONFIG,
    GH,
    LABELS,
    PAPERS,
    TDS,
    WEB,
    aim,
    call,
    chart,
    data,
    link,
    one,
    page,
    paper,
    paragraph,
    small,
    tab,
    tabledata,
    val,
)


def scheme():
    return """<figure><div class="chart"><svg viewBox="0 0 680 192" xmlns="http://www.w3.org/2000/svg">
<title>完整打印件、中央建模段和应力统计区</title>
<rect width="680" height="192" fill="#f9fbfc"/>
<g fill="#143844" font-family="Microsoft YaHei, sans-serif" font-size="13">
<text x="20" y="26" font-weight="bold">整件估时和用料　160 × 24 mm，厚 6 或 12 mm</text>
<rect x="20" y="48" width="640" height="76.8" fill="#e4edf1" stroke="#7394a2"/>
<rect x="244" y="48" width="192" height="76.8" fill="#a5c9d6" stroke="#225b76"/>
<rect x="276" y="48" width="128" height="76.8" fill="#006f66"/>
<g stroke="#30667f" stroke-width="1.2"><path d="M244 39V140 M436 39V140 M244 134H436"/>
<path d="M276 42V170 M404 42V170 M276 163H404" stroke-dasharray="2,3"/></g>
<text x="340" y="85" fill="white" text-anchor="middle" font-weight="bold">应力统计区</text>
<text x="340" y="104" fill="white" text-anchor="middle">32 mm</text>
<text x="244" y="152" fill="#225b76" text-anchor="end">位移加载端　</text>
<text x="436" y="152" fill="#225b76">　位移加载端</text>
<text x="340" y="150" fill="#225b76" text-anchor="middle">建模 48 mm</text>
<text x="88" y="92" fill="#526d79">保留切片成本</text>
<text x="498" y="92" fill="#526d79">保留切片成本</text>
<text x="20" y="179" fill="#526d79" font-size="11">沿梁长按比例示意。蓝色端区各 8 mm，参与求解，不直接计入应力分位数。</text>
</g></svg></div></figure>"""


def methods():
    yield page(
        "研究设计",
        "从完整打印路径取样，保留整件成本",
        link(WEB + "docs/v2-model.md", "模型与主分析计划")
        + "　·　"
        + link(WEB + "docs/v2-integer.md", "整数密度扩展"),
        aim(
            "怎样在达到同一用途门槛时，同时降低打印时间和耗材？以工艺组合为决策单位，用两种厚度检验结果对外壳占比的敏感程度。"
        ),
        scheme(),
        tab(
            ["控制项", "本次主试验"],
            [
                ("机器与材料", "Bambu Studio 02.09.02.65，A1，0.4 mm 喷嘴，PETG Basic。"),
                (
                    "路径参数",
                    "层高 0.20 mm，外墙 0.42 mm，内墙与稀疏线宽 0.45 mm。经典墙生成器，顶底各 5 层，内部实心为直线。",
                ),
                (
                    "热与流量",
                    "喷嘴 245 °C，流量比 0.94，最大体积速度 13 mm³/s。稀疏名义速度 150 mm/s，实际受加速、冷却和流量限制。",
                ),
                (
                    "变化量",
                    "1 至 8 圈墙。22 种图案各做 1% 至 99% 的整数密度。100% 只保留实际通过检查的 6 种图案。填充角设为 45°，实际走线由图案决定。",
                ),
                (
                    "独立控制",
                    "两厚度同墙 0% 空壳，等厚开口与封闭方板，三种额外封顶宽面，四种异形试件，Locked Zag 专门设置。",
                ),
            ],
            "narrative",
        ),
        "<h3>哪些设置能切片</h3>",
        paragraph(
            "每种厚度有 8 × (22 × 99 + 6) = 17,472 组。直线、直线排列、同心、希尔伯特曲线、阿基米德螺旋和八角螺旋允许满填。其他 256 个请求各复核两次，均未当作可选样本。两梁一起检查，提取的挤出路径只有 16,488 种不同组合，中央网格只有 16,434 种。重复设置不增加独立样本量。"
        ),
        call(
            "1% 至 99% 的密度是设置值。成品的用料还取决于外墙、封顶、缝隙填充、走线裁剪以及图案专有参数。两组都标 30%，实际质量可以不同。"
        ),
        small(
            "拓竹图案代码及版本约束见 "
            + link(CONFIG + "#L3979-L4005", "选项表")
            + "、"
            + link(CONFIG + "#L11193-L11198", "满填校验")
            + "。直接导出与常规导出核对见 "
            + link(WEB + "docs/v2-transport.md", "切片复核")
            + "，相同路径的统计见 "
            + link(WEB + "docs/v2-identity.md", "重复项分组")
            + "。"
        ),
    )
    yield page(
        "有限元模型",
        "从挤出体积到相对承载",
        link(WEB + "src/voxelize.py", "体素化")
        + "　·　"
        + link(WEB + "src/hex8.py", "单元与边界")
        + "　·　"
        + link(WEB + "src/criterion.py", "应力恢复"),
        "<h3>1　保留材料分布</h3>",
        paragraph(
            f"借鉴按路径建模的思路 {paper(9)}。以 G-code 中每条挤出指令的正丝长乘以 1.75 mm 丝材截面积，换为层高 0.20 mm 的等体积矩形带。用多边形相交分配到 0.4 × 0.4 × 0.2 mm 网格，保留重叠量，量化步长为 1/16000。"
        ),
        paragraph(
            "单元相对材料量 ρ 截断至 [0, 1]。用 10⁻⁵ + (1−10⁻⁵)ρ 缩放单位弹性模量，避免空区奇异。泊松比取 0.38，取值先例见 "
            + paper(10)
            + "、"
            + paper(11)
            + "。采用三线性八节点实体和 2 × 2 × 2 高斯积分。6、12 mm 试段分别有 216,000 与 432,000 个单元。"
        ),
        "<h3>2　分别加载，并消除轴向与弯曲耦合</h3>",
        paragraph(
            "段中心为原点。x 沿梁，z 沿厚度。两端分别施加下列单位伸长和单位表面弯曲应变的位移基，侧面自由。L 是段长，H 是厚度。"
        ),
        '<div class="eq">uₐ = (x, −νy, −νz) <br> uᵦ = (2xz/H, −2νyz/H, [ν(y²−z²)−x²+L²/4]/H)</div>',
        paragraph(
            "以反力作功得到两阶广义刚度矩阵。取对称部分，再按矩阵的非对角项线性叠加位移解，消去另一种广义力，得到有效刚度 K。单位应变只是求解基，模型没有让真实 PETG 发生 100% 弹性伸长。"
        ),
        "<h3>3　用相同局部应力门槛比较广义载荷</h3>",
        '<div class="eq">R = (K / K₀) × (Q₀ / Q)</div>',
        paragraph(
            "下标 0 表示同几何、同边界、同网格的连续实心基准。Q 按单元材料体积加权，在中央 32 mm 以未折减材料模量从应变恢复。取 von Mises 等效应力 Q99 时记作 S，取正最大主应力 Q99 时记作 P。"
        ),
        call(
            "R 是无量纲筛选指标。同一位移下，刚度和局部应力可能同时变化。只看刚度，或只看最亮的应力像素，都不能替代两者的联合比较。局部应力重分布也可能使 R 超过 1。",
            True,
        ),
    )
    yield page(
        "起裂与选优",
        "一个候选要通过哪些检查",
        link(WEB + "docs/v2-robust-plan.md", "跨模型设计")
        + "　·　"
        + link(WEB + "docs/v2-opening-plan.md", "张开和预裂纹设计")
        + "　·　"
        + data("guard_checks"),
        aim(
            "问题从节约耗材扩展到不易开裂。最初的等效应力分析、后来加做的模型扰动以及首裂筛选分别保留。补充分析属于探索性研究。"
        ),
        "<h3>完整件的 36 个张开与层向比较</h3>",
        paragraph(
            "两种厚度 × 拉伸、顶面受拉、底面受拉 × 两个局部量 × 三种统计量。反向弯曲由同一线性解换号。第一项局部量取正最大主应力 P₊。第二项对层面张开和层间剪切另加惩罚。"
        ),
        '<div class="eq">Z = max [ P₊ , (51/35) √(⟨σzz⟩₊² + 3τxz² + 3τyz²) ]</div>',
        paragraph(
            "两者分别按 Q99、Q99.9 和最高 1 mm³ 材料的加权平均恢复 R。末单元按体积比例计入，最高应力材料可以不连通。51/35 借自 "
            + link(TDS, "PETG Basic 数据表")
            + " 中两个打印方向的强度比，仅作扰动。"
        ),
        "<h3>另外要求 25 种定义和假设都不低于各自参照</h3>",
        tab(
            ["类别", "检查内容"],
            [
                (
                    "6 个后处理",
                    "等效应力 Q99、Q95、Q99.9，中央 16 mm，层向惩罚和正最大主应力。单一峰值只作对照。",
                ),
                (
                    "16 个模型扰动",
                    "3 档网格、网格错位、2 个取样位置、缩短试段、2 个空区刚度、材料量平方、2 个泊松比、更严残差、流量和重叠材料的 3 种处理。",
                ),
                (
                    "3 个方向模型",
                    "按层内走线体积形成四阶取向矩，改变沿丝刚度，并查无、轻度、重度横向强度惩罚。比值来源见 "
                    + paper(11)
                    + "。",
                ),
            ],
            "narrative compact",
        ),
        paragraph(
            "每种假设分别对两梁的拉伸和弯曲检查。轻载在初始分析只查拉伸，在抗裂版也查弯曲。首裂筛选是同时满足所有要求的交集。各项高度相关，其中部分定义重合，不能按独立重复试验计算置信度。"
        ),
        call(
            "当要求从四个主指标增加到几十个检查，任何一个临界值或网格误差都可能改变入选点。报告列出最窄余量、网格变化以及缺口与方向的独立对照。"
        ),
    )
    yield page(
        "成本准则",
        "同时节约两种厚度的时间和耗材",
        link(WEB + "src/select_v2.py", "原模型筛选")
        + "　·　"
        + link(WEB + "src/guard.py", "跨模型筛选")
        + "　·　"
        + link(WEB + "src/audit_v2.py", "独立复核"),
        "<h3>先通过封顶条件</h3>",
        paragraph(
            "先比较两根梁。参考为 2 圈墙、8% 自适应立方体。首层封顶下方的走线覆盖距离 D99 不得比参考多 0.15 mm，封顶走线连续悬空段不得比参考长 0.20 mm。距离门限是人为选取的工程筛查线，未测顶面粗糙度。"
        ),
        paragraph(
            "再以 40 × 40 × 20、160 × 80 × 12、160 × 160 × 40 mm 的封闭试件复核可能改变成本结论的组合。宽面走线按 0.1 mm 取样，面内格距 0.25 mm，离边 2 mm，最近支撑中心线距离超过 0.45 mm 算悬空。"
        ),
        "<h3>四项成本分别和可行集合中的最低值比</h3>",
        '<div class="eq">E(i) = maxⱼ [ cᵢⱼ / minₖ∈F(cₖⱼ) − 1 ]</div>',
        paragraph(
            "F 是本档可行集合。四个分量分别为厚梁时间、厚梁耗材、薄梁时间与薄梁耗材。选择 E 最小的设置。并列时依次取平均超额较小者、墙数较少者、密度较低者、图案代码字典序在前者。时间单位和材料单价无需互换。"
        ),
        "<h3>为什么只对部分方案做昂贵的复算</h3>",
        """<ol><li>在全矩阵上执行可用的应力与封顶筛选，得到真实可行集合的一个上集。</li>
      <li>从该集合选出 E 最小者和四项成本最低值的取得者，逐个补做扰动及宽面检查。失败者退出，按剩余集合重新定标并重复。</li>
      <li>若五个位置都被通过复核的组合取得，继续排除其他未验证点不会改变四个分母，已有最小 E 也无法被改善。若集合清空，则报告无解。</li></ol>""",
        call(
            "“最优”只覆盖本版图案、1 至 8 圈墙、整数密度、固定打印设置和明确的参照约束。没有对温度、壁厚、打印取向和所有异形件作全局优化。"
        ),
        small(
            "近似相同承载采用目标上下各 2 个百分点。等值内插只连接同一图案、同一墙数、相邻整数密度且两端均通过相应封顶筛选的点。内插结果不参与上述选优。"
        ),
    )


def background():
    plate = tabledata("plates")
    thick = tabledata("blocks_high")
    assert [
        int(one(thick, shape="block", pattern=t)["seconds"])
        for t in ("zig-zag", "concentric", "hilbertcurve")
    ] == [91733, 92516, 373768]
    board = []
    for side in (40, 80, 120, 160):
        for w in (1, 6):
            p = [
                one(plate, edge_mm=side, walls=w, density=25, pattern=t)
                for t in ("grid", "octagramspiral", "hilbertcurve")
            ]
            board.append(
                [
                    f"{side} mm",
                    str(w),
                    p[0]["empty_s"],
                    *[r["seconds"] for r in p],
                    val(p[0]["empty_pct"], 1) + "%",
                    val(p[0]["increment_per_layer_s"], 1),
                ]
            )
    grid = one(plate, edge_mm=160, walls=6, density=25, pattern="grid")
    yield page(
        "尺寸消融",
        "方块多大，才能看清填充耗时",
        data("plates", "封闭方板成本")
        + "　·　"
        + link(WEB + "data/slice/size_check.csv", "开口件原始切片"),
        aim(
            "40 mm 小样的时间很大一部分花在启动、外墙和顶底。保留相同外形与墙数的 0% 参考，可以观察增加填充后的整件时间差。"
        ),
        "<h3>控制高度和内部层数</h3>",
        paragraph(
            "开口对照统一为 50 个内部层、1 层底、无顶、6 圈墙、25% 网格。40 mm 方形的空心与填充时间为 1,124 和 1,421 s，160 mm 方形为 3,095 和 8,525 s。空心基线占比从 79.1% 降到 36.3%。"
        ),
        paragraph(
            "下表改用 12 mm 厚封闭板，顶底各 5 层，内部仍为 50 层。边长与墙数交叉变化。除空壳外均为 25%。占比是空壳时间除以网格总时间。增时为网格相对空壳的平均每内部层增量。"
        ),
        tab(
            ["板边长", "墙", "空壳 s", "网格 s", "八角 s", "希尔伯特 s", "占比", "增时 s/层"],
            board,
            "compact",
            marks=(1, 7),
        ),
        small(
            f"表 1　边长 160 mm、6 圈墙时空壳仍占网格总时间的 {val(grid['empty_pct'], 1)}%。包括 8 个空壳和 48 个填充组。固定部分并不等于墙的单独用时。"
        ),
        "<h3>满填时图案差距显著扩大</h3>",
        tab(
            ["6 圈满填", "40 mm 时间", "160 mm 时间", "160 mm 耗材", "比空壳多用"],
            [
                [
                    LABELS[t],
                    clock(plate, 40, t),
                    clock(plate, 160, t),
                    f"{one(plate, edge_mm=160, walls=6, density=100, pattern=t)['grams']} g",
                    f"{one(plate, edge_mm=160, walls=6, density=100, pattern=t)['delta_grams']} g",
                ]
                for t in ("zig-zag", "concentric", "hilbertcurve")
            ],
            "compact",
        ),
        call(
            "160 mm 方板上直线的估时比同心少 206 秒。同心相对希尔伯特省 20 小时 33 分 34 秒。此表没有求方板的受力，不能据时间宣布某个图案对任意板件最强。"
        ),
        small(
            "同样边长改为 40 mm 厚，直线、同心、希尔伯特分别需 25:28:53、25:41:56 和 103:49:28。直线比希尔伯特省 75.5% 时间，多 5.13 g，三者都通过封顶几何筛查。"
        ),
        small(
            "封闭空壳只用于时间分解，未保证可成功跨距封顶。温控、加减速、空移和桥接也会改变增量。上述总时间均采用同版本切片估值。"
        ),
    )


def clock(plate, edge, t):
    from paper_v2 import duration

    return duration(one(plate, edge_mm=edge, walls=6, density=100, pattern=t)["seconds"])


def external():
    obs = [r for r in tensile() if r["source"] == "P08"]
    yield page(
        "已发表试验",
        "同机型的独立拉伸结果",
        paper(8)
        + "　Purba 等，表 1–2　·　"
        + link(WEB + "docs/v2-evidence.md", "时间冲突与转录依据"),
        aim(
            "Purba 等在 A1 上用 0.4 mm 喷嘴、0.20 mm 层高、30% 填充做了五图案对照。论文提供了每组 3 件的极限拉伸强度以及图案用时。"
        ),
        chart("real"),
        tab(
            ["图案", "均值 MPa", "样本 SD", "均值的 95% 区间", "表 2 分钟", "正文分钟"],
            [
                [
                    LABELS[r["pattern"]],
                    val(r["mean_mpa"], 2),
                    val(r["sd_mpa"], 2),
                    f"{val(r['lower'], 2)}–{val(r['upper'], 2)}",
                    r["table_minutes"],
                    r["text_minutes"],
                ]
                for r in obs
            ],
            "compact",
            marks=(2,),
        ),
        small(
            "图中误差棒为样本标准差。表中区间按 t 分布和 2 个自由度计算，反映该研究组均值的抽样不确定性。试样厚 4 mm，240 °C，速度设定 100 mm/s。"
        ),
        paragraph(
            "按表 2，三角形比网格多 1 分钟，拉伸均值高 8.6%。蜂窝均值最高，但比三角形多 59 分钟。按正文取时，前一差值改为 7 分钟。同心均值在该组最低，离散度最大。"
        ),
        call(
            "同机型也无法消除试样几何、打印参数与失效定义差别。该研究测的是极限拉伸，不能把 30% 同心的组均值解释成另一种满填试件的首裂强度。",
            True,
        ),
    )
    from paper_v2 import ROOT, load

    original = load(ROOT / "data/external/lopes.csv")
    bends = tabledata("lopes_density")
    panel = tabledata("lopes_timing")
    timing_patterns = ("grid", "zig-zag", "triangles", "octagramspiral", "hilbertcurve")
    a, b = [one(bends, pattern="honeycomb", direction="Y", density=x) for x in (10, 15)]
    yield page(
        "已发表试验",
        "提高填充密度后，两个方向的结果有时相反",
        paper(3)
        + "　Lopes 等，图 5、8 与表 2　·　"
        + data("lopes_density")
        + "　·　"
        + data("lopes_timing"),
        aim(
            "同一研究比较了两种填充的密度梯度。试样采用 1.2 mm 喷嘴与 0.60 mm 层高。X 和 Y 是该文的两个加载方向，X 与打印层面平行，Y 与层面垂直。"
        ),
        chart("lopes_density"),
        paragraph(
            f"蜂窝从 10% 增至 15%，X 向柱高由 13.5 增至 15.3 kN，Y 向则从 {float(a['force_kN']):.1f} 降至 {float(b['force_kN']):.1f} kN。Y 向两组极值范围重叠，仅凭图中的差别无法确认均值降低。"
        ),
        "<h3>图案比较　·　板件估时与弯曲试样分别测算</h3>",
        tab(
            ["读数", *[LABELS[p] for p in timing_patterns]],
            [
                [
                    f"{d}% h/m³",
                    *[one(panel, pattern=p, density=d)["h_per_m3"] for p in timing_patterns],
                ]
                for d in (5, 15, 25)
            ]
            + [
                [
                    f"25% {axis} kN",
                    *[val(one(original, pattern=p)[f"fig5_{axis}_kN"], 1) for p in timing_patterns],
                ]
                for axis in ("X", "Y")
            ],
        ),
        small(
            "表 2 中三种密度的直线、三角形、八角螺旋工时均介于网格和希尔伯特之间。图中 Stars 为原研究的独立图案。"
        ),
        call(
            "在 25% 时，再要求图 5 两向破坏力都介于两端，留下直线和三角形。板件时间无法作为折断试样的逐件计时，破坏力也不表示第一条可见裂纹的起始载荷。",
            True,
        ),
    )
    L = tabledata("liu")
    yield page(
        "已发表试验",
        "报告均值相同，工时相差近一倍",
        paper(13) + "　Liu 等，表 1、2、4　·　" + data("liu") + "　·　" + data("liu_main_effects"),
        aim(
            "Liu 等用 X1 Carbon、拓竹 PETG 与 0.4 mm 喷嘴研究 5 个四水平因素。16 组正交试验，每组 3 件。表中用时为排除启动等辅助时间的切片估值。"
        ),
        chart("liu"),
        tab(
            ["组", "图案", "密度", "墙", "层高 mm", "温度 °C", "拉伸 MPa", "时间 s"],
            [
                [
                    r["group"],
                    r["pattern"],
                    r["density_pct"] + "%",
                    r["walls"],
                    r["layer_mm"],
                    r["temperature_C"],
                    r["strength_MPa"],
                    r["seconds"],
                ]
                for r in L
                if r["group"] in ("4", "5", "8")
            ],
            "compact",
            marks=(1, 2),
        ),
        paragraph(
            "第 5 和第 8 组的报告均值同为 32.34 MPa。按相同标称体积和论文的材料利用率定义，第 8 组相对质量约为 960.9/1018.8 = 0.943。其用时少 401 秒。墙、温度和层高也发生改变，无法单独归因给图案。"
        ),
        paragraph(
            "2 至 5 圈墙的组均值为 27.58、31.59、34.73、37.59 MPa。作者另以 52% 网格、5 圈墙、0.25 mm、250 °C 回验，报告 38.81 MPa、291 s。该点在正交表之外。"
        ),
        small(
            "保留论文的 Spiral 与 Lines 原称。窄段宽约 5 mm。各因素主效应占满 15 个自由度，无法独立估计全部交互。均值相等不构成统计等效证明。"
        ),
    )
    a = tabledata("transfer_validation")
    perf = []
    for code, title in (
        ("mean", "仅组均值"),
        ("density", "填充密度"),
        ("walls", "墙圈数"),
        ("mass", "估计质量"),
        ("area_v1", "截面指标 A₁"),
        ("K", "刚度 K"),
        ("S", "等效指标 S"),
        ("principal", "主拉指标 P"),
        ("direction_K", "方向模型刚度"),
        ("process", "5 个工艺变量"),
    ):
        v = [one(a, holdout="group", model=code, subset=l) for l in ("X", "Y", "Y_sparse")]
        perf.append(
            [
                title,
                val(v[0]["mae_mpa"]),
                val(v[1]["mae_mpa"]),
                val(v[2]["mae_mpa"]),
                val(v[0]["q2"]),
                val(v[1]["q2"]),
            ]
        )
    paired = tabledata("transfer_paired_error")
    dif = []
    for label in ("X", "Y"):
        for code, t in (("mass", "估计质量"), ("density", "填充密度")):
            z = one(paired, subset=label, holdout="group", model="S", comparator=code)
            dif.append(
                [
                    label,
                    t,
                    val(z["delta_mae_mpa"]),
                    val(z["low"]) + " 至 " + val(z["high"]),
                    z["wins"] + "/37",
                ]
            )
    yield page(
        "外部验证",
        "模型能预测另一批 PETG 的拉伸强度吗",
        paper(6)
        + "　"
        + data("transfer_validation")
        + "　·　"
        + data("transfer_paired_error")
        + "　·　"
        + data("transfer_rank"),
        aim(
            "平放 X 组上，单用 S 预测强度的误差高于估计质量。侧放 Y 组上的表现较好。不能把本报告中的 P 或 S 乘以一项材料强度就当成可靠的 MPa。"
        ),
        paragraph(
            "Saedan 与 Tachajapong 公开的 111 组、333 件试样中，选取能按本边界重建的 X、Y 各 37 组。每组 3 件一起留出，以其均值为响应，其余组拟合线性模型。Y 中 16 组在重建后无稀疏层，另列有稀疏层的 21 组。"
        ),
        tab(
            ["单变量或模型", "X 误差", "Y 误差", "Y 有稀疏层", "X Q²", "Y Q²"],
            perf,
            "compact",
            marks=(3, 6),
        ),
        small(
            "误差为留一工艺组预测的平均绝对误差 MAE，单位 MPa。Q² = 1 − 留出残差平方和 / 因变量总平方和。负值表示误差平方和超过相对全体均值的离差平方和。"
        ),
        "<h3>同一组留出误差配对</h3>",
        tab(["方向", "比较基线", "S 减基线 MAE", "95% 重抽样区间", "S 误差更小"], dif, "compact"),
        paragraph(
            "S 与实测组均值的 Spearman 相关在 X 为 0.531、Y 为 0.790。方向模型是看过首轮误差后补做的敏感性检验，不能作为独立的盲测结果。"
        ),
        small(
            "区间由固定留出预测的组误差差值重抽样 10,000 次得到。没有对每次重抽样重新拟合或校正多项比较。试验测极限拉伸，未验证首裂、冲击或疲劳。另见按整类图案留出的误差表。"
        ),
    )


def refs():
    def section(start, stop):
        s = '<ul class="refs">'
        for j in range(start, stop + 1):
            who, what, doi = PAPERS[j - 1]
            s += f"<li><span>P{j:02}</span><div>{who}　·　{what}<br>{link('https://doi.org/' + doi, 'doi.org/' + doi)}</div></li>"
        return s + "</ul>"

    yield page(
        "文献与数据",
        "文献一　材料、墙数、时间和破坏强度",
        link(WEB + "docs/evidence.md", "第一版证据索引")
        + "　·　"
        + link(WEB + "docs/v2-evidence.md", "增补证据索引"),
        paragraph(
            "以下按本研究用途缩写，链接指向原文。跨研究不合并绝对强度，也不把同名图案视为完全相同的走线。"
        ),
        section(1, 8),
        "<h3>独立数据与原始转录</h3>",
        paragraph(
            "P06 的数据存放在 "
            + link("https://doi.org/10.5281/zenodo.22892999", "Zenodo 22892999")
            + "。数据和试验复原分开保存。提取、许可和未使用字段见 "
            + link(WEB + "data/external/README.md", "外部数据说明")
            + "。"
        ),
        paragraph(
            "P04 的 20% 网格条件下，1 至 5 圈墙的平均最大拉力依次为 559、739、913、1,071、1,207 N。增加墙数也增加总材料。该结果不能给出 100% 填充下减墙的效应。"
        ),
        small(
            "P03 的时间为单独面板按体积折算的估时，未当作对应折断试件的单件工时。P07 使用不同打印机，P08 的两套时间均列出。"
        ),
    )
    yield page(
        "文献与数据",
        "文献二　力学模型与复现入口",
        link(GH, "Icather / petg-infill-study")
        + "　·　"
        + link(GH + "/releases/tag/v2.0.0", "v2.0.0 数据与离线阅读包"),
        section(9, 16),
        "<h3>软件、材料及版本</h3>",
        paragraph(
            link(CONFIG + "#L3979-L4005", "Bambu Studio 稀疏填充枚举")
            + "　·　"
            + link(CONFIG + "#L11193-L11198", "密度 100% 时的校验")
            + "　·　"
            + link(TDS, "Bambu PETG Basic 材料表")
            + "。本报告将数据表按打印方向解读，未将厂商数值设为通用 PETG 理论强度。"
        ),
        paragraph(
            "使用同一版本的 "
            + link(WEB + "docs/v2-reproduce.md", "复现说明")
            + " 与 "
            + link(WEB + "docs/v2-data.md", "数据字典")
            + "。按原始试验、切片估算、走线重建、有限元求解和决策规则区分来源。网页显示值会取整，内部比较保留原始精度。"
        ),
        "<h3>如何复核一个答案</h3>",
        paragraph(
            "按工况查看 "
            + data("resistant")
            + "，按设置代码在 "
            + data("pairs")
            + " 和 "
            + data("opening_pairs")
            + " 核对指标，再查 "
            + data("guard_checks")
            + " 的最窄余量。已发布离线页面可切换墙数、形状、受力方向和同强度匹配规则。"
        ),
        call(
            "本版是可重复的数值技术报告，未经过同行评审。没有作者实打的破坏试验。文献的原始数据和软件权利分别归其原权利人。"
        ),
    )
