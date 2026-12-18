# 方向 B 交接说明 | DINOv2 检索

本次交接以 [校园 18 点清单](campus-18/images.csv) 和 [Top-10 候选](campus-18/candidates.csv) 为准。A 轮 54 张建库，B 轮白天、C 轮傍晚各 54 张查询，共 108 次查询、1,080 行候选。查看 CSV 和复核已有结果无需下载模型。重新推理请先看 [环境及运行说明](README.md)。

## 先用同一张图核对

在仓库根目录运行以下 PowerShell 命令。显式指定清单很重要，省略时程序会读取 A 的 images.csv，交接时该文件仅覆盖 8 个地点。

```powershell
.\direction-b\.venv\Scripts\python.exe direction-b/retrieval.py query --manifest direction-b/campus-18/images.csv --image direction-a/photos/paired/east/P06_C_front.jpg -k 5
```

查询 P06_C_front 的真值为 P06 河东餐厅，首位 P06_A_front，余弦相似度约 0.6587。前五名地点依次为 P06、P06、P14、P14、P10。C 应算出首次命中排名 1。D 可用它验证平票处理，P06 和 P14 各两票，若按首个出现的候选打破平票，则选 P06。

## C · 模型对比与评测

| 实验 | 输入与真值 | 评测范围 |
| --- | --- | --- |
| 校园 | [清单](campus-18/images.csv) 的 split 划分，query_id 对应 image_id，清单 place_id 为真值 | 同地点任一参考图命中，按前 K 张图计算，保留重复地点 |
| SPEDTEST | [划分与复现](sped-test/README.md) · [真值](sped-test/ground_truth.csv) · [候选](sped-test/candidates.csv) | 607 次查询，严格匹配 positive_reference_id |
| Gardens Point | [三组划分与真值](gardens-point/README.md) · [汇总](gardens-point/summary.csv) | view、night、both 各 200 次，按组和 query_id 关联。主结果 tolerance=0、queries=200 |

对照模型沿用各组清单与 [候选字段](README.md#c-和-d-的候选格式)，另存模型输出。按 rank 数值升序取前 1、5、10 张。候选的 place_id 是预测地点，真实地点从查询清单读取。未命中仍计入分母。计时范围见各组 run.json 和 README，比较速度需在同设备、同计时范围下运行。

校园 DINOv2 首位白天、傍晚各命中 54/54，详见 [独立核查](campus-18/audit.md)。请按 [A 的回传模板](../direction-a/evaluation.csv) 每模型输出 108 行给 A，保留 query_id，按约定的前五名填写 first_hit_rank，未命中留空。另给 D 同一批查询的 Top-1 预测供核对。

## D · 候选融合与上传接口

从 [候选表](campus-18/candidates.csv) 按 query_id 分组。做 Top-5 投票时保留 rank ≤ 5 的五张图，固定平票规则。按 place_id 查 [地图点位](../direction-a/places.csv)。reference_path 相对仓库根目录，校园清单中的 path 相对 direction-a。

按 [单图示例](README.md#d-的单图接口) 初始化一次 Retriever，传入 18 点清单。上传文件流调用 `engine.query(uploaded_file, k=5, query_id="demo_001")`。先核对上面的样例，再用一张候选表之外的新照片验收。当前 Top-1 已全对，融合实验请如实报告持平或新增错误。

## A · 数据确认与下一版

本版排除缺 A 轮的 P04 和正式范围外的 P18。请核实 P17、P20 的地点标签及采集间隔，现有图片未读到原始拍摄时间。汇总时使用与 C 相同的 18 点清单替代旧清单。

正式清单冻结后，B 用新清单另存结果，C 和 D 同步切换。campus18.py 固定复现 18 点，正式版请用以下命令并将清单路径替换为冻结版本。

```powershell
.\direction-b\.venv\Scripts\python.exe direction-b/retrieval.py batch --manifest direction-a/images.csv --out direction-b/results-formal -k 10
```
