# 数据字典与读取示例

v2.0.0 各表均为 UTF-8 CSV，以小数点作小数分隔。程序读取时将缺测保留为空。先读 [resistant.csv](../results/v2/resistant.csv) 获取五档结论，再按下列主键追溯。第一版的 [四档资料](https://github.com/Icather/petg-infill-study/tree/v1.0.0)以几何代理和更小的设计空间为准。

## 编号与单位

- `case` 是单个切片标识。例如 `beam_w6_d025_grid_r1` 为厚梁、6 圈墙、25% 网格、第 1 次切片。`beam` 表示 160 × 24 × 12 mm，`thin` 表示 160 × 24 × 6 mm。`r1` 只有确定性切片的含义。`ideal_beam` 和 `ideal_thin` 是连续实心计算对照，没有对应耗材和切片时间。
- `setting` 是把厚薄两梁合并后的工艺编号。例 `6w-25-grid` 和 `6w-100-hilbertcurve`。小于 10 的密度补一位前导零。若图案代码有连字符，只切分前两个分隔符。`walls` 为墙圈数，`density` 是名义百分数，例如 30。`pattern` 使用软件字段值，显示名见 [all_patterns.py](../src/all_patterns.py)。
- 中文“直线”对应 `zig-zag`（Rectilinear），“线”对应 `line`，另有 `zigzag`（Zig Zag）与 `alignedrectilinear`（直线排列）。软件界面与代码不可按字面推断。满填仅有 6 种通过检查，满填限制见[证据索引](v2-evidence.md)。
- `seconds` 及以 `_seconds` 结束的字段为整件切片估计秒数。`grams` 及以 `_grams` 结束的字段为估计克数。`delta_seconds` 和 `delta_g` 减去同墙数、同几何的空壳。差值仍包含空移、桥接、冷却等变化。`sparse_g`、`wall_g` 为按角色统计的指令挤出量折算。
- `max_gap_mm` 及 `d99` 是封顶支撑的几何指标，单位 mm。D99 为封顶区域到下层路径距离的第 99 百分位。`roof_ok` 在单梁表表示本梁达到参考条件，`pair_ok` 是两梁同时满足。配对表里的 `roof_ok` 已要求两梁同时满足。只通过这项不保证实际顶面平整。

## 试样追溯

|分支|实际切片数|成本和几何输入|求解与张开|
|---|---:|---|---|
|最初 2–8 圈|8,224|[voxel](../data/v2/voxel.csv)，合并 [v1](../data/slice/) 与 [dense](../data/v2/dense.csv)、[dense_roof](../data/v2/dense_roof.csv)|[fea](../data/v2/fea.csv)、[opening](../data/v2/opening.csv)，各另含两个连续实心体|
|整数密度补齐|22,352|[integer](../data/v2/integer.csv)|[fea_integer](../data/v2/fea_integer.csv)、[opening_integer](../data/v2/opening_integer.csv)|
|一圈墙|4,368|[one](../data/v2/one.csv)|[fea_one](../data/v2/fea_one.csv)、[opening_one](../data/v2/opening_one.csv)|
|Locked Zag 专项 2–8 圈|1,386|[locked](../data/v2/locked.csv)|[fea_locked](../data/v2/fea_locked.csv)、[opening_locked](../data/v2/opening_locked.csv)|
|Locked Zag 专项一圈|198|[one_locked](../data/v2/one_locked.csv)|[fea_one_locked](../data/v2/fea_one_locked.csv)、[opening_one_locked](../data/v2/opening_one_locked.csv)|

主试验合计 34,944 个成功切片，即 17,472 个设置。专项 1,584 个另计。专项与主实验中的 Locked Zag 可以有相同 `case`，按“分支及编号”联合识别。主试验固定表皮及骨架密度为 100%，专项将它们与普通稀疏密度同步。`dense.csv` 中按状态区分拒绝与成功，单墙另见 [one_rejected.csv](../data/v2/one_rejected.csv)。256 个未通过的满填输入均未赋零，也未补值。

- `config_sha256`、`gcode_sha256`、`paths_sha256` 和 `encoded_sha256` 分别用于追溯工艺、完整程序、所解析的路径及离散材料场。`transport` 若为 `direct_gcode`，见[两条 CLI 输出路径的复核](v2-transport.md)。`extractor`、`model`、`opening_model` 等用于检查代码版本。
- 主材料网格形状按 (Z, Y, X) 存为小端无符号 16 位整数，厚梁 60 × 60 × 120、薄梁 30 × 60 × 120。除以 16,000 得到每单元挤出体积与单元体积的比，重叠区可能大于 1。见 [voxelize.py](../src/voxelize.py)、[六个样本](../data/v2/sample/voxel/) 和 [分卷说明](v2-reproduce.md)。`clipped_cells` 指超过整数编码范围的单元数，与求解时把材料量截断到 1 的操作分开。
- [空壳](../data/v2/empty_beams.csv)、[宽面补查](../results/v2/top_audit.csv)、[封闭方板](../results/v2/plates.csv) 及 [开口尺寸消融](../data/slice/size_check.csv) 用途不同。方板试验报告时间和质量，没有把梁的归一化承载当成板的强度。

[封闭满填对照](../results/v2/blocks_high.csv)覆盖 3 种尺寸和 3 种图案。[输入](../data/v2/blocks_high.csv)中的 `transport` 只在直接导出时标注。输出的 `saved_s` 为同尺寸希尔伯特用时减去本组用时，`more_g` 为本组克数减去同尺寸希尔伯特克数。分母均为同尺寸希尔伯特时长的列 `fraction_saved` 使用 0 至 1 的比例。三种尺寸的信息不用于推算其他模型的强度。

同一模型的名义设置可能得到完全一致的走线。按两种厚度的组合、单梁、路径或网格层次的计数见[相同走线和网格审计](v2-identity.md)。对照中始终保留各设置自己的耗材、时间和覆盖条件。

## 响应与判据

原始表 `fea*.csv` 里 `ax`、`bend` 是轴向和弯曲广义刚度。`a_` 与 `b_` 之后的统计量来自规定变形下的局部应力。对每项先除以同尺寸、同模型的实心体刚度，再乘以实心体与该件的应力统计量之比。详见 [criterion.py](../src/criterion.py) 与 [opening.py](../src/opening.py)。

|结果表|读取方式|
|---|---|
|[points](../results/v2/points.csv)|每个成功切片一行。`a_q99`、`b_q99` 为轴向和弯曲的等效应力承载指标 S。`stiffness` 后缀为归一化刚度。`q95`、`q999`、`principal`、`layer`、`peak`、`center` 用于敏感性分析。|
|[pairs](../results/v2/pairs.csv)|每个设置一行。`beam_a`、`beam_b`、`thin_a`、`thin_b` 依次为厚梁拉伸、厚梁弯曲、薄梁拉伸、薄梁弯曲的 S。`weakest` 为四项最小值。|
|[opening_pairs](../results/v2/opening_pairs.csv)|`beam_x`、`beam_top`、`beam_base` 依次为厚梁拉伸、顶面受拉、底面受拉的 P，薄梁前缀为 `thin`。P 以正最大主应力 Q99 计。`min_all` 为 36 项相对各自理想体的最小值，`ratio_high` 为逐项相对高载参照之比的最小值。|
|[vs_hilbert](../results/v2/vs_hilbert.csv)|选定对照逐一与 6 圈满填希尔伯特相比。`opening_met` 计数上限 36，`vm_met` 计数上限 4。各列比值严格保持比较条件一致。|
|[ceilings](../results/v2/ceilings.csv)、[margins](../results/v2/margins.csv)|两梁初筛可达到的最小分量上限及增加相对余量后的候选数。`wall_filter=0` 表示不限墙数。`at_max=1` 标记最高点。|
|[reversals](../results/v2/reversals.csv)、[wall_density](../results/v2/wall_density.csv)|密度每增加一个百分点后的下降次数，以及单独改变墙数或密度的配对差。`_pp` 以百分点计。|

`p99`、`p999`、`ptail` 依次为正主应力按材料体积加权的 99%、99.9% 分位和最高 1 mm³ 均值。`z99`、`z999`、`ztail` 则加入层面张开和剪切惩罚。两厚度、三个受力方向、六个局部量共 36 项。原始 `opening*.csv` 记录应力统计量，归一化由 [fracture.py](../src/fracture.py) 计算。所有承载指标均为无量纲比值，乘以 100 得百分数。不得直接用材料表的拉伸强度换成实物首裂 MPa。

## 决策、散点与补充试验

- [five_levels](../results/v2/five_levels.csv) 按四个主指标，[guarded](../results/v2/guarded.csv) 加入模型假设，[resistant](../results/v2/resistant.csv) 再加 36 项张开与层向条件，并要求轻载也查弯曲。`fit`、`light`、`general`、`high`、`ultra` 从外观、轻载、一般、高载到超高载。`empty` 表示定义的候选集中没有通过者。成本最优只在该有限域内成立。
- `initial` 为补充昂贵检验前的候选数，`ruled_out` 为逐轮补查而确定排除的个数。其他候选未必都做过昂贵核算。`witness_*` 是通过复核且达成某项最低成本的设置。`cost_excess` 为相对四个最低成本的最大超额。[guard_checks](../results/v2/guard_checks.csv) 记录每轮检验的候选、是否合格、失败原因和最紧项。`minimum_ratio` 为达到的值除以该项门槛，外观档不设力学比值。独立校验见 [audit_v2.py](../src/audit_v2.py)。
- [intervals](../results/v2/intervals.csv) 在固定密度和墙数下查网格与希尔伯特的开区间。`time_both` 要求两厚度时间在内，`principal` 再查两厚度六个 P，`combined` 再加四个 S。`principal_room` 要求时间到两端各至少 30 秒且所有 P 离边界至少一个百分点。`supported` 再查三个图案的两梁封顶。见[区间统计](../results/v2/interval_counts.csv)。
- [opening_matches](../results/v2/opening_matches.csv) 比较同一门槛的最快点与最接近点。[equal_response](../results/v2/equal_response.csv) 用相邻两整数密度的折线交点。`walls=0` 表示允许改变墙数，`used_walls` 是选中交点所在的墙数。`observed` 为已切片坐标，`interpolated` 是折线估计，`no_crossing` 不外推。两端的力学响应仍然属于仿真。
- [probes](../results/v2/probes.csv) 将受拉方向依次取 X、Y、Z。[形状迁移](../results/v2/shape_transfer.csv) 中 `c_over_line`、`c_over_h` 为同心相对直线、希尔伯特的同条件比值，`regular`、`fine`、`oriented` 分别表示主网格、细网格和考虑丝路方向。[异形逐项表](../results/v2/coupons.csv) 中只在同形状、厚度和受力下比较。
- [预裂对照](../results/v2/slit_vs_h.csv) 用相同裂口表面、初末深度和载荷模式比较能量释放率，按相同阈值折算相对载荷。`gross` 用名义面积，`product` 按两侧材料量乘积修正，`lower`、`upper` 为面积假设下界和上界。闭合或驱动力未解析的对照不计胜负。[分区能量](../data/v2/roles.csv)仅量化材料和弹性能，不是该区能承受的断裂载荷。
- [外部数据](../data/external/README.md) 与 [补充文献](v2-evidence.md) 提供实测强度参照。文献报告的极限拉力、极限强度与首次可见裂纹不是同一终点。作者仅提供了 [先导和确认试验](v2-trial.md) 的顺序及空白记录表。

## 例　只读一条指定工艺

```python
import csv
from pathlib import Path

for stem in ["pairs", "opening_pairs", "vs_hilbert"]:
    with Path("results/v2", stem + ".csv").open(encoding="utf-8-sig") as f:
        item = next(r for r in csv.DictReader(f) if r["setting"] == "6w-100-concentric")
        print(stem, {k: item[k] for k in ("beam_seconds", "beam_grams", "beam_a",
                                         "beam_x", "ratio_high", "opening_met") if k in item})
```
