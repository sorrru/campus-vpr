# 方向 B | 校园 DINOv2 检索

先看 [方向 B 交接说明](HANDOFF.md)，按 A、C、D 分工查找数据、接口和验收样例。

[按需几何重排实验](optimization/README.md) 包含地点分差、SIFT 与 RANSAC、五折内部验证、单图调用示例及真实匹配图。原始检索接口和正式基线保持独立。

正式数据的候选、逐图评测、分时段 Recall 和复跑命令见 [校园 20 点检索评测](campus-20/README.md)。

## 校园 20 点正式版

使用 [A 的正式清单](../direction-a/images.csv)，覆盖 P01–P20 共 180 张照片。A 轮 60 张建库，B 轮白天、C 轮傍晚各 60 张查询。清单中的 path 相对 direction-a，候选的 reference_path 相对仓库根目录。

正式输出为 [1,200 条 Top-10 候选](campus-20/candidates.csv)、[逐图结果](campus-20/evaluation.csv) 和 [分时段汇总](campus-20/recall.csv)。campus18.py 与 campus-18 仅保留早期联调记录。

[Gardens Point 昼夜与横向视角对比](gardens-point/README.md) 提供三组独立的划分、真值、Top-10 候选及复算方法。

公开基准见 [SPEDTEST 数据划分、真值及复现说明](sped-test/README.md)。运行公开实验使用同一环境和权重，单独缓存索引并保存结果。

以下 PowerShell 命令从 campus-vpr 根目录运行。本机已配置好环境和权重，可直接运行查询。新检出仓库时先完成环境准备。

## 查询和批量实验

```powershell
$pythonB = ".\direction-b\.venv\Scripts\python.exe"
& $pythonB direction-b/retrieval.py query --manifest direction-a/images.csv --image direction-a/photos/paired/east/P06_C_front.jpg -k 5
& $pythonB direction-b/retrieval.py batch --manifest direction-a/images.csv --out direction-b/results -k 10
```

单图命令在终端打印 JSON，`--image` 可换成任意本地照片。批量复跑写入 `direction-b/results`，避免覆盖已提交的正式结果。

两条命令首次运行都会建立 reference.npz。程序启动时按参考图内容、顺序、模型、预处理版本及依赖检查缓存。A 更新清单后重新创建 Retriever 或重启 Demo，重新运行 batch。单独强制重建可执行 `& $pythonB direction-b/retrieval.py build --manifest direction-a/images.csv`。

## 新环境准备

