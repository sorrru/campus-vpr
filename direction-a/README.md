# 方向 A｜校园数据与跨时段分析

当前目录提供北段和西段已收到的 **84 张照片**。正式实验计划覆盖 **19 个点**，A、B、C 各 57 张。本次上传用于组内联调，正式数据还在收集中。

## 给 B、C 的照片与真值

| 文件或目录 | 内容 |
| --- | --- |
| [`images.csv`](images.csv) | 当前三轮齐全的 8 个点、72 张照片。A 轮 `reference`、B 轮 `query_day`、C 轮 `query_dusk` 各 24 张。`place_id` 是地点真值，`path` 相对于本目录。 |
| [`photo_inventory.csv`](photo_inventory.csv) | 全部 84 张照片及处理状态。 |
| [`photos/paired/`](photos/paired/) | `images.csv` 中的照片。`P17` 和 `P20` 的地点标签仍待拍摄者确认。 |
| [`photos/pending/`](photos/pending/) | `P04` 新站位的 B、C 轮，共 6 张。等 A 轮 3 张补齐后再将该点加入清单。 |
| [`photos/excluded/`](photos/excluded/) | `P18` 的 A、B 轮，共 6 张。该点傍晚关闭，正式参考库和查询集均排除。 |

北段和西段的首周联调点分别为 `P05` 和 `P17`，可按 `place_id` 从 `images.csv` 取这两个点的样例。具体拍摄时分缺少时，`captured_at` 留空，分组按实际轮次标签。

## 给 D 的地图和点位

- [`campus-map.png`](campus-map.png) 是 Demo 用的未标注底图。用 [`places.csv`](places.csv) 的 `place_id` 查建筑名称及地图上的像素坐标，坐标以底图左上角为原点。正式地点筛选 `in_formal_scope=1`。
- [`route-map.png`](route-map.png) 是采集时使用的路线图，仍保留原规划路线。正式点位以 [`collection-guide.md`](collection-guide.md) 和 `places.csv` 为准。

## 评测回传与汇总

C 按 [`evaluation.csv`](evaluation.csv) 的列名回传逐图结果。每个模型对本次清单里的每张查询输出一行，评估前五张候选。`first_hit_rank` 填第一张同地点候选的排名，指定候选范围内没有命中时留空。

在本目录运行以下命令，输出各模型白天、傍晚的查询数、命中数和 Recall@1/5。

```sh
python3 summarize_recall.py images.csv evaluation.csv
```
