# 切片导出路径复核

使用 Bambu Studio 02.09.02.65 的同一可执行文件和同一份 A1 参数，保持床面中心位置，均不发送打印。默认从 `--slice 1 --export-3mf out.3mf` 读取 `Metadata/plate_1.gcode` 和盘面元数据。[官方参数说明](https://github.com/bambulab/BambuStudio/wiki/Command-Line-Usage)以及[对应实现](https://github.com/bambulab/BambuStudio/blob/7aff212e8ab491fb29065973e65de5e5fe0918b8/src/BambuStudio.cpp#L7607-L7628)还提供 `--outputdir` 输出目录。

## 薄梁的两种导出例外

6 mm 厚的两档参数（8 圈墙、1% 二维晶格，以及 3 圈墙、9% 三维蜂窝）在本机多次未能完成已切片 3MF 的封装，Windows 返回 3221225477。单独切片时仍出现同一现象。改为 `--arrange 0 --slice 1 --outputdir direct in.3mf`，退出码为 0，命令行结果报告成功，30 层完整，配置回读匹配，尾部有结束标志。采用这一路径的样本在 `integer.csv` 标记为 `direct_gcode`。没有更改几何、朝向、墙圈数、密度、图案、速度、流量或层数。无法把此现象推广到其他版本，也未确定程序内部原因。

[导出对照](../data/v2/transport.csv)含附近的 1%、2%、8%、9%、10%、50% 和一个 100% 对照。九组同输入的两条导出路径，估时、用量、整份 G-code 的 SHA-256、抽取的走线和网格摘要全部相同。常规 3MF 记录了传统延时摄影不可用的提示，直接切片的 `warning_message` 为空。两字段单独保存。两组原出错条件各自重复直接导出两次也得到相同的 G-code。二维晶格用时 2,086 s、用料 14.88 g，三维蜂窝用时 1,982 s、用料 13.03 g。复核脚本是 [verify_transport.py](../src/verify_transport.py)。

## 方板边界

等厚封闭方板比较已完成 56 个单元，包括边长 160 mm、高 12 mm 的满填希尔伯特。另有[9 个封闭满填对照](../results/v2/blocks_high.csv)，统一 6 圈墙，比较直线、同心与希尔伯特，分别在 40 × 40 × 20、160 × 80 × 12、160 × 160 × 40 mm 上完成。

厚块希尔伯特在早期封装导出及直接导出中触发了执行时间或内存保护。随后只限制新启动的 CLI 子进程的 Windows 工作集，保留虚拟内存和可用内存保护，完成了同配置直接导出。该项没有成功封装版供逐字节对照。对直接导出的 200 层 G-code，表头的 `4d 7h 49m 28s` 和结果文件的 373,768 秒一致，耗材 1,198.48 g。所有 9 项逐一复核配置、实际输出摘要、总时长、耗材、D99 和最大缺口。厚块希尔伯特的[记录](../data/v2/blocks_high.csv)标有 `direct_gcode`。这些数字源于独立切片，不能当作实物工时或抗裂阈值。

直接输出代码见 [block_reference.py](../src/block_reference.py) 与 [direct_output.py](../src/direct_output.py)。[block_study.py](../src/block_study.py) 在完整模式使用该配置并复核，在离线模式读入公开的 9 行摘要。
