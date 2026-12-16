"""Generate a short guide from the same decision records as the paper."""

from paper_v2 import (
    GH,
    LABELS,
    ONE,
    ROOT,
    VERSION,
    C,
    H,
    Z,
    duration,
    effort,
    one,
    option,
    pct,
    tabledata,
)
from study import LEVELS, NAMES

DOWNLOAD = GH + "/releases/download/" + VERSION
V1 = "README.v1.md"


def join(t):
    return "、".join(t) or "无"


def build():
    result = tabledata("resistant")
    plan = [one(result, level=k) for k in LEVELS]
    assert len(result) == len(plan) == 5
    assert all(row["status"] == "eligible" for row in plan[:4])
    assert plan[4]["status"] == "empty"
    hi = plan[3]
    high = hi["setting"]
    threshold = one(tabledata("ceilings"), scope="vm4", wall_filter=0, at_max=1)
    assert float(threshold["maximum"]) < 0.95
    demo = [
        "三种宽面和两梁封顶",
        "以 3 圈、15% 直线为参照",
        "以 4 圈、30% 立方体为参照",
        "以 6 圈、100% 希尔伯特为参照",
        "各主指标至少达到理想实心体的 95%",
    ]
    table = []
    for label, row, base in zip(NAMES, plan, demo, strict=True):
        if row["status"] == "eligible":
            table.append(
                f"|{label}|**{option(row['setting'])}**|{effort(row)}|{effort(row, 'thin')}|{base}|"
            )
        else:
            table.append(f"|{label}|**未找到满足条件的组合**|—|—|{base}|")
    pairs = tabledata("vs_hilbert")
    h = one(pairs, setting=H)
    c = one(pairs, setting=C)
    x = one(pairs, setting=ONE)
    highlist = []
    for k in dict.fromkeys((H, ONE, C, Z, high)):
        r = one(pairs, setting=k)
        highlist.append(
            f"|{option(k)}|{effort(r)}|{effort(r, 'thin')}|{r['vm_met']}/4|{r['opening_met']}/36|{pct(r['opening_min'], 2)}|"
        )
    br = tabledata("intervals")
    tags = [r for r in br if r["walls"] == "6" and r["density"] == "25"]
    assert len(tags) == 20 and len(tabledata("pairs")) == 17472

    def list_pass(field, rows=tags):
        return join(LABELS[r["pattern"]] for r in rows if int(r[field]))

    codes = sorted({r["pattern"] for r in br if int(r["combined"]) and int(r["supported"])})
    saved = int(h["beam_seconds"]) - int(hi["beam_seconds"])
    spend = f"少用 {duration(saved)}" if saved >= 0 else f"多用 {duration(-saved)}"
    dm = float(hi["beam_grams"]) - float(h["beam_grams"])
    return f"""# 拓竹 A1 的 PETG 填充图案、时间与抗裂筛选

**高载优先试 {option(high)}。** 在 160 × 24 × 12 mm 的平放梁上，与 6 圈满填希尔伯特相比，整盘估时{spend}，耗材变化 {dm:+.2f} g。下表按五种用途给出同时考虑两种厚度的试打方案。

[研究报告 PDF](docs/strength.pdf) · [下载离线交互图集]({DOWNLOAD}/strength.html) · [五档结果](results/v2/resistant.csv) · [全部工艺对照](results/v2/pairs.csv) · [按步骤复算](docs/v2-reproduce.md) · [发布附件]({GH}/releases/tag/{VERSION})

> 尚未实打本研究的试件。时间和耗材由 Bambu Studio 估计。强度列为弹性模型产生的相对载荷指标，没有测得首裂载荷、许用应力、安全系数或寿命。高载参照表达一种比较偏好。实际承力零件需要按自身几何、层向与载荷验证。

## 给定用途，先打哪一组

|工况|墙圈 · 稀疏密度与图案|12 mm 梁　时长 / g|6 mm 梁　时长 / g|主要参照|
|---|---|---:|---:|---|
{chr(10).join(table)}

统一使用 Bambu Studio 02.09.02.65、A1、Bambu PETG Basic、0.4 mm 喷嘴、0.20 mm 层高、45° 名义稀疏填充方向。闭合件顶底各 5 层。改变的是稀疏填充，内部实心图案固定为直线。整盘时长包含准备时间。中文菜单中的「直线」对应 Rectilinear，配置值为 `zig-zag`。中文「线」和 Zig Zag 单独计入。

- **选择规则**　所有档均查封顶。相对载荷档另检查拉伸、双向弯曲及层向风险。对满足条件的离散工艺，分别找厚、薄梁时间和耗材四项各自的最小值，选择最大相对超额最小的组合。[完整比较规则](docs/v2-model.md) · [增加的 25 项模型判据](docs/v2-robust-plan.md) · [36 项张开和层向检查](docs/v2-opening-plan.md) · [逐轮筛选记录](results/v2/guard_checks.csv)
- **超高载**　按四项主指标中最弱的一项排名，最接近的是 {option(threshold["setting"])}，达到 {pct(threshold["maximum"], 2)}。只看这四项就没有工艺通过 95%。该阈值取相同几何的理想无孔弹性体作分母，无法由它推断 PETG 的分子理论极限。[阈值敏感性](results/v2/ceilings.csv)
- **研究范围**　对 22 种稀疏图案、1 至 8 圈墙、1% 至 99% 每个整数密度切片。另有 6 种图案在 100% 可用。每种组合都含 6 mm 和 12 mm 两个梁厚，共 17,472 对、34,944 个主切片。另查 1,584 个专用密度联动切片。不支持满填的请求单列为拒绝记录。按两种梁厚配对，有 16,488 种不同的挤出线记录。名义密度变化不一定改变实际走线。[数据字典](docs/v2-data.md) · [重复路径审计](docs/v2-identity.md) · [切片导出核对](docs/v2-transport.md)

## 同样的指标，哪一种最省

![同一主拉指标下的时间与用料](assets/v2/equal_beam_w0.svg)

交点只在同一图案和墙数的相邻整数密度间插值。用料和工时允许随图案改变。缺少交点的图案保留缺项。实际可选的整数点另列，可按达到门槛后最快、离目标最近两种规则查询。

|想回答的问题|图和数据|
|---|---|
|强度随密度如何变化|[厚梁 22 条曲线](assets/v2/p_curves.svg) · [薄梁 22 条曲线](assets/v2/p_curves_thin.svg)|
|同墙数的时间与相对承载关系|[受拉](assets/v2/p_time_tension.svg) · [弯曲一侧](assets/v2/p_time_top.svg) · [弯曲另一侧](assets/v2/p_time_bottom.svg)|
|达到同一个目标后花多久|[固定六圈](assets/v2/p_high.svg) · [允许变墙](assets/v2/p_high_any.svg) · [整数点](results/v2/opening_matches.csv) · [交点](results/v2/equal_response.csv)|
|真实测量有哪些|[已发表的时间与强度](assets/v2/real.svg) · [原始文献与方法区别](docs/v2-evidence.md) · [外部数据检验](results/v2/transfer_validation.csv)|

## 能把墙减到一圈吗

|满填与高载对照|12 mm 时长 / g|6 mm 时长 / g|主指标通过|抗裂相关通过|36 项最小比值|
|---|---:|---:|---:|---:|---:|
{chr(10).join(highlist)}

以 6 圈 100% 希尔伯特的各项值为 100%。1 圈满填希尔伯特只通过 {x["opening_met"]} 项张开与层向比较，6 圈满填同心通过 {c["opening_met"]} 项。单墙和满填并不保证同时满足不同方向的要求。表中计数代表模拟条件数，不能当作实物通过率。[逐项对照](results/v2/vs_hilbert.csv) · [预裂纹对照](results/v2/slit_vs_h.csv)

## 介于网格和希尔伯特之间

固定 6 圈、25% 和两种梁厚，要求两种打印时间与六项主拉指标都严格落在各自两端点之间，找到的图案为 **{list_pass("principal")}**。再要求四个等效应力主指标也都在区间内，结果为 **{list_pass("combined")}**。换墙数和密度会改答案。跨所有成对条件，同时满足上述严格区间与两梁封顶的图案有 {len(codes)} 种。每项只对指定试样和设置成立。[逐个密度检查](results/v2/intervals.csv) · [各图案命中次数](results/v2/interval_counts.csv)

**已发表的 PET-G 实验给出不同名单。** [Lopes 等的图 5 和表 2](https://www.mdpi.com/2073-4360/15/10/2268)在 25% 填充下，按两个三点弯曲方向的破坏力和方板单位体积估时同时筛选，居中的是直线和三角形。该实验采用 1.2 mm 喷嘴与 0.60 mm 层高，计时对象是另外切片的方板。[5% 到 25% 的试验曲线](assets/v2/lopes_density.svg) · [原表转录和读图值](data/external/lopes.csv) · [开区间复算](results/lopes.csv)。这里不能把 A1 模型的名次当作实测排名。

## 为什么方板不能代表异形件

160 × 160 × 40 mm 封闭厚块、6 圈墙、满填时，直线为 25 小时 28 分 53 秒、1,203.61 g，同心为 25 小时 41 分 56 秒、1,204.09 g，希尔伯特为 103 小时 49 分 28 秒、1,198.48 g。三者均通过几何封顶检查。这是切片工时和用料对照，厚块未做破坏试验。

闭合小件中外墙和上下表面占用大量时间。把方板放大有助于看到填充本身的工时差，但孔边、狭颈和转角会改变路径方向及局部受力。研究另列 [56 项固定厚度方板](results/v2/plates.csv)和[9 项封闭满填对照](results/v2/blocks_high.csv)的工时和克重，以及相同外形、载荷和厚度下的异形件比较。后者是探索性检查，不能用梁的推荐值承诺任意形状的强度。

[尺寸与工时](results/v2/plates.csv) · [异形件设计](docs/v2-shapes-plan.md) · [异形逐项表](results/v2/coupons.csv) · [跨形状对照](results/v2/shape_transfer.csv) · [沿 X、Y、Z 受拉](results/v2/probes.csv)

## 复现与验证

1. 从 [复现指南](docs/v2-reproduce.md) 选择离线重算、CPU 小样本、完整网格重算或从切片开始。仅查结果无需显卡。[离线交互页]({DOWNLOAD}/strength.html) 下载到本机后直接打开。
2. 结合 [设计记录](docs/v2-design.md)、[整数扩展](docs/v2-integer.md)、[单墙对照](docs/v2-wall-plan.md) 和 [审计脚本](src/audit_v2.py) 检查结论对试样、阈值、取点及成本权衡的依赖。完整网格作为 [8 个可选分卷]({GH}/releases/tag/{VERSION}) 提供。
3. 模型存在明显的网格敏感性，外部拉伸试验中也没有在所有方向上优于简单基线。实物首裂仍需验证。[首裂记录与试验设计](docs/v2-trial.md) · [9 件先导试验](results/v2/pilot9_order.csv) · [确认试验](results/v2/confirmation_order.csv)

本版使用 OpenAI Codex 辅助分析、编程与写作。技术报告未经独立审查和同行评审。原始文献、软件及外部数据分别按其许可使用，原创部分暂未指定统一再许可条款。第一版只按切片几何和成本筛选四档。参见 [旧版说明]({V1}) 和 [v1.0.0 存档]({GH}/tree/v1.0.0)。引用时请标明版本，并单独引用[原始数据来源](data/external/README.md)。

### English abstract

We compare 22 Bambu Studio sparse infill patterns for PETG on an A1. The main dataset pairs two thicknesses across 17,472 process settings. The search minimizes worst relative overhead in estimated time and filament mass subject to geometry and simulated load criteria. The high-load benchmark uses six walls and 100% Hilbert infill. Mesh sensitivity, directional effects, idealized notches, independent solvers, other shapes and published experimental data bound interpretation. The mechanical quantities are uncalibrated screening indices. Physical first-crack trials remain prospective.
"""


def main():
    assert (ROOT / V1).is_file()
    doc = build()
    (ROOT / "README.md").write_text(doc, "utf8", newline="\n")
    print("Guide", len(doc))


if __name__ == "__main__":
    main()
