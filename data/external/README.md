# 公开数据及署名

**来源**　Mana Saedan & Watcharapong Tachajapong (2026). *Dataset and Code for: Data-Driven Machine Learning for Uncertainty-Aware Strength Modeling in FDM Additive Manufacturing: A Probabilistic Framework for Reliability-Based Process Optimization of PETG Parts*, version v2-111-conditions, [Zenodo 10.5281/zenodo.22892999](https://doi.org/10.5281/zenodo.22892999). [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). [研究论文](https://doi.org/10.3390/jmmp10100411) §§2.2–2.4、表 1–3、附录 C。原作者未参与本项目，也未为本研究背书。

**改动**　`uts.csv` 仅将原始 `Raw-Data-Set.xlsx` 的 333 行转存为 UTF-8 CSV。保留原列名、数值和行序，省略 Excel 格式。工作簿 SHA-256 为 `88733576a9bcdc7bb1255d0e4fe6c47bf8deed7c3aa133d479cb132fa40ff4a4`。运行 `python src/import_external.py` 可重取，有本地工作簿时可把路径作为第一个参数。分析使用组均值，组内标准差按 n−1 计算。衍生表 `results/external_*.csv`、`results/transfer.csv` 和 `reconstructed.csv` 均需保留上述来源和变更说明。

|列|含义|数据口径|
|---|---|---|
|Exp / UTS|工艺组号 / 极限拉伸强度|同组同盘三件，MPa|
|OR|成形方向|X 平放、Y 侧放、Z 直立，依作者定义|
|SP / IP|表面图案 / 内部图案|分类变量|
|NT / LH / LW|喷嘴温度、层高、线宽系数|°C、mm、相对于 0.4 mm 喷嘴的倍率|
|WL / SL / ID|墙圈数、每侧实心层数、填充率|整数、整数、0–1 比例|
|VW / VI / VS|墙、填充、表面速度|mm/s|
|FL|作者的切片耗材字段|原值保留，不作长度或质量计价，不作为主模型输入|

**跨切片器重建**　`reconstructed.csv` 为本项目额外计算。仅取 X 和 Y 各 37 组，试样外形分别为 150 × 15 × 6 和 150 × 6 × 15 mm，X 轴为长边。按照源表指定的墙数、温度、层高、线宽、密度、图案和速度覆盖本地基准，采用 0.85 流量比及 Arachne。初层、表面设置参照仓库存档三个样本工程的参数。使用本仓库 A1 + Studio 模板，保留其余机器、冷却、流量上限和路径生成差异，不是 K1 Max + OrcaSlicer 打印路径复原。使用实际切出层数 × 标称层高作为重建厚度。直立试件长轴不在层面内，排除于该几何重建，仍参加 111 组统计。不得将重建系数换算成 A1 断裂载荷。
## 另两组公开结果

- **flexure.csv** 根据 D. V. Iacob、D. G. Zisopol、M. Minescu (2025), [Polymers 17, 1645，表 2](https://doi.org/10.3390/polym17121645) 的 PETG 子集重排。s1–s5 为弯曲强度 MPa。层高与密度的表头重命名，均值重新计算，省略再生料组。原文和本表数据均按 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) 署名。各件打印批次独立性不详，按组描述，不作装车推断。
- **src/evidence.py 的 contrasts 及 results/welch.csv** 根据 P. Košťál、D. R. Delgado Sobrino、R. Holubek、M. Matúšová (2025), *Effect of infill structure on mechanical properties of 3D printed components*, [J. Phys. Conf. Ser. 3153, 012008，表 1–2](https://doi.org/10.1088/1742-6596/3153/1/012008) 的均值与标准差二次计算。原文与衍生对照按 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) 署名。各组 n=3，按独立、近似正态及报道的 σ 为样本标准差计算 Welch 区间，未校正多重比较，原始舍入可能改变邻近零的端点。

## 希尔伯特曲线、网格及同机型旁证

- **lopes.csv** 由 L. Lopes、D. Reis、A. Paula Junior、M. Almeida (2023), *Influence of 3D Microstructure Pattern and Infill Density on the Mechanical and Thermal Properties of PET-G Filaments*, [Polymers 15, 2268](https://doi.org/10.3390/polym15102268)，图 5 及表 2 提取与重排。原文和衍生表按 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) 署名。图 5 的两组柱形在 PDF 第 7 页，0 与 25 kN 的网格线纵坐标约为 394.12 与 276.11 pt。将各柱顶线性换算为 kN。CSV 中小数位为检查提取过程保留，不代表实验分辨率。表 2 的 h/m³ 与 kg/m³ 为面板切片归一化估计。这张表仅取 25% 行。见 [digitize.py](../../src/digitize.py)，使用 PyMuPDF 2.2 读取出版 PDF。输入 SHA-256 为 137e96b7ec14cb0520f39039e641eebc8f6fe0011ac43883657244cf31074d44。重新下载的 PDF 若重新打包，须比对图号和刻度。
- **Purba_UTS 秩次与均值** 根据 A. S. Purba、N. F. P. Leksonowati、A. F. A. Santoso、Mutiarani、N. Pamungkas、W. Stefani、M. M. Manurung、N. H. Batubara (2025), *Effect of Infill Patterns on Tensile Strength and Production Efficiency in PETG 3D Printing*, [ICAE 2025，表 1–2](https://doi.org/10.2991/978-94-6463-982-7_24) 按表 1 的三个观测重新取算术平均、排序。有关原作及所引用的衍生内容须注意原作的 [CC BY-NC 4.0 非商业性许可](https://creativecommons.org/licenses/by-nc/4.0/)。未再分发该文插图、全文或完整原表。图案名称映射仅为同名比较。组内样本离散度差异较大，尤其是同心组。网格、三角形的均值与论文平均栏不完全相同，说明见[证据核查](../../docs/evidence.md)。
- **lopes_fig8.csv、lopes_panel.csv** 从同一版 Lopes 等论文的图 8 与表 2 读数。原作者、来源和 CC BY 4.0 授权同上。新增 5% 至 20% 两向弯曲柱高及上下极值、三种密度的板件时间与材料。用 [lopes_density.py](../../src/lopes_density.py) 在图 8 的两个坐标系分别拟合六条刻度线，按柱形两侧肩部读数并定位误差棒两端。用 0 和 25 kN 两点标尺独立复算，读数差小于 0.06 kN。该差只衡量标尺选择，不是试验不确定度。图形读取结果保留小数便于核对。在源码目录用 `python src/lopes_density.py --pdf <论文路径>` 对原始出版 PDF 逐项比对。默认只读归档表，额外安装 PyMuPDF 后才能重新提取。根据两张表和 25% 行生成 [弯曲对照](../../results/v2/lopes_density.csv)、[估时对照](../../results/v2/lopes_timing.csv)及[重绘图](../../assets/v2/lopes_density.svg)。

- **challenge.csv、challenge_predictions.csv、pattern_check.csv、lopes 结果表** 均为本研究的二次计算。前两项使用 Zenodo 111 组中的 74 组，后两项涉及上面注明的出版物。出处、许可和处理说明应随相关数据一同保留。所有原作者均未对本研究提供背书。

## 第二版的派生表

- P06 的工艺组数据另用于 data/v2/transfer_fea.csv、texture_external.csv 和 results/v2/transfer_*.csv。原数据、作者及 CC BY 4.0 同上。新增 A1 近似重建、三维有限元、沿丝方向敏感性、整组留出预测和按组重抽样。计算数值不是作者的实验观测。
- results/v2/tensile_literature.csv、patterns_external.csv、pattern_summary.csv 和 trends_external.csv 包含前述 P01、P03、P07、P08 的二次计算，以及 [L. Rihar 与 E. Hozdić，2026，Polymers 18, 654](https://doi.org/10.3390/polym18050654) 表 3 与 5 的未浸油、无碳纤维 PETG 子集（P12，[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)）。对原图案名作近似映射，将报告的均值和 SD 用于 t 区间、相对比值及图案秩相关。P08 使用表 1 三件的和及平方和恢复样本统计量，同时比较表 2 与正文的时间，遵循原作的 [CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/)。仅作非商业研究交流。图中点与误差棒由计算生成。
- P11 采用 [J. K. Azcaray 等，Applied Sciences 16, 9401](https://doi.org/10.3390/app16199401) 的平放试样方向模量和极限拉伸比作扰动，出自 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) 论文。材料本构、归一化、二次计算和结论由本项目给出。各文献作者未审阅或背书本研究。完整使用范围见[第二版证据说明](../../docs/v2-evidence.md)。
- P13 使用 [T. Liu、H. Wang、Y. Luo、Y. Wang、H. Li、B. Tan、Y. Pan 与 L. Liu，JIMME 1(1), 6，2026](https://doi.org/10.53941/jimme.2026.100006)，表 1、2、4，[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)。src/liu.py 另行录入工艺编码和统计量，换算单位、还原因素、计算相对质量、非支配组合和主效应均值、重绘图形。P04 的五个平均拉力见 [Menargues 等，Processes 13, 2733，第 3.6 节](https://doi.org/10.3390/pr13092733)，[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)。
