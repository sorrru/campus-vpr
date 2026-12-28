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

## 新增交接数据与高清图表

- **结果数据表**：
  - [results/fusion_summary.csv](results/fusion_summary.csv) & [results/fusion_predictions.csv](results/fusion_predictions.csv)：双模型六策略汇总与 240 条逐图预测。
  - [results/risk_coverage.csv](results/risk_coverage.csv)：分差 $\Delta$ 选择性风险–覆盖率曲线（ResNet50 在前 80% 高分差覆盖率区间错误率为 `0.00%`；级联融合将全量风险从 `8.33%` 降至 `2.50%`）。
  - [results/spatial_confusion.csv](results/spatial_confusion.csv)：校园空间误判分类统计——约 **70%** 误判为同采集路线片区相邻楼群混淆（集中于西段 `P16 三馆 / P17 化学馆 / P20 数学馆`），约 **30%** 为跨片区相似对称立面混淆（如北段 `P05 图书馆 → 东南段 P15 培训中心`，偏移 `254 px`）。
- **报告与答辩高清插图（`3200 × 1800`）**：
  - [figures/fusion_comparison.png](figures/fusion_comparison.png)
  - [figures/risk_coverage.png](figures/risk_coverage.png)
  - [figures/spatial_and_case.png](figures/spatial_and_case.png)
- **新版网页系统运行截图**：
  - [screenshots/P05_B_front.jpg](screenshots/P05_B_front.jpg) · [screenshots/P06_C_front.jpg](screenshots/P06_C_front.jpg) · [screenshots/fusion.jpg](screenshots/fusion.jpg) · [screenshots/results.jpg](screenshots/results.jpg) · [screenshots/clocktower-extra.jpg](screenshots/clocktower-extra.jpg)

## 五个答辩现场一键演示样例

1. **① `P05_B_front`（DINOv2 · 图书馆）**：高分差跳过局部计算（$\Delta = 0.2138 > 0.1928$），`E2` 指数加权以 `97.7%` 权重占比消除 `E1` 等权投票 `2:3` 跨片区误判（地图直观显示 `254 px` 偏移连线消除过程）。
2. **② `P06_C_front`（DINOv2 · 河东餐厅）**：低分差触发 SIFT + RANSAC 几何验证（$\Delta = 0.1409 \le 0.1567$），单应矩阵内点确认首位。
3. **③ `P17_B_left`（DINOv2 跨视角子库 · 化学馆）**：排除同方向后全局首位误判 `P20`，SIFT 检出 29 个 RANSAC 内点将其重排升至第 1 名。
4. **④ `P17_C_front`（ResNet50 · 化学馆）**：原始 Top-1 与等权投票双双误判 `P20`，`E2` 加权投票与 `Cascade` 级联均成功纠正为 `P17`。
5. **⑤ `P15_C_front`（ResNet50 · 培训中心）**：傍晚低分差触发验证，但弱纹理导致单独 `E6` 无单应支撑退回错误首位 `P11`；`Cascade` 自动切换 `E2` 加权投票兜底成功命中 `P15`。
