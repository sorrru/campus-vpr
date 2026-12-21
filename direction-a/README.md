# 方向 A｜校园数据与跨时段分析

正式实验清单覆盖四条路线的 **20 个点、180 张照片**。北段、东段、东南段、西段各 5 个点，西段 `P18` 的 C 轮补齐后已纳入。

## 报告与答辩

- [方向 A 报告章节（Word）](deliverables/direction-a-report.docx)
- [方向 A 答辩页（PowerPoint，含讲稿备注）](deliverables/direction-a-defense.pptx)

## 给 B、C 的照片与真值

| 文件或目录 | 内容 |
| --- | --- |
| [`images.csv`](images.csv) | 正式照片清单。A 轮 `reference`、B 轮 `query_day`、C 轮 `query_dusk` 各 60 张。`place_id` 是地点真值，`path` 相对于本目录。 |
| [`photo_inventory.csv`](photo_inventory.csv) | 180 张照片及所属路段。 |
| [`photos/paired/`](photos/paired/) | `images.csv` 中的照片。 |

北段和西段的首周联调点分别为 `P05` 和 `P17`，可按 `place_id` 从 `images.csv` 取这两个点的样例。具体拍摄时分缺少时，`captured_at` 留空，分组按实际轮次标签。

## 给 D 的地图和点位

- [`campus-map.png`](campus-map.png) 是 Demo 用的未标注底图。用 [`places.csv`](places.csv) 的 `place_id` 查建筑名称及地图上的像素坐标，坐标以底图左上角为原点。正式地点筛选 `in_formal_scope=1`。
- [`route-map.png`](route-map.png) 是采集时使用的路线图。正式点位以 [`collection-guide.md`](collection-guide.md) 和 `places.csv` 为准。

## 评测回传与汇总

B、C 使用本目录的 `images.csv` 重建参考库并运行 120 张查询。DINOv2 的正式结果及复跑命令见[校园 20 点检索评测](../direction-b/campus-20/README.md)。

C 按 [`evaluation.csv`](evaluation.csv) 的列名回传逐图结果。每个模型对本次清单里的每张查询输出一行，评估前五张候选。`first_hit_rank` 填第一张同地点候选的排名，指定候选范围内没有命中时留空。

在本目录运行以下命令，输出各模型白天、傍晚的查询数、命中数和 Recall@1/5。

```sh
python3 summarize_recall.py images.csv evaluation.csv
```