实测 Windows 11、Python 3.13、CPU。权重、缓存和虚拟环境不提交 Git。采用 [Xenova 转换的 DINOv2 Small ONNX](https://huggingface.co/Xenova/dinov2-small/tree/c2bb04a51fab207c420665f1946016107bffc701) 全精度文件，约 89 MB。启动时校验 SHA-256。

```powershell
py -3.13 -m venv direction-b/.venv
$pythonB = ".\direction-b\.venv\Scripts\python.exe"
& $pythonB -m pip install -r direction-b/requirements.txt
curl.exe -fL --retry 2 -o direction-b/dinov2-small.onnx https://huggingface.co/Xenova/dinov2-small/resolve/c2bb04a51fab207c420665f1946016107bffc701/onnx/model.onnx
```

若建环境时 ensurepip 失败但已生成 python.exe，可用已有 Python 的 pip 安装依赖。本机采用此方式。

```powershell
python -m pip --python direction-b/.venv/Scripts/python.exe install pip -r direction-b/requirements.txt
```

## D 的单图接口

在仓库根目录启动 Python 时可直接使用以下代码。Demo 在其他目录启动时，将 root 指向仓库绝对路径。Demo 环境也需安装 requirements.txt。应用初始化时只创建一次 Retriever，Streamlit 可用 st.cache_resource 缓存实例。

```python
from pathlib import Path
import sys

root = Path.cwd()
sys.path.insert(0, str(root / "direction-b"))
from retrieval import Retriever

engine = Retriever(manifest=root / "direction-a/images.csv")
hits = engine.query(root / "direction-a/photos/paired/east/P06_C_front.jpg", k=5)
print(hits[0]["place_id"], root / hits[0]["reference_path"])
# 上传时可直接传二进制文件流或 PIL.Image 对象
# hits = engine.query(uploaded_file, k=5, query_id="demo_001")
```

返回 list[dict]。路径输入默认以文件名去扩展名为 query_id，流或 PIL 输入默认为 upload。多张上传时请传入各自的 ID。接口始终返回最相似的参考图，最多返回库中全部图像。库外地点也会得到候选，相似度不代表定位正确的概率。

## C 和 D 的候选格式

CSV 每行一张候选参考图，字段与单图返回一致。

| 字段 | 含义 |
| --- | --- |
| model | dinov2-small |
| query_id | 对应 [images.csv](../direction-a/images.csv) 的 image_id，可关联真实地点和时段 |
| rank | 从 1 开始，按相似度降序，同分按参考清单顺序 |
| reference_id | 参考图 image_id |
| reference_path | 相对于 campus-vpr 根目录的路径 |
| place_id | 候选参考图的地点，供投票和地图查表 |
| similarity | 余弦相似度 |

同地点不同视角保留各自排名。C 按前 K 张参考图中是否有真实地点评测。D 可用 P06_C_front 核对，前五名依次为 P06、P06、P14、P18、P14，首位为 P06_A_front，相似度约 0.6587。

## 检索方法与正式测速

只读取清单中的 reference 建库，query_day 和 query_dusk 共用同一库。按 EXIF 校正方向，转换 RGB，双三次插值等比缩放并居中裁剪至 224×224。像素除以 255，按 RGB 均值 (0.485, 0.456, 0.406) 和标准差 (0.229, 0.224, 0.225) 标准化。取最后一层首个 token 的 384 维 CLS 特征，L2 归一化后用 NumPy 矩阵乘法精确检索。地点标签仅用于返回候选信息及事后核对。

正式版 DINOv2 白天、傍晚的 Recall@1 均为 60/60。该结果限于同一批地点的定点复拍。

ONNX Runtime CPU，算子内 4 线程，逐张推理。用首张查询预热一次后计时，从打开图片到返回候选，含解码、预处理、推理和排序，不含加载模型、建库、预热和写文件。[正式测速记录](campus-20/run.json) 使用 macOS ARM64，120 张平均 373.224 ms，中位数 277.245 ms，P95 为 1052.805 ms。跨设备耗时不可直接比较。

## 参考视角消融

在仓库根目录用 Python 标准库运行 `python direction-b/campus-20/view_ablation.py`，生成 [240 条逐图结果](campus-20/view_ablation.csv)。脚本读取 B 的正式候选和 [C 的 ResNet50 候选](../direction-c/results/resnet50/campus-20/candidates.csv)，无需模型或原图。

以正面查询为例，完整库包含 20 个地点各 3 张照片。排除同方向组去掉全部正面图，保留左、右两张。保留同方向组分别去掉左侧图或右侧图，两种方案各算一次并等权平均。左、右查询按同一规则轮换。两组每次均有 40 张参考图、20 个地点。每张查询都参与两种保留方案，因此每模型仍只有 120 张独立编号的查询。

按原排名取第一张未被移除的照片，因候选间相对顺序不变，该结果等同于在对应子库重排后的首位。所有查询的三种删除方案均可从原 Top-10 确定首位。若前十名全部被排除，脚本报错并要求扩大候选范围。

| 模型 | 原始 R@1 | 排除同方向后白天 | 排除同方向后傍晚 | 排除同方向后合计 |
| --- | ---: | ---: | ---: | ---: |
| DINOv2 Small | 120/120 | 56/60 | 55/60 | 111/120（92.50%） |
| ResNet50 | 110/120 | 54/60 | 46/60 | 100/120（83.33%） |

### 同规模对照

| 模型 | 保留同方向（40 张） | 排除同方向（40 张） | R@1 差值 |
| --- | ---: | ---: | ---: |
| DINOv2 Small | 240/240（100%） | 111/120（92.50%） | +7.50 个百分点 |
| ResNet50 | 223/240（92.92%） | 100/120（83.33%） | +9.58 个百分点 |

[分时段汇总](campus-20/view_ablation_summary.csv) 中 kept_hits_two_trials 是两种保留方案的合计命中次数，除以查询数的两倍得到保留组命中率。gap_pp 由未取整的比率相减得到。逐图表中 original_rank 是排除同方向后首位图在原库中的排名，control1、control2 分别记录两种保留方案移除的方向、首位图及命中标记，control_mean 为两次命中的均值。

相同库规模下，两种模型在保留同方向参考图时均更容易命中。该结果适用于定点复拍和清单中的三个方向标签，未测量精确相机角度。方向标签只用于离线消融，Demo 使用完整库。

## 报告与答辩插图

[系统架构](figures/architecture.png) · [河东餐厅检索过程](figures/retrieval.png) · [同规模视角对照](figures/view_ablation.png)

三图均为 3200 × 1800 PNG。先按上文生成消融表，再从仓库根目录运行 `direction-b\.venv\Scripts\python.exe direction-b/make_figures.py`。脚本使用 Pillow 和 Windows 微软雅黑，读取正式候选、校园照片、地点表、底图与消融汇总。图中查询 P06_C_front 的两张河东餐厅参考图分列前两名，P14 同获两票，按最高排名打破平票。
