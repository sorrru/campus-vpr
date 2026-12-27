# 方向 B 交接说明 | DINOv2 检索

新增 [按需几何重排交接](optimization/README.md)。C 可按模型、图库条件和查询 ID 对齐 [逐图预测](optimization/results/predictions.csv)，D 可单独调用 rerank 获取前三名及内点连线。补充实验为五折内部验证，正式基线仍用下列原始候选。

使用 [A 的 20 点正式清单](../direction-a/images.csv) 和 [B 的 Top-10 候选](campus-20/candidates.csv)。A 轮 60 张建库，B 轮白天、C 轮傍晚各 60 张查询，共 120 次查询、1,200 行候选。重新推理请先看 [环境及运行说明](README.md)。

## 先用同一张图核对

在仓库根目录运行以下 PowerShell 命令。默认清单即 direction-a/images.csv。

```powershell
.\direction-b\.venv\Scripts\python.exe direction-b/retrieval.py query --manifest direction-a/images.csv --image direction-a/photos/paired/east/P06_C_front.jpg -k 5
```

查询 P06_C_front 的真值为 P06 河东餐厅，首位 P06_A_front，余弦相似度约 0.6587。前五名地点依次为 P06、P06、P14、P18、P14。C 应算出首次命中排名 1。D 可用它验证平票处理，P06 和 P14 各两票，若按首个出现的候选打破平票，则选 P06。

## C · 模型对比与评测

| 实验 | 输入与真值 | 评测范围 |
| --- | --- | --- |
| 校园 | [清单](../direction-a/images.csv) 的 split 划分，query_id 对应 image_id，清单 place_id 为真值 | 同地点任一参考图命中，按前 K 张图计算，保留重复地点 |
| SPEDTEST | [划分与复现](sped-test/README.md) · [真值](sped-test/ground_truth.csv) · [候选](sped-test/candidates.csv) | 607 次查询，严格匹配 positive_reference_id |
| Gardens Point | [三组划分与真值](gardens-point/README.md) · [汇总](gardens-point/summary.csv) | view、night、both 各 200 次，按组和 query_id 关联。主结果 tolerance=0、queries=200 |

对照模型沿用各组清单与 [候选字段](README.md#c-和-d-的候选格式)，另存模型输出。按 rank 数值升序取前 1、5、10 张。候选的 place_id 是预测地点，真实地点从查询清单读取。未命中仍计入分母。计时范围见各组 run.json 和 README，比较速度需在同设备、同计时范围下运行。

校园 DINOv2 首位白天、傍晚各命中 60/60，详见 [正式评测](campus-20/README.md)。[C 的回传结果](../direction-c/results/dinov2/campus-20/to_A.csv) 每模型 120 行，首次命中只看前五名。D 可用 [首位预测](../direction-c/results/dinov2/campus-20/to_D.csv) 核对。

## D · 候选融合与上传接口

从 [候选表](campus-20/candidates.csv) 按 query_id 分组。做 Top-5 投票时保留 rank ≤ 5 的五张图，固定平票规则。按 place_id 查 [地图点位](../direction-a/places.csv)。reference_path 相对仓库根目录，校园清单中的 path 相对 direction-a。

按 [单图示例](README.md#d-的单图接口) 初始化一次 Retriever，传入 20 点清单。上传文件流调用 `engine.query(uploaded_file, k=5, query_id="demo_001")`。先核对上面的样例，再用一张候选表之外的新照片验收。[D 的投票结果](../direction-d/HANDOFF.md) 为 113/120。

## 补充实验 · 参考视角消融

运行 `python direction-b/campus-20/view_ablation.py` 可复算 [逐图明细](campus-20/view_ablation.csv) 与 [分时段汇总](campus-20/view_ablation_summary.csv)。按 model 和 query_id 联合关联。top1_correct 表示完整库命中，control_mean 与 filtered_correct 分别表示 40 张库保留同方向时两次对照的均值、排除同方向时的命中。两组差值为 DINOv2 7.50、ResNet50 9.58 个百分点。详见 [实验方法与限制](README.md#参考视角消融) 和 [报告插图](README.md#报告与答辩插图)。正式评测和地图投票继续使用完整库。

## A · 数据确认与下一版

P04、P18 均已纳入，P17、P20 标签已确认。时段按轮次划分。汇总使用 direction-a/images.csv，campus-18 仅用于追溯。

如果清单更新，B 用以下命令另存结果，C 和 D 同步切换并重新核对候选。

```powershell
.\direction-b\.venv\Scripts\python.exe direction-b/retrieval.py batch --manifest direction-a/images.csv --out direction-b/results-formal -k 10
```
