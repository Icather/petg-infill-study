# 复现与校验

每个命令从仓库根目录执行。脚本不连接打印机。除重新下载公开数据、安装依赖和获取本仓库外，分析与报告可以在离线环境运行。以下示例采用 Windows、PowerShell、Python 3.13.15。机器上需要已有可用的 Python 3.13。不要带 `-O`，因为校核使用 Python 断言。请在独立工作副本执行，程序会重写派生表、交互页和空白试验表。实测值另存。

## A　仅重算统计和交互页

```powershell
git clone https://github.com/Icather/petg-infill-study.git
Set-Location petg-infill-study
git switch --detach v1.0.0
$env:PYTHONIOENCODING='utf-8'
$env:OPENBLAS_NUM_THREADS='1'
py -3.13 -m venv .venv
$python = ".\.venv\Scripts\python.exe"
& $python -m pip install -r requirements.txt
& $python src/reproduce.py
& $python -m unittest discover -s tests -v
git diff --stat
```

已存档的输入是 `data/slice/` 中的切片记录与路径统计、`data/external/` 中的公开数据及文献提取量。以上步骤不需要 Studio 或浏览器。程序重新计算全因子对比、成本排序、方向和补点检查、公开数据交叉验证、R2 前沿与消融、先导顺序和离线交互页，再运行单元测试。D99 和封顶弧长的原始取样、曲线图数字化、软件原始秒数与 G-code 完整性必须按下面相应步骤重做。跨平台的浮点舍入可能不同。先对照 [final.csv](../results/final.csv) 和 [frontier.csv](../results/frontier.csv)，再逐项定位。

## B　重建 PDF 与浏览器核查

```powershell
& $python -m pip install -r requirements-report.txt
& $python src/reproduce.py --render --channel msedge
```

本次使用 Windows 上的 Edge 和中文字体。在无 Edge 的环境可先执行 `& $python -m playwright install chromium`，运行时省略 `--channel msedge`。报告排版会检查页脚空间与横向溢出。如无法通过请先检查浏览器版本和中文字体。PDF 中的生成时间、嵌入字体和文件哈希可能不同。单独检查交互可执行 `& $python src/verify_browser.py --channel msedge`。页面由本地 HTML 打开，覆盖 960 种两梁选项、四档附加检查、8 种底面与密度组合、墙数及冷却对照和四种视口宽度。

## C　少量新切片

仅在有匹配软件和本地模板时使用。`$studio` 应为本机实际可执行文件，示例为一种安装路径。请单独核对版本和 SHA-256。缓存放在仓库之外。选择一个从未使用过的目录会做全新复切。

```powershell
$studio = "C:\Program Files\Bambu Studio\bambu-studio.exe"
Get-FileHash -Algorithm SHA256 -LiteralPath $studio
& $python src/check_selected.py --exe $studio --cache "..\selected-cache"
```

对四档首选的 12 mm、6 mm 长梁及封闭大方块共 12 项，比较切片输入哈希、时间、用料、两梁路径摘要与分箱指标、首层封顶弧长、大方块 D99。显示新切与缓存命中数。这 12 项是独立复核，不增加设计样本量。条件不一致时会保留错误并退出。不同时间重新生成 G-code，头部元数据可变，切勿把完整文件摘要不同直接当作挤出路径变化。

## D　从头复切整个设计

```powershell
& $python src/reproduce.py --exe $studio --cache "..\study-cache" --jobs 1
& $python src/audit_cache.py --cache "..\study-cache"
```

- Bambu Studio 02.09.02.65 的 Windows 可执行文件 SHA-256 为 `3701d9c0fc8004943227927427008a8d84286b43dfaeba694c124bfe6e003129`。本项目复现该版本，不对其他版本的图案、速度或估时一致性作保证。参阅 [Bambu Studio 上游项目](https://github.com/bambulab/BambuStudio)和[输入参数](../config/a1.json)。脚本从安装目录展开模板并验证哈希，不要求登录或调用用户工程。
- `slice_cases.py` 构造仅含长方体的临时 3MF，按热床中心放置，调用 Studio CLI 离线导出，回读工艺与层数后提取预测值。缓存中保留压缩 G-code 与元数据，仅用于解析，勿发送打印。初始配置由离线工程设置整理，剔除用户信息，运动模板只按相对位置和哈希引用。
- 归档运行按作业编号去重后有 6,930 项。基准负载约 3 GiB 持久缓存，另需临时空间和充足内存。`--jobs` 只控制部分阶段，大件串行。资源中断后同命令可复用已完成项。若配置、程序版本、几何或提取方案发生变化，请用另一工作副本和新的缓存目录，不要复用旧作业。
- 部分大件首次触发内存保护。Windows 可用内存不足 12 GiB 时，脚本对指定高资源任务的新建 CLI 子进程用 [SetProcessWorkingSetSizeEx](https://learn.microsoft.com/en-us/windows/win32/api/memoryapi/nf-memoryapi-setprocessworkingsetsizeex) 将驻留工作集上限设为 2 GiB。内存紧张时该子进程暂缓，未修改其他进程和系统设置。虚拟内存用量可能高得多。保留 300 秒超时及可用内存下限检查。
- 完整重切的 `audit_cache.py` 核对**同次执行**输出与本机缓存的 SHA-256，并检查 74 项公开工艺重建的缓存。新旧执行间比较应以时间、质量、工艺和挤出路径摘要为准。仓库仅收录参数、摘要及分析所需的派生量，未放入原 G-code、3MF、机器标识或商用软件二进制。

## E　复核论文来源

- [逐件数据与署名](../data/external/README.md)列出论文、许可、转换和 SHA-256。`& $python src/import_external.py` 获取指定 Zenodo 工作簿，校验后重建 `uts.csv`。已有原工作簿时可传本地路径作为位置参数。
- 使用 PyMuPDF 2.2 和 [Lopes 等原始 PDF](https://doi.org/10.3390/polym15102268) 时，`& $python src/digitize.py "paper.pdf"` 重建文献图 5 与表 2 的对应行。下载版本若版面不同应先人工核对，程序只适用于该出版版面。其他论文的表格提取位置见[证据核查](evidence.md)。
- 早期方案、方向检查、加密规则、宽顶复核、参照与冷却消融各自保留时间顺序。各阶段文字按当时可见的信息编写。最终建议使用 [R2 规则](final-rule.md)。仓库的提交顺序可核对内部过程，未进行第三方预注册。
