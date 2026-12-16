# 证据的用途与边界

## 软件行为

本项目固定 [Bambu Studio v02.09.02.65](https://github.com/bambulab/BambuStudio/releases/tag/v02.09.02.65)，源码定位使用标签所指提交 `7aff212e8ab491fb29065973e65de5e5fe0918b8`。Windows 切片程序 SHA-256 为 `3701d9c0fc8004943227927427008a8d84286b43dfaeba694c124bfe6e003129`（十六进制大小写等价）。[A1 模板](../config/a1.json)中内实心和稀疏图案分别配置。中文“直线”是 `zig-zag`，另有 `zigzag` 对应 Zig Zag，“线”是 `line`。

- [稀疏候选](https://github.com/bambulab/BambuStudio/blob/7aff212e8ab491fb29065973e65de5e5fe0918b8/src/libslic3r/PrintConfig.cpp#L3979-L4005)有 22 种。[100% 的参数检查](https://github.com/bambulab/BambuStudio/blob/7aff212e8ab491fb29065973e65de5e5fe0918b8/src/libslic3r/PrintConfig.cpp#L11193-L11198)要求图案也在[顶面图案枚举](https://github.com/bambulab/BambuStudio/blob/7aff212e8ab491fb29065973e65de5e5fe0918b8/src/libslic3r/PrintConfig.cpp#L2896-L2909)中。交集为同心、直线、直线排列、希尔伯特曲线、阿基米德螺旋和八角螺旋。与逐个 [CLI 请求](../data/v2/dense.csv)相符。失败项记录同一请求的两次拒绝。100% 不是在结果表中一律改成直线。读取内部稀疏层后还比对了路径与体素散列。
- Locked Zag 的[表皮、骨架密度来源](https://github.com/bambulab/BambuStudio/blob/7aff212e8ab491fb29065973e65de5e5fe0918b8/src/libslic3r/Fill/Fill.cpp#L405-L419)和[生成路径的代码](https://github.com/bambulab/BambuStudio/blob/7aff212e8ab491fb29065973e65de5e5fe0918b8/src/libslic3r/Fill/FillRectilinear.cpp#L3894-L3968)分别读取专用密度。主实验只动普通稀疏密度，两项均为 100%。在看到多档相同路径之后，增加 `skin_infill_density`、`skeleton_infill_density` 和 `sparse_infill_density` 三者同步为 1% 至 99% 的补充实验，固定表皮深度 2 mm、锁合深度 1 mm、表皮 Cross Zag、骨架 Zig Zag。独立使用 8 个墙数（含新增一圈）、2 种厚度。其结果用于辨识滑块含义，主实验保持不变。
- 墙、实心层与准备开销会稀释时间差。零密度封闭梁保留相同墙、层和外形，扣减后的时间仍含空移、封顶模式及冷却变化。由于顶层跨空太长，这些空壳不应实际打印。另用 [v1 的开口墙数试验](../results/walls.csv)分离面积效应。监测和说明仅适用于指定软件、机器、材料与模板。

## 模型参考

|编号|原始研究或资料|本研究采用与未采用的部分|
|---|---|---|
|P09|Rivet 等，[Additive Manufacturing 61, 103348](https://doi.org/10.1016/j.addma.2022.103348)，[作者公开全文](https://cervera.rmee.upc.edu/papers/2023-ADDMAN-Gcode_driven.pdf)|从 G-code 构建力学网格有研究先例。其分区、最短路和 Tsai–Wu 方法不同，原论文的实验验证不转移至本项目。|
|P10|Mercado-Colmenero 等，[Polymers 12, 2202](https://doi.org/10.3390/polym12102202)|PETG 弹性模拟采用 ν=0.38 的先例。原研究为压缩问题，未借用其强度或模量。|
|P11|Azcaray 等，[Applied Sciences 16, 9401](https://doi.org/10.3390/app16199401)，第 2 节、拉伸结果与讨论|另一项 ν=0.38 假设的先例。相同平放方向下，改变面内路径，实测极限拉伸均值为 41.68 和 12.26 MPa。只用比值和模量比作[方向扰动](v2-direction-plan.md)，不同于 Z 层间拉伸。|
|P12|Rihar 与 Hozdić，[Polymers 18, 654](https://doi.org/10.3390/polym18050654)，表 3、5|只取未浸油、无碳纤维的 PETG。0° 直线 30%、60%、100% 拉伸均值为 16.99、19.10、31.35 MPa，各 n=3。FlashPrint 和 Adventurer 4，实际角度不同。仅比较密度趋势和名义同名图案的排序。|
|T01|拓竹，[PETG Basic 技术数据表 V3.0](https://store.bblcdn.com/s7/default/696ec1d873084d049c735f3defc4610c/Bambu_PETG_Basic_Technical_Data_Sheet.pdf)|X1 Carbon、255 °C、150 mm/s、70 °C、100% 试样。XY/Z 拉伸为 51±1 与 35±6 MPa，弯曲为 75±3 与 56±4 MPa。其 XY/Z 拉伸比只作层向惩罚敏感性。没有同批原料无孔试样的破坏试验，不能把 51 MPa 当理论上限。|
|数值复核|CalculiX [C3D8 单元说明](https://web.mit.edu/calculix_v2.7/CalculiX/ccx_2.7/doc/ccx/node26.html)、[节点输出说明](https://web.mit.edu/calculix_v2.7/CalculiX/ccx_2.7/doc/ccx/node226.html)|文档用于核对全积分、反力输出规则。实际独立复算使用 2.23，记录在 [solver_check.csv](../data/v2/solver_check.csv)。|

## 有实测强度的比较

- [P08 · Purba 等](https://doi.org/10.2991/978-94-6463-982-7_24) 使用 A1、0.4 mm 喷嘴、0.2 mm 层高、30% 填充，每图案三件。依据表 1 的逐件值重算均值、样本标准差和 t 区间。时间首选表 2，其中网格、三角形、线分别为 118、119、119 min，正文第 3.2 节 却为 139、146、137 min。保留两列，避免从一分钟的差异得出速度胜负。原文第 2 节对时间来源的描述包含切片估算，本项目不称其为实机秒表测时。试样几何和生产计量口径也有差异。时间、试验应力只在原研究内配对。
- [P03 · Lopes 等](https://doi.org/10.3390/polym15102268) 使用 1.2 mm 喷嘴、0.60 mm 层高。图 5 的两方向三点弯破坏力从出版 PDF 柱高提取，表 2 时间为另一个面板切片折算的 h/m³。只比较图案排序，面板时间不能当折断试样逐件计时。Stars 不映射到本项目图案。
- [P01 · Košťál 等](https://doi.org/10.1088/1742-6596/3153/1/012008) 提供 15%、30% PETG 拉伸组均值。[P07 · Iacob 等](https://doi.org/10.3390/polym17121645) 提供直线填充的三点弯曲强度，取 0.2 mm 层高无再生料的 50%、75%、100%。同研究内用最高密度作分母，另与项目对应图案的比值对照。处理遇到术语差异时用近似映射，不声称切片路径相同。
- [P06 · Saedan 与 Tachajapong 论文](https://doi.org/10.3390/jmmp10100411)及[数据](https://doi.org/10.5281/zenodo.22892999)共 111 组、333 个观测。X、Y 各保留 37 组，每组三件一起留出。Z 直立不符合本次两端加载模型。详见[验证计划](v2-validation-plan.md)、[数据授权与提取](../data/external/README.md)。使用工艺组作为抽样单位，按方向分别从 n 组有放回重抽 n 组，共 10,000 次，种子 20261216。相关系数取百分位区间。配对误差差值区间固定留出预测后按工艺组重抽，未重复训练，不能覆盖训练过程不确定性。各留出折训练集重叠，区间仅描述对现有组的敏感性。

[第一版证据审查](evidence.md)保留文献完整出处、原始口径冲突及局限。作者未参与本项目。测得 MPa、破坏力 kN、切片分钟与仿真 S 分别记录。没有用切片时间去配另一台机器或另一试样的强度拟合一个统一模型。
