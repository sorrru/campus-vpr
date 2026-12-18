# Gardens Point Walking | 给 C 的实验说明

数据来自 Glover 与 Milford 的 [Day and Night, Left and Right v1](https://doi.org/10.5281/zenodo.4590133)。只用 GardensPointWalking.zip 中的校园步行图像。Zenodo 公布的 MD5 为 `1284fe9747dd5cb3e6c3358b37ae361f`。每条路线包含 Image000.jpg 至 Image199.jpg，按[同编号对应位置](https://github.com/mchancan/deepseqslam)构造配对。全部用于测试，无训练和调参划分。

## 三组独立实验

| 目录 | 参考库 200 张 | 查询集 200 张 | 主要变化 |
| --- | --- | --- | --- |
| [view](view/) | day_left | day_right | 白天从步道左侧换到右侧 |
| [night](night/) | day_right | night_right | 保持步道右侧，从白天换到夜晚 |
| [both](both/) | day_left | night_right | 从白天左侧换到夜晚右侧 |

每组单独建库。view 与 both 共用白天左侧库，night 与 both 共用夜晚右侧查询。共有 600 张原图，三组包含 600 次查询，其中 400 张不同查询图。请按实验名和 query_id 联合关联结果，避免将不同库的排名混合。不要把三组拼成一个 600 张参考库，也不要将三组视为独立样本合并求平均。

## C 的输入与输出

每个目录均提供以下文件。

- images.csv 包含 image_id、相对 campus-vpr 的 path、place_id、route、从 0 起算的 frame、文件 sha256 和 split。只将 reference 加入检索库，逐张用 query 检索。编号和路线不参与模型打分。
- ground_truth.csv 中的 positive_reference_id 是严格匹配的唯一正样本。以 night 为例，gp_night_right_007 对应 gp_day_right_007，地点均为 gp_007。
- candidates.csv 采用与 SPEDTEST 一致的七列格式。每张查询保留相似度最高的 10 张参考图，rank 从 1 开始，place_id 为参考图地点。C 另存自己的结果，保留相同 ID 和排名方向，修改 model 列。
- per_query.csv 给出真实配对、首位预测及两种规则下首次命中的排名。空值表示前 10 未命中。run.json 给出环境、清单与模型摘要、逐图耗时。

主指标采用同编号严格匹配。补充指标允许查询与参考的 frame 绝对差不超过 2，边界不循环。例如第 0 帧只接受 0、1、2。这个容差由本项目选定，用来检查结果对相邻位置的敏感性。两种规则均按前 K 个候选至少命中一次的查询数除以 200 计算，K 取 1、5、10。没有使用 GPS 距离或序列平滑。

## 运行方式

在 campus-vpr 根目录打开 PowerShell。若只需复算已有候选，运行 `python direction-b/gardens_check.py` 即可。该脚本仅用标准库，会核对每组清单、真值、候选 ID、路径和排序，并重新生成 per_query.csv 和 summary.csv。

在另一台电脑上按 [B 环境说明](../README.md) 安装依赖。准备 C 的输入时无需下载 DINOv2 权重。已有压缩包可跳过下载。

```powershell
$pythonB = ".\direction-b\.venv\Scripts\python.exe"
curl.exe -fL --retry 2 -o direction-b/GardensPointWalking.zip 'https://zenodo.org/records/4590133/files/GardensPointWalking.zip?download=1'
& $pythonB direction-b/gardens.py --prepare-only
```

复跑 B 时还需按环境说明准备权重。以下命令会重新解压、生成划分并覆盖三组结果。原图保存在 direction-b/GardensPointWalking，参考索引按路线分别缓存。

```powershell
& $pythonB direction-b/gardens.py
```

与校园和 SPEDTEST 使用同一个 DINOv2 Small ONNX 编码器。按 EXIF 校正方向、转 RGB、居中裁剪缩放到 224×224，按 ImageNet 均值和标准差归一化。取最后一层 384 维 CLS 向量，L2 归一化后计算余弦相似度，同分按清单顺序。每组预热一次，CPU 算子内 4 线程，逐张计时。计时涵盖打开图片、解码、预处理、推理和检索，排除建库、加载模型、预热和写文件。C 比较速度时应使用同一设备及计时范围。

## DINOv2 Small 实测结果

[汇总表](summary.csv) 中 tolerance 为允许的帧差，queries 为参与计算的查询数。mean_ms 是整组 200 张的原始平均耗时，补充规则直接复用候选。

| 条件 | 严格 R@1 | R@5 | R@10 | ±2 帧 R@1 | R@5 | R@10 | 平均耗时 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 横向视角 | 19% | 79% | 92.5% | 81% | 98.5% | 99.5% | 90.937 ms |
| 昼夜 | 26% | 71% | 84% | 73.5% | 94.5% | 97.5% | 88.991 ms |
| 昼夜和视角 | 15% | 51.5% | 72% | 61% | 87.5% | 95% | 85.556 ms |

同样的夜间右侧查询，参考库从白天右侧换到白天左侧后，严格 R@5 从 71% 降至 51.5%，少命中 39 张。白天左右侧实验中有 124 张查询的首位结果与真值相差 1 或 2 帧，说明严格排名对相邻帧区分很敏感。单独变化的两组在严格和宽松 R@1 下排序互换，不能断言哪一种变化总是更难。

夜间图像为 640×360，白天为 960×540。路线没有夜间左侧，无法完整分离光照、分辨率、走位等因素。帧差不等于固定米数。

### 重复图核查

600 个文件共 599 个 SHA-256。night_right 的 Image179.jpg 和 Image183.jpg 内容相同，编号和严格真值不同。两者只参与查询，各组均无跨库完全相同文件。主结果保留原始编号。作为补充，三组都剔除查询编号 179 和 183，保留 200 张参考图。严格 R@1 依次为 38/198、52/198、30/198，排序不变。
