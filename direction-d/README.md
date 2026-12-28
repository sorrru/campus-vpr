# 方向 D｜候选融合、两阶段级联验证、可靠性提示与校园地图系统

## 报告与答辩

- [方向 D 报告章节（Word）](deliverables/direction-d-report.docx)
- [方向 D 答辩页（PowerPoint，含讲稿备注）](deliverables/direction-d-defense.pptx)
- **高清报告与答辩插图（`3200 × 1800` PNG）**：
  - [双模型六策略命中率与级联纠错对比](figures/fusion_comparison.png)
  - [基于异地点分差 Δ 的风险–覆盖率曲线与三级置信度提示](figures/risk_coverage.png)
  - [校园地图空间混淆分布与指数加权纠偏机制](figures/spatial_and_case.png)
- **新版 Web 系统界面截图**：
  - [视觉定位页 · 等权投票跨片区误判偏移连线](screenshots/P05_B_front.jpg)
  - [视觉定位页 · 低分差触发级联验证与竞争热力圈](screenshots/P06_C_front.jpg)
  - [融合与重排页 · 指数权重分布与 SIFT+RANSAC 绿色内点连线](screenshots/fusion.jpg)
  - [实验结果页 · 双模型六策略对比、风险覆盖率曲线与空间混淆统计](screenshots/results.jpg)
  - [现场上传实时推理 · 钟楼清单外照片定位与毫秒级耗时](screenshots/clocktower-extra.jpg)

## 复算双模型融合、级联验证与生成插图

```sh
python direction-d/evaluate.py
python direction-d/make_figures.py
python -m unittest discover -s direction-d -v
```

`evaluate.py` 仅依赖 Python 标准库，`make_figures.py` 仅依赖 `Pillow` 与 Windows 微软雅黑字体。程序读取 A 的 [images.csv](../direction-a/images.csv) 与 [places.csv](../direction-a/places.csv)，对齐 B 的 [DINOv2 正式候选](../direction-b/campus-20/candidates.csv)、[五折按需几何重排结果](../direction-b/optimization/results/predictions.csv) 以及 C 的 [ResNet50 正式候选](../direction-c/results/resnet50/campus-20/candidates.csv) 与双模型 `to_D.csv` 首位核对表。

共对比六种检索与融合策略（温度参数预先固定为 $\tau = 0.05$，分差阈值复用五折第 20 百分位，零测试集调参）：

1. **Top-1 首选（`E0`）**：直接采用余弦相似度第 1 名参考图的所属地点。
2. **Top-5 等权投票（`E1`）**：前 5 张参考图每张 1 票，并列时取最早出现者。
3. **Top-5 相似度加权投票（`E2`）**：按 $S(p) = \sum_{i=1}^{5} \mathbf{1}(p_i = p)\exp((s_i - s_{\max}) / 0.05)$ 累加地点权重。
4. **分差自适应候选融合（`Adaptive`）**：记首位与最高分异地点的余弦分差为 $\Delta$。$\Delta > \tau_{\text{gap}}$ 时保留 Top-1，$\Delta \le \tau_{\text{gap}}$ 时启用 `E2`。
5. **按需几何验证（`E6`）**：$\Delta \le \tau_{\text{gap}}$ 时对前 3 张候选执行 SIFT + RANSAC 单应矩阵重排，无局部支撑时退回 `E0`。
6. **几何优先 + 加权兜底级联（`Cascade`）**：$\Delta > \tau_{\text{gap}}$ 时直接输出 Top-1；$\Delta \le \tau_{\text{gap}}$ 时优先采纳通过 RANSAC 内点检验的几何重排结果；**当暗光或弱纹理导致局部几何无有效单应支撑时，自动切换至 `E2` 多视角加权投票兜底**（在 ResNet50 上达到全项目最高的 **97.50%**，且零新增误判）。

输出文件位于 `direction-d/results/`：

- [fusion_summary.csv](results/fusion_summary.csv)、[fusion_predictions.csv](results/fusion_predictions.csv)、[fusion_cases.csv](results/fusion_cases.csv)：双模型 240 条查询六种策略汇总与逐图明细。
- [risk_coverage.csv](results/risk_coverage.csv)：按分差 $\Delta$ 从高到低排序的选择性风险–覆盖率曲线数据。
- [spatial_confusion.csv](results/spatial_confusion.csv)：同路线相邻楼群混淆 vs 跨片区相似立面混淆及地图偏移像素距离统计。
- [summary.csv](results/summary.csv)、[predictions.csv](results/predictions.csv)、[cases.csv](results/cases.csv)：DINOv2 单模型兼容汇总表。

## 启动校园地图与实时验证系统

使用 Python 3.12 或 3.13。Windows 可双击 `direction-d/start-windows.bat`，或在仓库根目录运行：

```sh
python direction-d/start.py
```

- **正式样例秒开回放**：`python direction-d/start.py --replay`（无需下载模型或 OpenCV）。支持切换 **DINOv2 / ResNet50** 与 **完整库（60 张）/ 跨视角子库（40 张）**。
- **现场上传与 `Ctrl+V` 截图粘贴定位**：支持点击按钮、拖拽图片，或在网页任意位置直接按 **`Ctrl+V` 粘贴剪贴板截图** 实时定位，展示三级置信度提示（`高置信直接定位` / `低分差已复核` / `低置信风险预警`）、地图多候选竞争热力圈及 SIFT + RANSAC 内点连线。
