# 方向 C｜检索模型对比

从仓库根目录运行。Python 3.12，依赖见 requirements.txt。评测已有候选只用标准库。

[组内交接](HANDOFF.md)

## 复核已有结果

```powershell
python -m unittest discover -s direction-c -v
python direction-c/evaluate.py
python direction-c/compare_public.py
python direction-c/visualize.py
```

汇总输出到 results/summary.csv 和 results/recall.png。可用 --group campus-20 单独评测，输出 results/campus-20.csv。缺少模型文件时跳过该项，候选不完整时中止。results 下按模型和数据集分别保存逐图明细。校园的 to_A.csv 按前五张回传，to_D.csv 为首位预测。DINOv2 使用 B 现成候选，无需重新推理。

## ResNet50 对照实验

```powershell
python -m pip install -r direction-c/requirements.txt
curl.exe -fL --retry 3 -C - -o direction-c/resnet50-11ad3fa6.pth https://download.pytorch.org/models/resnet50-11ad3fa6.pth
python direction-c/resnet50.py --smoke
python direction-c/resnet50.py
python direction-c/evaluate.py --group campus-20
```

使用 torchvision ResNet50 IMAGENET1K_V2 权重，去掉分类层，提取 2048 维全局平均池化特征并做 L2 归一化。与 B 相同，先校正 EXIF 方向，转 RGB，双三次中心裁剪至 224×224，使用 ImageNet 均值和标准差。按余弦相似度降序检索，相同时按清单顺序。CPU 最多 4 线程。smoke 仅使用通过文件哈希校验的参考图和最多五张查询，写入 smoke/，不参与评测。

校园固定使用 direction-a/images.csv，60 张参考图，白天和傍晚各 60 张。前 K 张图片保留重复地点，命中任意同地点即正确，未命中仍计入分母。P17、P20 地点标签已确认。清单缺少准确的拍摄时间，按轮次分组。数据采用 f8c2989 的正式 20 点版本，校园照片使用 Git HEAD 中的文件哈希校验。

## 公开集

参考 [SPEDTEST](../direction-b/sped-test/README.md) 和 [Gardens Point](../direction-b/gardens-point/README.md) 准备原图。代码复用 B 的清单，严格匹配 positive_reference_id。SPEDTEST 共 607 次查询，Gardens Point 按 view、night、both 分开，各 200 次，容差为零。

```powershell
foreach ($group in 'sped-test','gardens-point/view','gardens-point/night','gardens-point/both') {
    python direction-c/resnet50.py --group $group
}
python direction-c/evaluate.py
python direction-c/visualize.py
```

公开集仅比较准确率。校园效率单独同机复测，见下文。

## 本地分步运行
从仓库根目录执行 python direction-c/campus.py。脚本检查本地权重和图片，条件不足时只试跑或汇总已有候选，跳过无效候选并提示。完整数据备齐后重新执行即可生成正式结果。


## 公开数据集对照结果

两个模型按同一份正样本编号计算 Recall，表中按 @1 / @5 / @10 列出百分比。DINOv2-small 复核 B 的候选，ResNet50 由 C 在 CPU 上重新推理。

| 实验 | 查询数 | DINOv2-small | ResNet50 |
|---|---:|---:|---:|
| SPEDTEST | 607 | 54.04 / 74.14 / 80.07 | 43.82 / 61.45 / 67.71 |
| Gardens 视角 | 200 | 19 / 79 / 92.5 | 27 / 74 / 92 |
| Gardens 昼夜 | 200 | 26 / 71 / 84 | 17 / 44.5 / 62.5 |
| Gardens 视角与昼夜 | 200 | 15 / 51.5 / 72 | 9.5 / 30 / 44.5 |

视角组中 ResNet50 首位多命中 16 张，但前五名少命中 10 张。两个含昼夜变化的组中，DINOv2 在三个 K 值上都占优。Gardens 的夜间帧 179 和 183 图像内容重复，主结果沿用 B 的原始编号分别计分。三组共用部分图像，不能视作 600 个独立场景。

默认从 .venv 下读取压缩包。其他环境可按 B 的说明获取压缩包，通过 --archive 指定路径。以下命令从仓库根目录执行，自动核查压缩包和每张图片，保留 B 的清单与候选。

```powershell
.venv/Scripts/python.exe direction-c/public_bench.py SPEDTEST
.venv/Scripts/python.exe direction-c/public_bench.py GardensPointWalking
.venv/Scripts/python.exe direction-c/evaluate.py
.venv/Scripts/python.exe direction-c/compare_public.py
.venv/Scripts/python.exe direction-c/visualize.py
```

[对比表](results/public_comparison.csv) 按组给出两模型命中数、百分点差和配对结果。[逐图排名](results/public_ranks.csv) 的空值代表前十未命中。关联时使用 dataset 和 query_id 两列。
## 典型错误案例

准备好两份公开集原图后，从仓库根目录先运行 python direction-c/evaluate.py，再运行 python direction-c/cases.py，在 results/cases 下 生成四张 1920×1080 对照图、完整错误索引 errors.csv 和本地浏览页 index.html。渲染需要 Windows 微软雅黑字体。浏览页在当前目录直接打开，使用仓库中的原图，单独复制 HTML 无法显示照片。PNG 可独立放入汇报。

筛选条件为至少一个模型首位错误。校园 10 条、SPEDTEST 382 条、Gardens Point 视角组 183 条、昼夜组 184 条、联合变化组 193 条。图中 8 条为人工选取的示例，整体表现以全量评测为准。排名留空代表前十未命中。

## 校园同机效率复测

Intel Core i5-13500H，Windows 11，CPU 算子内 4 线程，单图 224×224。两模型共用 B 的图像预处理及 Top-10 排序。每个模型每轮先预热前 10 张查询，再按清单依次查询 120 张，参考库 60 张。第 1、3 轮先测 DINOv2，第 2 轮先测 ResNet50。计时从打开文件到返回候选，包含读取、解码、预处理、特征提取、归一化、相似度计算及排序。排除权重加载、建库、预热和写盘。未清空系统文件缓存。

| 实现 | 平均 ms | 中位数 ms | P95 ms | Recall@1 |
|---|---:|---:|---:|---:|
| DINOv2-small / ONNX Runtime 1.32.0 | 114.687 | 73.735 | 201.548 | 100% |
| ResNet50 / PyTorch 2.7.0 | 142.110 | 89.328 | 269.229 | 91.67% |

每模型合并 360 次计时计算分位数（线性插值），对应 120 个不同查询。耗时受推理框架和设备影响。使用 [逐图计时](results/efficiency/latency.csv)、[分轮及总表](results/efficiency/summary.csv)、[环境记录](results/efficiency/environment.json) 和 [对比图](results/efficiency/latency.png) 复核。

先按上文准备 C 依赖、ResNet50 权重及校园照片，再从仓库根目录运行。复测会覆盖本地效率结果。

```powershell
python -m pip install onnxruntime==1.32.0
python direction-d/download_model.py
python direction-c/benchmark.py
python direction-c/check_latency.py
```
