# 复算 v2.0.1 四档修订

下载 [v2.0.1 源码](https://github.com/Icather/petg-infill-study/archive/refs/tags/v2.0.1.zip)，解压后从仓库根目录运行。以下命令使用 Python 3.13。请在独立副本中运行，脚本会覆盖生成的结果表、图与试验空表。实测记录请另存。

## 复算已归档的数字和排名

先运行 `python -m venv .venv`，激活虚拟环境后执行以下命令。无需切片器、GPU 或打印机。请保留 Python 断言。

```sh
python -m pip install -r requirements-v2.txt
python src/snapshot_v2.py
python src/spacing.py
python -m unittest discover -s tests_v2
```

1. [原始筛选](../src/snapshot_v2.py)用冻结的切片与力学记录核对对照、网格标识、残差与 3,844 个厚薄配对。重建五档成本筛选、同门槛散点图、异形件对照与试验表。达标数依次为 3,623、2,246、1,570、408、0。详见[判据](v2-data.md)。
2. [间距复算](../src/spacing.py)从刚度和局部应力记录另算 60 项指标，逐行对照主表中的 40 项和五个达标标记，重做间距排名、规则变更、预设摘要、CPU 比较及 17 套模型的次序检查。生成 `results/v2/spacing_*.csv` 和 [间距图](../assets/v2/spacing.svg)。[修订报告](v2-spacing.md)解释指标含义。
3. [回归测试](../tests_v2/test_spacing.py)另用逐行标量计算核对全部候选的误差与排序，检查负位置、退化端点、重复记录、并列与倒序。运行整个测试目录还会覆盖原力学与筛选测试。

## 重建四份工艺文件

```sh
python src/spacing_profiles.py ../petg-profiles
```

[生成器](../src/spacing_profiles.py)从 [A1 参数](../config/a1.json)和[工艺字段列表](../config/a1_process_keys.txt)构造四个 JSON 及 ZIP。请使用仓库外的空目录。每个 JSON 的 SHA-256 见[预设试切记录](../data/v2/spacing_profiles.csv)。ZIP 压缩库版本可能影响压缩字节，先逐文件比较。

## 可选的重新切片与重新求解

以下步骤耗时远高于表格复算。先安装与归档相同的 Bambu Studio 02.09.02.65，并把示意路径替换为本机可执行文件。选用新的外部缓存目录。命令只生成本地文件。预设检查故意先给工程设置其他参数，再加载 JSON 核对生效值、挤出路径、秒数和克重。

```sh
python src/spacing_profiles.py ../petg-profiles --exe "/path/to/bambu-studio.exe"
python src/spacing_check.py --cache ../petg-check --exe "/path/to/bambu-studio.exe"
python src/spacing_check.py --cache ../petg-check --cpu
python src/spacing_cpu_extra.py --cache ../petg-check
```

[主复核](../src/spacing_check.py)重新切片 10 个工艺 × 2 种厚度，核对已有路径和体素摘要。CPU 先求解原七个工艺，[补充脚本](../src/spacing_cpu_extra.py)计算其余三个。主机内存带宽有限时建议顺序运行。另有兼容 NVIDIA CUDA 12 的环境时，可以继续执行以下命令。GPU 步骤依赖前面重新切片产生的缓存。

```sh
python -m pip install -r requirements-gpu.txt
python src/spacing_check.py --cache ../petg-check --gpu
python src/spacing.py
```

每个变体的每种厚度含 10 个工艺与 1 个理想实心对照，共 374 行。核对收敛、相对误差和排序。不同硬件的末位浮点数可有差异。归档复算与重新求解请分目录进行，便于保留初始数据。

## 原始资料

[v2.0.0 附件](https://github.com/Icather/petg-infill-study/releases/tag/v2.0.0)中按墙数分开的 8 个网格压缩包为可选扩展，含未完成力学计算的几何。上述步骤均无需下载。外部试验见[来源与改动](../data/external/README.md)。第一版保留[原复算说明](reproduce.md)。

仓库保留研究过程代码和未完成的全矩阵计划。`reproduce_v2.py`、`paper_v2.py` 等全量流程需要本版没有生成的完整求解表。本次归档复算使用上方两个入口。
