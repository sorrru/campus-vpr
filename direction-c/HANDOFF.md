# 方向 C｜模型对比与评测交接

校园实验请统一使用 [A 的 20 点正式清单](../direction-a/images.csv)。A 轮 60 张建库，白天、傍晚各 60 张查询。旧版 18 点结果仅供追溯。

## 各组取用

| 成员 | 文件 | 用法 |
| --- | --- | --- |
| A · 跨时段统计 | [DINOv2 逐图结果](results/dinov2/campus-20/to_A.csv) · [ResNet50 逐图结果](results/resnet50/campus-20/to_A.csv) | 每模型 120 行，分别交给 [汇总脚本](../direction-a/summarize_recall.py)。first_hit_rank 只记前五张，未命中留空，查询仍计入分母。 |
| B · 模型复核 | [全量指标](results/summary.csv) · [公开集配对统计](results/public_comparison.csv) · [逐图排名](results/public_ranks.csv) | C 复算了 B 的 DINOv2 候选，并在同一划分上运行 ResNet50。公开集按 dataset 和 query_id 联合查找，排名为空表示前十未命中。 |
| D · Demo 核对 | [DINOv2 首位预测](results/dinov2/campus-20/to_D.csv) · [ResNet50 首位预测](results/resnet50/campus-20/to_D.csv) | 按 query_id 对齐，用 top1_place_id 查 [地图点位](../direction-a/places.csv)。核对投票时用下方候选表。 |

D 做 Top-5 投票时，从 [DINOv2 候选](../direction-b/campus-20/candidates.csv) 或 [ResNet50 候选](results/resnet50/campus-20/candidates.csv) 按查询取前五张，保留重复地点。可用 P16_C_left 测试，真值为 P16，ResNet50 首位预测 P20，首次命中排第 5。

## 汇报要点

- 校园首位命中率为 DINOv2 120/120、ResNet50 110/120。后者白天 58/60、傍晚 52/60。两个模型的 Recall@5 均为 100%。
- Gardens Point 严格匹配指定帧。仅视角变化时，ResNet50 的 Recall@1 更高（27% 对 19%）。视角和昼夜同时变化时，DINOv2 的 Recall@10 更高（72% 对 44.5%）。
- 校园同机复测（CPU 4 线程）平均每张 DINOv2 114.687 ms、ResNet50 142.110 ms。使用 [效率汇总表](results/efficiency/summary.csv) 的 all 行和 [对比图](results/efficiency/latency.png)。两个推理框架不同，结论限于实测实现。

[模型对比图](results/recall.png) · [复现说明](README.md)

案例图和浏览页按需生成。准备好两份公开集原图后，按 [典型错误案例](README.md#典型错误案例) 的说明运行，在 results/cases 下查看。

## 优化评测

[七组消融、在线测速和四张图](results/optimization/README.md) 使用 120 张校园查询做内部验证，未使用独立补拍集。请同时查看分轮耗时与波动说明。
