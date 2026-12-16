# 五档研究的复现方法

本页对应 v2.0.0。第一版固定在 [v1.0.0](https://github.com/Icather/petg-infill-study/tree/v1.0.0)。所有命令从独立工作副本的仓库根目录启动，实际打印与破坏试验不在代码执行范围内。归档内不含私人模型、原始 G-code、机器账号或商业程序。试验表为空白，实测数据请另存，以免重算覆盖。

|想核对的内容|所需输入|做法|
|---|---|---|
|五档选择、曲线、同指标匹配及统计|仓库内 CSV，CPU|A|
|六个典型的完整梁网格及力学结果|仓库内 NPZ，CPU|B|
|全部主试样、专用密度对照的原网格和基本响应|可选分卷、支持 CUDA 的设备|C|
|从头生成 3MF、切片、体素、模型扰动和统计|匹配的 Studio、GPU、CalculiX|D|

## A　用归档表离线重算

参考环境为 Windows 和 CPython 3.13.15。以下使用 PowerShell。安装依赖需联网或预先下载 wheel。程序用断言执行大量交叉检查，不要使用 `-O` 或设置 `PYTHONOPTIMIZE`。

```powershell
git clone --branch v2.0.0 --depth 1 https://github.com/Icather/petg-infill-study.git
Set-Location -LiteralPath petg-infill-study
$env:PYTHONIOENCODING = 'utf-8'
py -3.13 -m venv .venv
$python = '.\.venv\Scripts\python.exe'
& $python -m pip install -r requirements-v2.txt
& $python src/reproduce_v2.py --plan
& $python src/reproduce_v2.py
& $python -m unittest discover -s tests
git diff --stat
```

默认流程先重算第一版，再从 [归档表](../data/v2/)读出全部已收敛的响应，拼接两种梁厚，重算筛选、所有图、[结果表](../results/v2/)与[离线页](strength.html)，最后执行 [audit_v2.py](../src/audit_v2.py) 和 [tests_v2](../tests_v2/)。工作副本里已有第一版的发布结果时可用 `--no-v1`。单步例如 `--start ablate_v2 --through ablate_v2`，前置输出必须已生成。用 `--plan` 查看依赖顺序。

重建纸面版及浏览器交互检查需要支持中文的浏览器。参考环境使用已安装的 Microsoft Edge 与微软雅黑。Linux 上另装 CJK 字体，使用 `python -m playwright install chromium`，并把 `--channel msedge` 改为 `--channel chromium`。字形度量不同可能触发排版检查。

```powershell
& $python -m pip install -r requirements-v2-report.txt
& $python src/reproduce_v2.py --start paper_v2 --render --channel msedge
```

[浏览器验收](../src/browser_v2.py)使用离线本地页面。PDF 检查页面大小、数量、文字提取、表格与图形越界。浏览器生成的创建时间、内部对象号与字体子集可能不同，不以复印的 PDF 文件哈希是否相同判断力学复现。CSV 结果以数值、主键、未选中原因和入选参数为主。

## B　不用显卡的力学复核

仓库内嵌 [六个可计算的例子](../data/v2/sample/voxel/)。两种厚度分别提供六圈满填同心、六圈满填希尔伯特及六圈 25% 网格。用独立 CPU 实现重算，与主求解器的广义刚度、等效应力及正主应力分位数比较。首次运行需要编译 Numba 内核。

```powershell
& $python src/demo_v2.py --check-only
& $python src/demo_v2.py --threads 4 --case thin_w6_d100_concentric_r1
& $python src/demo_v2.py --threads 4 --all
```

省略 `--all` 和 `--case` 时只求解首个例子。`--check-only` 仅检查六个样本的形状及哈希。演示脚本以相对差 0.5% 为报错阈值，完整交叉核验观察到的数值另见 [cpu_comparison.csv](../results/v2/cpu_comparison.csv)。模型近似误差和真实材料的离散性不由这个阈值给出。

## C　从可选分卷重算主网格

[发布附件](https://github.com/Icather/petg-infill-study/releases/tag/v2.0.0)中 `PETG-voxels-w1.zip` 至 `PETG-voxels-w8.zip` 各自独立。文件名中的数字是墙圈数。每份有 4,368 个主切片和 198 个专用密度对照，共 4,566 个网格。只校验一个例子时仅下载对应墙数的包。使用附件 SHA-256 及每个网格的 `encoded_sha256` 双重校核。不要把 ZIP 文件解压至代码目录。

```powershell
$archives = Join-Path (Split-Path -Parent $PWD.Path) 'PETG-archives'
$cache = Join-Path (Split-Path -Parent $PWD.Path) 'PETG-mesh'
& $python src/geometry_pack.py $archives --walls 6 --case beam_w6_d100_hilbertcurve_r1
& $python src/geometry_pack.py $archives --walls 6 --case beam_w6_d100_concentric_r1 --restore $cache
```

每包采用 ZIP 容器，`index.csv` 标明样本所在块。每 24 个样本组成一个 Zstandard 帧，末帧可不足 24 个。先低高字节拆分以便无损压缩，原始顺序及恢复见 [geometry_pack.py](../src/geometry_pack.py)。校验时按本地生成的完整清单读取，不按压缩包内的任意文件名写盘。`--coupled` 可在单例操作中指定 Locked Zag 专用密度组。完整恢复约有 36,528 个文件，不含新算的缓存。

参考 GPU 为 GeForce RTX 4080 Laptop，显存 12 GB，使用 CuPy 与 CUDA 12.x，需兼容驱动。全量 GPU 求解会持续占用显卡。`--jobs` 只调节部分切片与几何阶段的进程数。以下命令在新缓存下实际重新求解全部网格和相应实心基准。

```powershell
& $python -m pip install -r requirements-gpu.txt
& $python src/reproduce_v2.py --mode mesh --archives $archives --cache $cache --plan
& $python src/reproduce_v2.py --mode mesh --archives $archives --cache $cache
```

本模式重算两种主载荷与张开统计，再由归档中的扰动、额外封顶、预裂、异形与文献数据生成结果。分卷只保存主网格的标量材料分布，不能重建工具路径先后、方向矩、其他网格、表面刀路和外部模型。若新的计算环境改变优化过程中要复核的候选，复核会明确失败。此时请用 D 重新生成相关输入，不可把缺失数据视为通过。

## D　从同一软件版本的切片开始

参考版本为 [Bambu Studio 02.09.02.65](https://github.com/bambulab/BambuStudio/releases/tag/v02.09.02.65)。需本地安装程序及其资源、[工艺完整性校验](../config/)、可运行的 CalculiX 2.23 和 C 节的 GPU 依赖。指定程序的实际绝对路径。无需登录打印机。大作业可能需要数十 GB 的磁盘空间和长时间计算。原始文件、缓存及临时路径都在仓库之外。先用空白工作副本与空缓存，避免混用旧配置。

```powershell
$studio = Read-Host 'bambu-studio.exe 完整路径'
$ccx = Read-Host 'CalculiX 2.23 的 ccx.exe 完整路径'
$fullCache = Join-Path (Split-Path -Parent $PWD.Path) 'PETG-raw'
& $python src/reproduce_v2.py --mode full --exe $studio --ccx $ccx --cache $fullCache --jobs 2 --plan
& $python src/reproduce_v2.py --mode full --exe $studio --ccx $ccx --cache $fullCache --jobs 2
```

1. [第一版](reproduce.md)离线 CLI 在床面中心生成各几何，记录完整时间和耗材。使用 `--original` 指向已有的同版本第一版缓存时，可合并 `--no-v1` 使用。外部工艺的原始切片默认在第一版缓存下的 `transfer` 目录。
2. 主试验先补高密度，再按 2–8 圈和 1 圈两条分支补全整数密度。另处理 Locked Zag。两组薄梁直接读取官方 CLI 的 G-code 导出，详见[导出路径验证](v2-transport.md)。原始路径及可重放的网格用不同摘要标识。
3. GPU 分支分别算主矩阵、整数扩展、单墙及两个专用设置批次。检查模型标识、网格哈希、残差和实心对照。同一个模型未收敛时不能视作合格。
4. [大尺寸满填对照](../src/block_study.py)检查三种几何、三个图案。最大厚块的希尔伯特路径会占用较大虚拟内存和磁盘。Windows 下只对新建的切片子进程限制工作集。若触发资源阈值，会报告未完成并保留已有缓存。详见[直接导出核对](v2-transport.md)。A、C 模式使用归档的 9 项数据。
5. 优选、跨模型复核和额外封顶按候选补算。比较三种宽面，并求取形状、方向、预裂及独立 CPU 复核。最后按 A 中相同的统计流程作图及验证。
5. 每个阶段打印耗时。中断后保留已完成的工件，查明原因后由 `--start` 加阶段名恢复。版本、网格、材料参数或代码变化应使用新缓存。不要跨不同源码行尾格式混用缓存，`.gitattributes` 指明了仓库的换行约定。

## 结果与复算不一致时

- 先查图案代码和主键。同一个名称在主设置和专用密度分支中可重复，必须分别比对。满填拒绝记录属于软件适用范围。
- 先检查 [audit.csv](../results/v2/audit.csv)，再检查解算残差、`encoded_sha256` 和 `paths_sha256`。若只有整份 G-code 摘要不同，应继续比较实际挤出命令、图案、时间、质量和元数据。
- 优选时以全精度逐项比较。展示百分比的四舍五入、排序方法和统计定义会影响肉眼判读。用 [guard_checks.csv](../results/v2/guard_checks.csv) 和 [resistant.csv](../results/v2/resistant.csv) 回查最窄余量和成本最低值，勿将两个不同强度指标当作同一单位。
- 外部文献数据的许可与改动见 [出处说明](../data/external/README.md)。没有随仓库提供第三方 PDF 全文。

重新切片时请用 Git 克隆。第一版的路径提取脚本按文件原始字节留存指纹，仓库通过 `.gitattributes` 固定换行。若下载第三方重打包的源码或在编辑器中统一换行，先比较脚本哈希。不要通过忽略哈希检查复用旧缓存。
