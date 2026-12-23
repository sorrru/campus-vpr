# 方向 D｜校园地点投票与地图 Demo

## 报告与答辩

- [方向 D 报告章节（Word）](deliverables/direction-d-report.docx)
- [方向 D 答辩页（PowerPoint，含讲稿备注）](deliverables/direction-d-defense.pptx)

## 复算候选投票

```sh
python direction-d/evaluate.py
```

复算只用 Python 标准库。程序用 A 的 [images.csv](../direction-a/images.csv) 取得查询真值，按查询 ID 读取 B 的 [DINOv2 正式候选](../direction-b/campus-20/candidates.csv)，逐张核对 C 的 [Top-1 预测](../direction-c/results/dinov2/campus-20/to_D.csv)。若查询集合、首位地点、参考图或相似度不一致，程序会报错。

基线直接采用第 1 名的地点。投票取排名前 5 的参考照片，每张一票，同一地点的多个视角分别计数。票数并列最高时，选择并列地点中最早出现者。两种方法各预测一个地点，按地点 ID 是否等于真值计分。

程序默认更新 [汇总表](results/summary.csv)、[逐图预测](results/predictions.csv) 和 [预测变化案例](results/cases.csv)。用 `--out` 可指定其他输出目录。结果和案例说明见 [交接说明](HANDOFF.md)。

## 启动校园地图

使用 Python 3.12 或 3.13。Windows 可双击 `direction-d/start-windows.bat`。也可以运行下列命令，macOS 或 Linux 上按实际安装情况使用 python3。

```sh
python direction-d/start.py
```

首次启动会创建本地虚拟环境，安装 [B 的依赖](../direction-b/requirements.txt)，检查并在缺少时下载 B 指定的 DINOv2 权重。已配置好 B 的环境和权重时，可直接用该环境的 Python 运行 `python direction-d/app.py`。浏览器地址为 http://127.0.0.1:8501/ 。按 Ctrl+C 停止。

- **正式样例**可直接读取候选表。若只需查看样例，可用 `python direction-d/start.py --replay` 跳过模型下载。点击“Top-1 首选”和“Top-5 投票”可切换标点，点击参考图可放大。
- **上传照片**调用 B 的 [Retriever.query](../direction-b/retrieval.py)，取五张候选，和离线评测共用 [投票函数](fusion.py)。地点名称和像素坐标来自 A 的 [places.csv](../direction-a/places.csv)，标在 [校园底图](../direction-a/campus-map.png) 上。首次查询要建立参考库，需保留 A 的正式照片。
- **测试输入**为 [clocktower-extra.jpg](examples/clocktower-extra.jpg)。上传后两种预测均应为 P04 老图书馆钟楼。该图来自 [早期清单的钟楼照片](https://github.com/sorrru/campus-vpr/blob/23516e3/direction-a/photos/pending/north/P04_C_front.jpg)，与正式清单中的图片内容不同。仅用于测试上传，不参与 120 张正式查询的统计。

## 三个演示页面

1. **视觉定位**。可切换河东餐厅、图书馆等正式样例，也可上传照片。点击两种预测可以切换地图标记，地图右侧的总览和定位按钮分别显示全部点位、返回预测地点。
2. **融合分析**。保留当前照片，显示 DINOv2 检索流程、五张候选图的余弦相似度、各地点票数和预测依据。相同颜色代表同一地点。可对照[图书馆的误判过程](screenshots/fusion.jpg)。
3. **实验结果**。按全部、白天、傍晚筛选，查看[命中率与案例](screenshots/results.jpg)。点击命中或误判案例进入对应的融合分析。页面调用与 `evaluate.py` 相同的统计逻辑，只统计正式查询，不计入用户上传。

网页资源均在本地加载。启动后请保留命令行窗口。更新版本时先停止旧服务，合并新的 `direction-d` 目录并替换同名文件，保留原有的 `.venv`。更新后重新启动，再按 Ctrl+F5 刷新网页。
