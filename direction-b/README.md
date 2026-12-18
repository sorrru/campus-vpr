# 方向 B | 校园 DINOv2 检索

先看 [方向 B 交接说明](HANDOFF.md)，按 A、C、D 分工查找数据、接口和验收样例。

正式数据的候选、逐图评测、分时段 Recall 和复跑命令见 [校园 20 点检索评测](campus-20/README.md)。

## 含东段和东南段的 18 点版本

从仓库根目录运行 `direction-b\.venv\Scripts\python.exe direction-b/campus18.py` 重建 [清单](campus-18/images.csv) 并生成 [Top-10 候选](campus-18/candidates.csv) 和 [测速记录](campus-18/run.json)。清单路径相对 direction-a，候选路径相对仓库根目录。仅用 photos/paired 中的 18 个完整点，排除待补 A 轮的 P04 和正式范围外的 P18。P17、P20 标签仍待确认。清单以文件名标注，保留 A 已有备注。

54 张参考图，白天和傍晚各 54 张查询，按地点 ID 两组首位各命中 54/54。C 按 query_id 关联清单 image_id，D 做 Top-5 投票时只取 rank <= 5。以下示例显式使用 18 点清单。省略清单参数时默认读取 direction-a/images.csv。

[Gardens Point 昼夜与横向视角对比](gardens-point/README.md) 提供三组独立的划分、真值、Top-10 候选及复算方法。

公开基准见 [SPEDTEST 数据划分、真值及复现说明](sped-test/README.md)。运行公开实验使用同一环境和权重，单独缓存索引并保存结果。

以下 PowerShell 命令从 campus-vpr 根目录运行。本机已配置好环境和权重，可直接运行查询。新检出仓库时先完成环境准备。

## 查询和批量实验

```powershell
$pythonB = ".\direction-b\.venv\Scripts\python.exe"
& $pythonB direction-b/retrieval.py query --manifest direction-b/campus-18/images.csv --image direction-a/photos/paired/east/P06_C_front.jpg -k 5
& $pythonB direction-b/retrieval.py batch --manifest direction-b/campus-18/images.csv --out direction-b/campus-18 -k 10
```

单图命令在终端打印 JSON，--image 可换成任意本地照片。批量命令覆盖 [候选表](campus-18/candidates.csv) 和 [运行记录](campus-18/run.json)。正式数据可加 `--out direction-b/results-formal` 保留联调结果。需要 Recall@10 时用 `-k 10`。

两条命令首次运行都会建立 reference.npz。程序启动时按参考图内容、顺序、模型、预处理版本及依赖检查缓存。A 更新清单后重新创建 Retriever 或重启 Demo，重新运行 batch。单独强制重建可执行 `& $pythonB direction-b/retrieval.py build --manifest direction-b/campus-18/images.csv`。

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

engine = Retriever(manifest=root / "direction-b/campus-18/images.csv")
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
| query_id | 对应 [images.csv](campus-18/images.csv) 的 image_id，可关联真实地点和时段 |
| rank | 从 1 开始，按相似度降序，同分按参考清单顺序 |
| reference_id | 参考图 image_id |
| reference_path | 相对于 campus-vpr 根目录的路径 |
| place_id | 候选参考图的地点，供投票和地图查表 |
| similarity | 余弦相似度 |

同地点不同视角保留各自排名。C 按前 K 张参考图中是否有真实地点评测。D 可用 P06_C_front 核对，前五名依次为 P06、P06、P14、P14、P10，首位为 P06_A_front，相似度约 0.6587。

## 方法与本次联调

只读取清单中的 reference 建库，query_day 和 query_dusk 共用同一库。按 EXIF 校正方向，转换 RGB，双三次插值等比缩放并居中裁剪至 224×224。像素除以 255，按 RGB 均值 (0.485, 0.456, 0.406) 和标准差 (0.229, 0.224, 0.225) 标准化。取最后一层首个 token 的 384 维 CLS 特征，L2 归一化后用 NumPy 矩阵乘法精确检索。地点标签仅用于返回候选信息及事后核对。

当前 18 个地点、54 张参考图，白天和傍晚各 54 张查询。两组 Top-1 均命中 54/54。P17、P20 标签待确认，正式结果以冻结清单及 C 的统一评测为准。

ONNX Runtime CPU，算子内 4 线程，逐张推理。用首张查询预热一次后计时，从打开图片到返回候选，含解码、预处理、推理和排序，不含加载模型、建库、预热和写文件。108 张平均 192.682 ms，中位数 178.590 ms，P95 为 314.107 ms。run.json 保存清单和权重摘要、环境及逐图耗时。
