# SPEDTEST | 给 C 的公开基准交接

采用 [VPR-datasets-downloader 的 SPEDTEST 配对方案](https://github.com/gmberton/VPR-datasets-downloader/blob/main/download_sped.py)，用于检验外观变化下的地点检索。固定视角有利于和校园定点复拍实验对照。数据不含本项目的白天、傍晚分组，两套数据分别报告。

## 固定划分与真值

- [images.csv](images.csv) 共 1,214 行数据。按 split 筛选 reference 和 query 各 607 张。path 相对于 campus-vpr 根目录，sha256 为原图文件摘要。使用全部测试图片，无训练、调参或随机重划分。
- [ground_truth.csv](ground_truth.csv) 每个 query_id 对应唯一 positive_reference_id，已逐条核对原包 ground_truth_new.npy。比如 query/0000000.jpg 的唯一正样本是 ref/0000000.jpg，对应 sped_0000000_query 和 sped_0000000_ref，二者的地点均为 sped_0000000。无地理距离阈值。
- [candidates.csv](candidates.csv) 每个查询在全库检索，保留前 10 张，共 6,070 行。按 query_id 分组，按 rank 数值升序排列。place_id 属于候选参考图。C 的模型使用相同图像、ID 和列名，将 model 换为对应模型名。提特征时只输入图像像素，文件名与地点标签仅供关联和评测。
- 对每个 K，统计前 K 个 reference_id 中包含正确参考图的查询数，除以 607。未命中的查询保留在分母。与校园数据相比，每个地点仅有一张参考图。

## 运行和核验

从 campus-vpr 根目录运行。只复核现有 CSV 时执行 `python direction-b/sped_check.py` 即可，无需下载图片或安装模型。

运行对照实验先按 [环境说明](../README.md) 准备 Python 依赖。以下命令下载并校验 [SPEDTEST 原包](https://surfdrive.surf.nl/files/index.php/s/sbZRXzYe3l0v67W/download?path=%2F&files=SPEDTEST.zip)，将照片放入 direction-b/SPEDTEST，重新生成清单和真值。已有原包可跳过下载。

```powershell
$pythonB = ".\direction-b\.venv\Scripts\python.exe"
curl.exe -fL --retry 2 -o direction-b/SPEDTEST.zip 'https://surfdrive.surf.nl/files/index.php/s/sbZRXzYe3l0v67W/download?path=%2F&files=SPEDTEST.zip'
& $pythonB direction-b/sped.py --prepare-only
```

原包 SHA-256 为 `83900c358c003c9d2fa107eef40b8239891c50e725935ffcda4effa67c07026e`。原图、压缩包和索引仅本地保存。复跑 B 需另按环境说明下载模型，以下命令覆盖本目录实验输出。

```powershell
& $pythonB direction-b/sped.py
& $pythonB direction-b/sped_check.py
```

## 实验记录

DINOv2 Small，224×224 中心裁剪，384 维 CLS 特征，L2 归一化和余弦相似度精确检索。相同分数按清单顺序排名。[run.json](run.json) 保存环境、权重摘要、清单摘要和逐图耗时。C 对比耗时时请在同一机器上逐张运行，CPU 算子内 4 线程，预热一次。从打开查询图片到返回 Top-10，包含解码、预处理、推理和排序，排除模型加载、建库、预热和文件写入。

| 指标 | 命中数 / 查询数 | Recall |
| --- | --- | --- |
| @1 | 328 / 607 | 54.04% |
| @5 | 450 / 607 | 74.14% |
| @10 | 486 / 607 | 80.07% |

平均 84.243 ms，中位数 86.041 ms，P95 为 99.673 ms。首条查询 sped_0000000_query 首位命中 sped_0000000_ref，相似度 0.869912。

按原包 ReadMe.txt 要求引用 Chen, Z., Liu, L., Sa, I., Ge, Z. & Chli, M. (2018). Learning context flexible attention model for long-term visual place recognition. IEEE Robotics and Automation Letters, 3(4), 4015–4022.
