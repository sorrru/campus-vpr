# 方向 D｜候选融合、两阶段级联验证、可靠性提示与校园地图系统

本目录负责将候选检索结果转为地点预测，并提供地图回放、照片上传、错误分析和实验复算。请保留同一仓库中的 `direction-a`、`direction-b`、`direction-c`。Windows 用户可双击 [start-windows.bat](start-windows.bat)，仅回放请在仓库根目录运行 `python direction-d/start.py --replay`。

[实验结果页说明](V3.md) · [分工交接与答辩案例](HANDOFF.md) · [跨视角结果](results/cross_summary.csv) · [CPU 耗时](results/benchmark/summary.csv)

![校园视觉定位系统，河东餐厅的低分差加权兜底](screenshots/P06_C_front.jpg)

## 核心结果

同一批 120 张查询，含白天和傍晚各 60 张。下表记录地点命中数。E3 采用全量匹配数重排，作为计算成本的额外对照。

| 模型与图库 | E0 首位 | E6 按需几何 | Cascade 级联 | E3 全量匹配 | 级联局部调用 |
| --- | ---: | ---: | ---: | ---: | ---: |
| DINOv2 完整 | 120 | 120 | 120 | 119 | 29 |
| ResNet50 完整 | 110 | 116 | 117 | 117 | 25 |
| DINOv2 跨视角 | 111 | 114 | 114 | 117 | 24 |
| ResNet50 跨视角 | 100 | 104 | 103 | 109 | 24 |

完整库 ResNet50 的级联与 E3 逐图结果一致。跨视角下，加权兜底让 ResNet50 的 `P06_C_front` 从正确的 P06 变为 P09。实际部署需结合视角变化判断复核策略的适用范围。

## 系统截图与高清插图

| 页面 | 实际记录 |
| --- | --- |
| 视觉定位 | [图书馆等权误判](screenshots/P05_B_front.jpg) · [河东餐厅加权兜底](screenshots/P06_C_front.jpg) · [钟楼实时上传](screenshots/clocktower-extra.jpg) |
| 融合与重排 | [化学馆跨视角几何纠错](screenshots/fusion.jpg) · [河东餐厅跨视角误改](screenshots/cross-failure.jpg) |
| 实验结果 | [完整库](screenshots/results.jpg) · [跨视角库](screenshots/cross.jpg) · [参数敏感性](screenshots/parameters.jpg) · [CPU 耗时](screenshots/cpu.jpg) |

五张 3200 × 1800 插图可用于课程报告和答辩。

1. [完整库六策略对照](figures/fusion_comparison.png)
2. [分差与风险覆盖率](figures/risk_coverage.png)
3. [空间误判与加权案例](figures/spatial_and_case.png)
4. [跨视角结果与 CPU 计算成本](figures/cross_and_cpu.png)
5. [温度和候选数敏感性](figures/sensitivity.png)

## 复算双模型融合、级联验证与生成插图

```sh
python direction-d/evaluate.py
python direction-d/make_figures.py
python -m unittest discover -s direction-d -v
```

`evaluate.py` 仅依赖 Python 标准库，测试另需 Pillow，`make_figures.py` 需 Pillow 和中文字体（支持微软雅黑、Linux Noto Sans CJK 或环境变量 CAMPUS_FONT）。程序读取 A 的 [images.csv](../direction-a/images.csv) 与 [places.csv](../direction-a/places.csv)，对齐 B 的 [DINOv2 正式候选](../direction-b/campus-20/candidates.csv)、[五折按需几何重排结果](../direction-b/optimization/results/predictions.csv) 以及 C 的 [ResNet50 正式候选](../direction-c/results/resnet50/campus-20/candidates.csv) 与双模型 `to_D.csv` 首位核对表。

共对比六种检索与融合策略（温度参数预先固定为 $\tau = 0.05$，分差阈值复用五折第 20 百分位，地点五折内部验证，另列探索性敏感性分析）：

1. **Top-1 首选（`E0`）**：直接采用余弦相似度第 1 名参考图的所属地点。
2. **Top-5 等权投票（`E1`）**：前 5 张参考图每张 1 票，并列时取最早出现者。
3. **Top-5 相似度加权投票（`E2`）**：按 $S(p) = \sum_{i=1}^{5} \mathbf{1}(p_i = p)\exp((s_i - s_{\max}) / 0.05)$ 累加地点权重。
4. **分差自适应候选融合（`Adaptive`）**：记首位与最高分异地点的余弦分差为 $\Delta$。$\Delta > \tau_{\text{gap}}$ 时保留 Top-1，$\Delta \le \tau_{\text{gap}}$ 时启用 `E2`。
5. **按需几何验证（`E6`）**：$\Delta \le \tau_{\text{gap}}$ 时对前 3 张候选执行 SIFT + RANSAC 单应矩阵重排，无局部支撑时退回 `E0`。
6. **几何优先 + 加权兜底级联（`Cascade`）**：$\Delta > \tau_{\text{gap}}$ 时直接输出 Top-1；$\Delta \le \tau_{\text{gap}}$ 时优先采纳通过 RANSAC 内点检验的几何重排结果；**当前三候选均无有效局部支撑时，自动切换至 `E2` 多视角加权投票兜底**（ResNet50 完整库与全量 E3 同为 **97.50%**，相对 E0 零新增误判）。

