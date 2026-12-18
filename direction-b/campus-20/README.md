# DINOv2 校园 20 点检索评测

使用 [方向 A 的正式清单](../../direction-a/images.csv)。以 A 轮 60 张照片建库，分别查询 B 轮白天 60 张和 C 轮傍晚 60 张。以查询的 `place_id` 为真值，前 K 张参考图中任意一张地点 ID 相同即计为命中。

| 查询组 | 照片数 | Recall@1 | Recall@5 |
| --- | ---: | ---: | ---: |
| 白天 B 轮 | 60 | 60/60（100%） | 60/60（100%） |
| 傍晚 C 轮 | 60 | 60/60（100%） | 60/60（100%） |

两个时段的 Recall@1 和 Recall@5 相差 0 个百分点。本轮覆盖同一批已知校园点位。P17 已确认为化学馆，P20 已确认为数学馆。对照模型可复用同一份参考库、查询集和评测脚本。

- [候选表](candidates.csv)含 120 张查询的 Top-10，共 1,200 条候选。
- [逐图评测表](evaluation.csv)记录真值、首位预测和首次命中排名。[汇总表](recall.csv)按拍摄时段统计。
- [运行记录](run.json)保留模型及清单 SHA-256、依赖版本和逐图耗时。本轮在 macOS ARM64 上使用 ONNX Runtime CPU 与 4 个线程运行，平均查询耗时 373.224 ms，中位数 277.245 ms。

运行记录中的清单 SHA-256 对应评测时的版本。地点核对后只清理了文字备注，评测输入和地点真值相同。 [评测时的清单](https://github.com/sorrru/campus-vpr/blob/16411c0/direction-a/images.csv)

按方向 B 的环境准备说明配置依赖和固定版本的模型权重。以下命令在仓库根目录运行。 [环境准备说明](../README.md#新环境准备)

```sh
python direction-b/retrieval.py batch --manifest direction-a/images.csv --out direction-b/campus-20 -k 10
python direction-a/evaluate_candidates.py direction-a/images.csv direction-b/campus-20/candidates.csv > direction-b/campus-20/evaluation.csv
python direction-a/summarize_recall.py direction-a/images.csv direction-b/campus-20/evaluation.csv > direction-b/campus-20/recall.csv
```
