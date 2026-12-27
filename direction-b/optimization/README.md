# B 方向｜按地点分差触发 SIFT 几何重排

在校园 20 点跨视角内部验证中，DINOv2 仅复核 24/120 张，纠正 3 张，没有新增错误。完整库的首位原本全部正确，复核 29 张后仍全部命中。默认检索接口保持原样。此目录提供独立的实验模块和接入示例。

## 内部验证结果

各格为 120 张查询的首位命中数。full 表示完整 60 张库，cross 表示依据查询方向排除同方向参考图的 40 张子库。模型标签来自各自已提交的候选表。

| 模型和条件 | E0 原始 | E3 匹配数 | E4 全量几何 | E5 随机几何均值 | E6 按需几何 | E6 调用数 |
|---|---:|---:|---:|---:|---:|---:|
| DINOv2 full | 120 | 119 | 120 | 120.00 | 120 | 29 |
| DINOv2 cross | 111 | 117 | 116 | 111.87 | 114 | 24 |
| ResNet50 full | 110 | 117 | 116 | 111.20 | 116 | 25 |
| ResNet50 cross | 100 | 109 | 109 | 101.73 | 104 | 24 |

E5 在每组中随机选择与 E6 同量的查询，复用 E4 匹配结果，种子 0–29，表示模拟命中数。E6 在四组均未新增错误。E3 在 DINOv2 跨视角组命中最多，但在完整库引入 1 个错误。ResNet50 跨视角组 E3 纠正 11 张、误改 2 张，E4 纠正 9 张、误改 0 张。几何筛选在这些数据上更保守。E6 在 DINOv2 跨视角组相对 E4 少调用 80%，也少命中 2 张，不能据此声称端到端耗时降低 80%。

DINOv2 跨视角组剩余 6 个错误中，P03 的两张查询未触发，另三张真值不在前三，P06_C_right 的局部分不足以扭转全局分差。正确候选缺失时仅重排前三无法修正。原方案的最低 24 张预分析与五折阈值不同，后者覆盖 9 个错误中的 7 个。

![化学馆纠正案例](figures/P17_B_left.png)

![河东餐厅未纠正案例](figures/P06_C_right.png)

## 固定配置与数据边界

1. 从 [B 的候选](../campus-20/candidates.csv) 和 [C 的候选](../../direction-c/results/resnet50/campus-20/candidates.csv) 读取全局排名。跨视角过滤后每次仍能取得至少三张照片和两个不同地点。方向标签只用于构造实验子库。前三按照片计，允许同一地点重复。
2. 分差 Δ 为第一名与排名最高的其他地点的余弦分差。按地点编号模 5 留出四个地点的所有查询，每折仅用其余 16 点的 96 条查询计算 Δ 的第 20 百分位（线性插值）。每模型、每条件分别计算，Δ ≤ 阈值即触发。留出地点仍在参考库中。数据已用于预分析，属于内部验证。不同条件复用相同 120 张查询，不能相加作为独立样本。
3. EXIF 转正，长边最多 960 像素，灰度 SIFT 最多 1,500 点。L2 双近邻比值小于 0.75，参考点去重保留最近匹配。E3 局部分为 min(M/30,1)。E4/E6 要求至少 8 对匹配，单应矩阵 RANSAC 阈值 4 像素，内点 I ≥ 8 且 I/M ≥ 0.25 时局部分为 min(I/30,1) × I/M，否则为零。
4. 综合分 = 0.8 × (1 + 余弦分数)/2 + 0.2 × 局部分。只在前三内降序排序，同分沿用原顺序。无有效几何证据保留原预测。局部分及分差均非正确概率。各参数采用 [原方案](../optimization-plan.md) 初值。

## 从仓库根目录复现

使用 Python 3.13。已有 B 环境可直接安装可选依赖。prepare 仅缓存参考图，不保存用户上传图片。更换照片、候选或提取配置后按顺序重新执行。请勿提交 cache 下的 npz。

```powershell
$pyB = ".\direction-b\.venv\Scripts\python.exe"
& $pyB -m pip install -r direction-b/optimization/requirements.txt
& $pyB direction-b/optimization/prepare.py
& $pyB direction-b/optimization/evaluate.py
& $pyB direction-b/optimization/visualize.py
& $pyB direction-b/optimization/replay.py
```

前三个脚本使用正式候选及校园原图，绘图使用 Windows 微软雅黑。最后一步需要 [B 的 ONNX 权重](../README.md#新环境准备)，会对全部 120 张查询实时检索 60 张参考图，再过滤为 40 张，按各折阈值验证原始首位、触发状态与 E6 最终地点。单轮计时含打开文件、全库打分与过滤，不含建库，不能混入 C 的同机三轮基准。

## 给 C 的结果

- [summary.csv](results/summary.csv) 按模型、条件、时段、方法汇总。[random_control.csv](results/random_control.csv) 是 E5 的 30 次随机对照。
- [predictions.csv](results/predictions.csv) 每个 model、condition、query_id 一行，含真值、折号、分差、阈值、触发与回退、四种预测。E1/E2 投票由 D 另行接入。
- [matches.csv](results/matches.csv) 保存 653 对去重图片的真实匹配记录。[evidence.csv](results/evidence.csv) 保存 E4 全量重排的前三名证据，E6 仅触发时复用。old_rank 为对应子库排名。
- [config.json](results/config.json) 包含折内阈值、部署阈值及版本。[live_cross.csv](results/live_cross.csv) 保存 DINOv2 跨视角接口复验及单轮时间。E0/E4/E6 正式同机计时交给 C，固定相同的输入、预热和线程设置，在线提取查询特征，禁止用离线匹配表代替推理。

## 给 D 的接口

将 direction-b 加入 Python 导入路径后使用下列代码。首次启动可预加载参考特征，防止将建库耗时计入查询。默认部署阈值取完整库全部开发查询的第 20 百分位，仅用于新照片；复现内部结果使用 predictions.csv 每行所属折的 threshold。

```python
from optimization.local_match import reference
from optimization.rerank import rerank

# 应用启动时执行一次。model 为原有 Retriever 实例。
index = {r["image_id"]: reference(r["path"]) for r in model.refs}

# 在 PIL 图像关闭前执行。原始候选仍可传入 D 的 decide。
rows = model.query(image, k=10, query_id=uid)
result = rerank(image, rows, index=index, evidence=True)
```

result 返回 baseline_place、final_place、gap、threshold、triggered、fallback_reason、local_ms 和按新排名排序的 candidates。rank 保留原输入名次，展示重排结果用 new_rank。触发时 evidence=True 还返回缩放后两图的 points_query、points_reference 和 mask，按 local_match.resized 的尺寸绘制连线。跳过时局部字段为空。若需同时获得从已解码图像开始的 global_ms 和 total_ms，可直接调用 optimization.rerank.query(model, image, uid, index=index)。依赖缺失时 D 可继续使用原始接口。
