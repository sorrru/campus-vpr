# 方向 D｜级联融合、可靠性分析与地图核对交接

B 的 DINOv2 候选、五折按需几何重排记录与 C 的双模型（DINOv2 / ResNet50）首位预测已逐图对齐核对，共 **240 条查询记录零偏差**。

## 双模型六策略正式结果（完整 60 张参考库，120 张查询）

温度参数固定采用预设值 $\tau = 0.05$（$w_i = \exp((s_i - s_{\max}) / 0.05)$），自适应融合、按需几何重排与级联融合共用 B 的五折分差阈值 $\tau_{\text{gap}}$：

| 编号与方法 | DINOv2 Small 命中率 | DINOv2 纠正 / 误改 | ResNet50 命中率 | ResNet50 纠正 / 误改 | 按需触发次数 (DINOv2 / ResNet50) |
| --- | ---: | :---: | ---: | :---: | :---: |
| **E0 · Top-1 首选** | `100.00%` (120/120) | 基线 | `91.67%` (110/120) | 基线 | 0 / 0 |
| **E1 · Top-5 等权投票** | `94.17%` (113/120) | 0 / 7 | `90.00%` (108/120) | 3 / 5 | 120 / 120 |
| **E2 · Top-5 加权投票 ($\tau=0.05$)** | **`100.00%` (120/120)** | **0 / 0** | **`92.50%` (111/120)** | **3 / 2** | 120 / 120 |
| **Adaptive · 分差自适应融合** | **`100.00%` (120/120)** | **0 / 0** | **`92.50%` (111/120)** | **3 / 2** | **29 / 25** |
| **E6 · 按需几何重排 (SIFT+RANSAC)** | **`100.00%` (120/120)** | **0 / 0** | **`96.67%` (116/120)** | **6 / 0** | **29 / 25** |
| **★ Cascade · 几何优先+加权兜底级联** | **`100.00%` (120/120)** | **0 / 0** | **`97.50%` (117/120)** | **7 / 0** | **29 / 25** |

## 交接数据与高清图表

- **结果数据表**：
  - [results/fusion_summary.csv](results/fusion_summary.csv) & [results/fusion_predictions.csv](results/fusion_predictions.csv)：双模型六策略汇总与 240 条逐图预测。
  - [results/risk_coverage.csv](results/risk_coverage.csv)：分差 $\Delta$ 选择性风险–覆盖率曲线（ResNet50 在前 80% 高分差覆盖率区间错误率为 `0.00%`；级联融合将全量风险从 `8.33%` 降至 `2.50%`）。
  - [results/spatial_confusion.csv](results/spatial_confusion.csv)：按路线分类。ResNet50 完整库 E0 的 10 次误判中，**7 次**发生在同一路线（集中于西段 `P16 三馆 / P17 化学馆 / P20 数学馆`），**3 次**跨路线。另一个模型的跨路线例子是 DINOv2 等权投票（如北段 `P05 图书馆 → 东南段 P15 培训中心`，偏移 `254 px`）。
- **报告与答辩高清插图（`3200 × 1800`）**：
  - [figures/fusion_comparison.png](figures/fusion_comparison.png)
  - [figures/risk_coverage.png](figures/risk_coverage.png)
  - [figures/spatial_and_case.png](figures/spatial_and_case.png)
  - [跨视角与 CPU](figures/cross_and_cpu.png) · [参数敏感性](figures/sensitivity.png)
- **网页系统运行截图**：
  - [跨视角](screenshots/cross.jpg) · [级联误改](screenshots/cross-failure.jpg) · [参数分析](screenshots/parameters.jpg) · [耗时](screenshots/cpu.jpg)
  - [screenshots/P05_B_front.jpg](screenshots/P05_B_front.jpg) · [screenshots/P06_C_front.jpg](screenshots/P06_C_front.jpg) · [screenshots/fusion.jpg](screenshots/fusion.jpg) · [screenshots/results.jpg](screenshots/results.jpg) · [screenshots/clocktower-extra.jpg](screenshots/clocktower-extra.jpg)

## 五个答辩现场一键演示样例

1. **① `P05_B_front`（DINOv2 · 图书馆）**：高分差跳过局部计算（$\Delta = 0.2138 > 0.1928$），`E2` 指数加权以 `97.7%` 权重占比消除 `E1` 等权投票 `2:3` 跨片区误判（地图直观显示 `254 px` 偏移连线消除过程）。
2. **② `P06_C_front`（DINOv2 · 河东餐厅）**：低分差触发 SIFT + RANSAC 几何验证（$\Delta = 0.1409 \le 0.1567$），前三名均无有效几何支撑，级联采用加权兜底，P06 的权重占比约 96.2%。
3. **③ `P17_B_left`（DINOv2 跨视角子库 · 化学馆）**：排除同方向后全局首位误判 `P20`，参考图 `P17_A_front` 的 299 对匹配中有 224 个 RANSAC 内点，重排从第 2 名升至第 1 名。
4. **④ `P17_C_front`（ResNet50 · 化学馆）**：原始 Top-1 与等权投票双双误判 `P20`，`E2` 加权投票与 `Cascade` 级联均成功纠正为 `P17`。
5. **⑤ `P15_C_front`（ResNet50 · 培训中心）**：傍晚低分差触发验证，单独 `E6` 无单应支撑退回错误首位 `P11`；`Cascade` 自动切换 `E2` 加权投票兜底成功命中 `P15`。

## 跨视角和可靠性复核

按先过滤再取前五的方式，原先只有 3 或 4 个候选的 13 条记录也可投票。以下为每组 120 张的命中数，E3 对照取自 B 的全量匹配数重排。

| 条件 | E0 | E1 | E2 | Adaptive | E6 | Cascade | E3 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| DINOv2 跨视角 | 111 | 103 | 111 | 111 | 114 | 114 | 117 |
| ResNet50 跨视角 | 100 | 93 | 100 | 100 | 104 | 103 | 109 |

ResNet50 完整库 E3 与 Cascade 逐图一致，都是 117/120。局部匹配调用由 120 次降至 25 次，减少 79.17%。跨视角时两模型均触发 24 次，ResNet50 的 P06_C_front 从 E6 的 P06 被加权兜底改成了 P09。该条件下 E6 比 Cascade 多命中一张。

完整库 ResNet50 的低置信提示覆盖 3 个最终错误中的 2 个，漏掉 P16_C_left。跨视角下 DINOv2 和 ResNet50 的高置信组仍各有 2 和 7 次错误。可用 P07_C_right（ResNet50 完整库）演示等权 P07、加权 P15、级联 P07 的差异。实时上传无真值，页面仅列出预测。

## ResNet50 完整库 CPU 计时

[单轮实测](results/benchmark/summary.csv) 中，E3 和 Cascade 的平均组合耗时分别为 496.391 ms 和 272.278 ms，中位数分别为 458.374 ms 和 224.511 ms。六种方法共 720 条在线预测与离线记录逐条一致。每张图共享一次全局检索，局部特征对每个需要验证的策略单独提取。Linux 云端运行期间存在其他负载，绝对耗时仅作本次比较。详见 README 的复算方式和计时范围。
