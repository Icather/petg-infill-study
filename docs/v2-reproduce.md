# 复算已发表的 v2.0.0 数据

下载 [v2.0.0 源码](https://github.com/Icather/petg-infill-study/archive/refs/tags/v2.0.0.zip)，解压后从仓库根目录运行。只需 CPU。以下命令使用 Python 3.13，在独立副本中覆盖生成的结果表、图与试验空表。实测记录请另存。

```sh
python -m venv .venv
```

激活虚拟环境后运行以下两条命令。

```sh
python -m pip install -r requirements-v2.txt
python src/snapshot_v2.py
```

[结题脚本](../src/snapshot_v2.py)仅使用已经完成的切片与力学记录。核对两个对照、网格标识、残差、3,844 个厚薄配对，然后重建五档筛选、同门槛散点图、异形件对照、试验表。五档达标数依次为 3,623、2,246、1,570、408、0。见[判据](v2-data.md)。发布包中的原始求解记录已冻结，复算不调用 GPU 或打印机。

[附件](https://github.com/Icather/petg-infill-study/releases/tag/v2.0.0)中按墙数分开的 8 个网格压缩包为可选扩展，含未完成力学计算的几何。仅查结论和复算表格无需下载。外部试验见[来源与改动](../data/external/README.md)。第一版独立保留[原复算说明](reproduce.md)。

仓库也保留研究过程代码和未完成的全矩阵计划。`reproduce_v2.py`、`paper_v2.py` 等全量流程需要本版没有生成的完整求解表，不是这次发布的复算入口。
