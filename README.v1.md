# 拓竹 A1 的 PETG 稀疏填充研究

**给定用途，怎样用更少的时间和耗材打印？** 本研究用 Bambu Studio 比较 22 种稀疏填充图案、墙圈数和密度，在两种梁厚度上筛选 3,153 组设置，另用三种外形检查封顶条件。共归档 6,930 次成功离线切片，复核 8 篇论文，并重算一份含 333 个 PETG 拉伸试样的公开数据集。

[阅读 15 页研究报告](docs/report.pdf) · [下载离线交互页](https://github.com/Icather/petg-infill-study/releases/download/v1.0.0/index.html) · [四档结果 CSV](results/final.csv) · [方法和数据字典](docs/method.md) · [复现步骤](docs/reproduce.md)

> 本项目尚未实打试件。推荐值是在**给定几何门槛与候选范围内**的成本最优试打参数。没有给定实际载荷、允许变形和寿命，无法判定实件强度、表面合格率或安全系数。高载件须按实际方向、接口和工况独立验证。

## 四种用途先试哪一组

统一条件为 Bambu Studio 02.09.02.65、A1、Bambu PETG Basic、0.4 mm 喷嘴、0.20 mm 层高、封闭件顶底各 5 层、45° 名义填充方向。按 160 × 24 mm 的梁平放，长轴沿 X。时间为单件整盘估时，含准备，单位为时、分、秒。质量为 Studio 的耗材估计。

|用途|墙圈数|稀疏填充|12 mm 厚梁|6 mm 薄梁|
|:--|--:|:--|--:|--:|
|外观试装|2|**4% Cross Zag**|00:37:59 · 15.27 g|00:29:43 · 11.79 g|
|轻载|3|**15% 直线** Rectilinear|00:46:51 · 21.28 g|00:33:17 · 14.19 g|
|一般承力|4|**30% 立方体** Cubic|00:58:33 · 28.04 g|00:37:57 · 16.87 g|
|高载|6|**50% 立方体** Cubic|01:13:25 · 37.28 g|00:43:58 · 20.56 g|

- **试装几乎并列。** 2 圈 4% 直线在两梁上仅多 3 秒和 1 秒，分别多 0.03 g 和 0.01 g。在 160 × 160 × 40 mm 方块上，直线反而少 13 秒、0.25 g。看重宽顶外观时应先做局部试样。`zig-zag` 对应直线，另有 `line`（线）和 `zigzag`（Zig Zag），三项不同。
- **后三档都保留了参照。** 用途门槛来自经验工艺，轻载取 3 圈 15% 直线，一般承力取 4 圈 30% 立方体，高载取 6 圈 50% 立方体。删除本档参照但保留门槛后，三档依次改选相同图案的 16%、31%、51%。若只收紧承力几何下限 5%，一般承力转为 4 圈 50% 内六边形。百分比依赖门槛和搜索步长。[参照消融](results/stress.csv) · [四项成本均不超过首选 102% 的候选](results/near.csv)
- **最优如何定义。** 先检查两梁的顶面支承，承力档逐步增加纵向截面、抗弯及四个面内方向的几何约束。对有机会胜出的设置追加三种外形的封顶检查。分别找出两梁各自最少秒数与最少克数，选择四项中最大相对超额最小的设置。三个额外外形只约束顶面，成本目标仍取两梁。[筛选规则](docs/final-rule.md) · [全部最终非支配点](results/frontier.csv)

## 只在网格和希尔伯特之间选什么

**限定 25% 时，优先试三角形。** [Lopes 等的 PET-G 研究](https://www.mdpi.com/2073-4360/15/10/2268)中，图 5 的两个三点弯曲破坏力及表 2 的板件估时同时严格居中的有直线和三角形。原研究用 1.2 mm 喷嘴、0.60 mm 层高与 PrusaSlicer，破坏力不能移植给 A1。表中力值由原图柱高换算并取约数。不同设备的两列时间只在各自列内比较。

|图案|文献估时 h/m³|文献 X 破坏力 kN|文献 Y 破坏力 kN|本研究 A1 每内部层增量 s|
|:--|--:|--:|--:|--:|
|网格|846|19.8|14.9|108.58|
|直线|870|18.6|13.8|106.50|
|三角形|967|19.1|11.6|112.22|
|希尔伯特曲线|2,146|6.5|4.7|266.59|

A1 列为 160 × 160 × 38.2 mm、6 圈、1 层底、无顶的对照，整盘估时扣同规格空心再除以 190 个内部层。直线在此例快于网格。再把内部层数固定为 50，比较两种底面和四种墙数，25% 三角形 **7/8** 估时居中，直线 **1/8**。三角形唯一的反例是 40 mm 底面、2 圈墙。尚无相同 A1 工艺下同时验证上述时间与两方向破坏力的试验。[逐项判据](results/lopes.csv) · [墙数配对](results/wall_pairs.csv) · [证据核查](docs/evidence.md)

## 为什么不用一个 40 mm 方块下结论

固定 6 圈、15% 网格、50 个内部层。40 mm 正方形底面，空心基线占总估时 **85.5%**。160 mm 底面则为 **48.0%**。空心基线包括准备、底层、墙、空移和调速。用它估计墙的纯打印时间会出错。

我们还在 2、4、6、8 圈做了配对，并单独关闭短层冷却降速做离线消融。40 mm、2 圈时，降速给空心件增加 301 秒，给 15% 网格增加 98 秒。相减后的填充增量从 247 秒缩为 44 秒。160 mm 底面的 24 对时间读数均未变。四档建议均保留原冷却策略。[墙数拆分](results/walls.csv) · [48 对冷却结果](results/cooling.csv)

## 为什么试装没有选 1%

只看窄梁时，1% 与 2% 的自适应立方体和支撑立方体在四项成本上并列最低。但大方块上的实际切片显示，1% 自适应立方体的首个封顶层有约 121 mm 连续走线远离下层支承，4% Cross Zag 约为 9.4 mm。这个弧长可含转向，不能当成材料的允许桥长。

![同一 160 mm 方块封顶前一层的切片路径对比](assets/roof.svg)

试装参照为 2 圈 8% 自适应立方体。在大方块上改用 4% Cross Zag，估计从 04:09:25、153.92 g 降到 03:44:39、135.08 g。实际表面质量仍待测试。[追加外形原始表](data/slice/footprint.csv) · [补切记录](data/slice/extra_tops.csv)

## 强度证据和反例

[Saedan 与 Tachajapong 的逐件拉伸数据](https://zenodo.org/records/22892999)包含 111 组工艺，每组同盘 3 件。以组为单位留一验证，分类主效应模型的平均绝对误差为 4.141 MPa。去掉成形方向、墙圈数、密度、图案分别改变 +1.321、+0.828、+0.188、−0.039 MPa。该数据的图案只有直线、网格、立方体。结果反映这个试验范围内的预测信息，不能证明图案无关。[模型消融](results/external_cv.csv)

同密度下的跨图案检查给出了不利证据。用 [Purba 等的 A1 拉伸试验](https://doi.org/10.2991/978-94-6463-982-7_24)比较五种图案，本研究几何指标与其拉伸均值排序的 Spearman 相关为 0。与 Lopes 的 11 种可匹配图案比较，两个弯曲方向的相关中位数为 0.018、−0.177。试件、切片和参数不完全匹配，这些检查不足以验证几何指标对实际强度的排序能力。[完整反例](results/pattern_check.csv)

## 数据与复现

|想核对的内容|入口|
|:--|:--|
|参数、公式、筛选与失效边界|[固定工艺](config/a1.json) · [计算方法](docs/method.md) · [实物方案](docs/validation.md)|
|分析顺序与事后修订|[主设计和 E1](docs/protocol.md) · [E2](docs/extension.md) · [R1](docs/direction-plan.md) · [F1](docs/fine-plan.md) · [外形检查](docs/footprint-plan.md) · [R2](docs/final-rule.md) · [追加消融](docs/stress-plan.md) · [冷却](docs/cooling-plan.md)|
|可复核记录|[切片统计与哈希](data/slice/) · [公开数据及署名](data/external/README.md) · [派生结果](results/) · [分析代码](src/) · [测试](tests/)|
|下一轮实物试验|[四档 45 件随机表](protocols/pilot.csv) · [25% 图案 12 件随机表](protocols/matched.csv) · [空白记录表](protocols/)|
|下载和运行|[版本与附件](https://github.com/Icather/petg-infill-study/releases/tag/v1.0.0) · [复现步骤](docs/reproduce.md) · [离线页源码](docs/index.html)|

归档按作业去重，包含 6,306 次梁切片、28 次软件重复、121 次其他封闭件、401 次开口件、74 次外部工艺重建。重复作业仅检查确定性。原始 G-code、私人工程与第三方论文全文不随仓库分发。交互页下载后用浏览器打开即可离线使用。首页四张卡固定为最终筛选，下面的两梁重算区可单独改变门槛与成本偏好。

```shell
python -m pip install -r requirements.txt
python src/reproduce.py
```

建议使用独立的 Python 3.13 环境。以上命令从存档表重建统计和交互页。新切 12 个代表作业、完整复切、生成 PDF 和浏览器测试见[复现说明](docs/reproduce.md)。

**版本与署名**　v1.0.0 技术报告。使用 OpenAI Codex 辅助分析、编程和写作。未进行第三方预注册、独立签审或同行评审。外部数据按各自许可使用，包含 CC BY 4.0 及带非商业条款的来源，详见[归属和改动](data/external/README.md)。原创部分暂未指定统一再许可条款。

### English abstract

We screened 3,153 Bambu Studio configurations for PETG on a Bambu Lab A1, balancing predicted time and material across two flat beam thicknesses. Additional geometries tested roof support. Wall count, layer cooling, reference removal and sensitivity to geometric thresholds were examined separately. Reanalysis of published tensile and bending experiments exposed poor transfer of toolpath-based rankings across infill patterns at fixed density. The four choices are conditional starting points for physical tests. No specimens were printed in this study.