输出文件位于 `direction-d/results/`：

- [fusion_summary.csv](results/fusion_summary.csv)、[fusion_predictions.csv](results/fusion_predictions.csv)、[fusion_cases.csv](results/fusion_cases.csv)：双模型 240 条查询六种策略汇总与逐图明细。
- [risk_coverage.csv](results/risk_coverage.csv)：按分差 $\Delta$ 从高到低排序的选择性风险–覆盖率曲线数据。
- [spatial_confusion.csv](results/spatial_confusion.csv)：同路线与跨路线误判数及底图像素偏移，未推断误判的建筑学原因。
- [summary.csv](results/summary.csv)、[predictions.csv](results/predictions.csv)、[cases.csv](results/cases.csv)：DINOv2 单模型兼容汇总表。

## 启动校园地图与实时验证系统

使用 Python 3.12 或 3.13。Windows 可双击 `direction-d/start-windows.bat`，或在仓库根目录运行：

```sh
python direction-d/start.py
```

- **正式样例回放**：`python direction-d/start.py --replay`（无需下载模型或 OpenCV）。支持切换 **DINOv2 / ResNet50** 与 **完整库（60 张）/ 跨视角子库（40 张）**。
- **现场上传与 `Ctrl+V` 截图粘贴定位**：支持点击按钮、拖拽图片，或在网页任意位置直接按 **`Ctrl+V` 粘贴剪贴板截图** 实时定位，展示三级置信度提示（`高置信直接定位` / `低分差已复核` / `低置信风险预警`）、地图多候选竞争热力圈及 SIFT + RANSAC 内点连线。

## 补充验证与适用范围

评测沿用同一批 120 张查询。完整库与跨视角、两个模型之间的记录有关联。五折阈值用于内部验证，实时上传固定用 DINOv2 完整库及部署阈值。回放的模型和视角选择不改变上传设置。几何模块不可用时，低分差查询采用可用的加权结果并警告，无法投票则保留首位。

- [跨视角逐图结果](results/cross_predictions.csv) 和 [六策略汇总](results/cross_summary.csv) 使用随 D 保存的两份 `inputs/top5_*_cross.csv`，来自仓库 2cb86c8 中 C 的 results/optimization 目录。可选测速脚本内置同版本 C 的 ResNet50 编码逻辑，仍需另备 direction-c/resnet50-11ad3fa6.pth。评测时先排除同视角，再从剩余 40 张中取前五，逐条核对 B 的首位、分差和触发状态。
- [置信度统计](results/confidence_summary.csv) 和 [错误样例](results/confidence_errors.csv) 按级联输出统计。0.50 相似度、0.55 投票占比是工程提示阈值，权重占比不等于正确概率。按分差排序的 80% 覆盖率参考线与每折实际触发比例分开解释。
- [参数敏感性](results/sensitivity.csv) 固定 K=5 扫描 9 个温度，再固定温度 0.05 改变 K。跨视角只使用 K≤5。ResNet50 完整库在温度 0.08 下命中 118 张，该结果来自同一批数据的事后分析。正式配置仍用 0.05，命中 117 张。
- [与 E3 的逐图配对统计](results/paired_e3.csv) 区分调用次数和耗时。完整库 ResNet50 两种方法的最终地点逐张一致。跨视角结果见交接说明。

### 独立样例和测速

另备 CSV 清单，格式见 [示例](extra_example.csv)。照片路径相对于清单，已知地点填 P01 到 P20，未知地点留空，仅记录预测和风险。另拍照片应与建库和正式查询分离。示例只有一张已有照片，不用于推断泛化能力。

```sh
python direction-d/check_extra.py direction-d/extra_example.csv --out extra-check.csv
```

在已准备好 C 的 CPU 测速依赖、ResNet50 权重和 B 的 OpenCV 依赖的环境执行以下命令。它会重新生成 results/benchmark 下的本机数据，不影响六策略评测。

```sh
python direction-d/benchmark_cascade.py
```

完整库 ResNet50 预热 10 张，计量 120 张，单轮轮换后处理顺序。每张图实测一次打开、预处理、推理和检索，六种方法共享这段耗时，各自重新运行后处理。combined_ms 是共享检索加各自后处理，排除加载权重、建库和页面渲染。与 C 独立运行三轮的端到端时间不可直接合并。运行环境见 [环境记录](results/benchmark/environment.json)，结果见 [汇总](results/benchmark/summary.csv) 与 [明细](results/benchmark/queries.csv)。

## 复现网页截图

截图脚本为可选开发工具。请先配置实时上传所需的 DINOv2 权重和 OpenCV，在同一 Python 环境中运行以下命令。使用已安装的 Chromium 时可设置环境变量 `CHROMIUM_PATH` 指向其可执行文件，并跳过浏览器下载。

```sh
python -m pip install -r direction-d/requirements.txt playwright
python -m playwright install chromium
python direction-d/download_model.py
python direction-d/capture_screenshots.py
```

脚本在本机临时端口启动应用，调用真实回放、几何验证与上传接口，输出到 `screenshots/`。实测时间会随机器负载变化。仅复算表格或启动回放时无需安装 Playwright。
