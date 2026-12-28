"""Render 3200x1800 report and defense figures for Direction D from verified CSV tables."""
import csv
import math
import os
from functools import lru_cache
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

from evaluate import Campus

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
OUT = HERE / 'figures'
FONTS = Path(os.environ.get('WINDIR', 'C:/Windows')) / 'Fonts'
S = 2

INK = '#14233C'
MUTED = '#55657E'
BRAND = '#514CDB'
TEAL = '#087964'
AMBER = '#C47714'
CORAL = '#BE4126'
SLATE = '#7C8BA1'
BG = '#F5F7FC'
WHITE = '#FFFFFF'
LINE = '#DCE3EE'


def read_csv(path):
    with path.open(encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))


@lru_cache(maxsize=64)
def get_font(size, bold=False):
    candidates = ['msyhbd.ttc', 'simhei.ttf'] if bold else ['msyh.ttc', 'simsun.ttc']
    for name in candidates:
        p = FONTS / name
        if p.is_file():
            return ImageFont.truetype(str(p), int(size * S))
    style = 'Bold' if bold else 'Regular'
    fallback = Path(f'/usr/share/fonts/opentype/noto/NotoSansCJK-{style}.ttc')
    custom = os.environ.get('CAMPUS_FONT_BOLD' if bold else 'CAMPUS_FONT') or os.environ.get('CAMPUS_FONT')
    if custom:
        return ImageFont.truetype(custom, int(size * S))
    if fallback.is_file():
        return ImageFont.truetype(str(fallback), int(size * S), index=2)
    raise FileNotFoundError('请安装微软雅黑、Noto Sans CJK 或指定 CAMPUS_FONT 中文字体路径。')


class Canvas:
    def __init__(self, number, title, subtitle):
        self.im = Image.new('RGB', (1600 * S, 900 * S), BG)
        self.d = ImageDraw.Draw(self.im)
        self.box(0, 0, 1600, 9, BRAND)
        self.text(60, 48, 'CAMPUS VPR    /    DIRECTION D · FUSION & MAP LOCALIZATION', 19, BRAND, True)
        self.text(1540, 48, number, 20, MUTED, True, anchor='rm')
        self.text(58, 108, title, 42, INK, True)
        self.text(60, 166, subtitle, 22, MUTED)

    def box(self, x, y, w, h, fill, radius=0, outline=None, width=1):
        self.d.rounded_rectangle(
            (x * S, y * S, (x + w) * S, (y + h) * S),
            radius=radius * S,
            fill=fill,
            outline=outline,
            width=int(width * S),
        )

    def text(self, x, y, txt, size=20, color=INK, bold=False, anchor='lm'):
        self.d.text((x * S, y * S), str(txt), font=get_font(size, bold), anchor=anchor, fill=color)

    def line(self, pts, color=LINE, width=2):
        self.d.line([(x * S, y * S) for x, y in pts], fill=color, width=max(1, int(width * S)))

    def circle(self, cx, cy, r, fill=None, outline=None, width=2):
        self.d.ellipse(
            ((cx - r) * S, (cy - r) * S, (cx + r) * S, (cy + r) * S),
            fill=fill,
            outline=outline,
            width=int(width * S),
        )

    def arrow(self, x1, y1, x2, y2, color=CORAL, width=3):
        self.line([(x1, y1), (x2, y2)], color=color, width=width)
        ang = math.atan2(y2 - y1, x2 - x1)
        L = 13
        p1 = (x2 - L * math.cos(ang - 0.45), y2 - L * math.sin(ang - 0.45))
        p2 = (x2 - L * math.cos(ang + 0.45), y2 - L * math.sin(ang + 0.45))
        self.d.polygon([(x2 * S, y2 * S), (p1[0] * S, p1[1] * S), (p2[0] * S, p2[1] * S)], fill=color)

    def finish(self, name, note):
        self.line([(60, 824), (1540, 824)], LINE, 1.5)
        self.text(60, 858, note, 18, MUTED)
        OUT.mkdir(exist_ok=True, parents=True)
        self.im.save(OUT / f'{name}.png')


def figure_fusion_comparison():
    summary = read_csv(HERE / 'results/fusion_summary.csv')
    table = {(r['model'], r['method']): r for r in summary if r['split'] == 'all'}

    c = Canvas(
        '01    /    候选融合与级联优化',
        '双模型六种检索融合策略的地点命中率与纠错对比',
        '完整库中，DINOv2 的加权投票恢复到 120/120。ResNet50 的级联方案纠正 7 次首位误判，未引入新错误。',
    )

    c.box(60, 214, 930, 584, WHITE, radius=18, outline=LINE)
    c.text(90, 254, '完整参考库（60 张）· 120 张跨时段查询地点命中率', 22.5, INK, True)
    c.box(682, 242, 16, 16, BRAND, radius=4)
    c.text(706, 250, 'DINOv2 Small', 17, INK, True)
    c.box(838, 242, 16, 16, TEAL, radius=4)
    c.text(862, 250, 'ResNet50', 17, INK, True)

    methods = [
        ('E0', 'Top-1 首选 (基线)'),
        ('E1', 'Top-5 等权投票'),
        ('E2', 'Top-5 加权投票 (τ=0.05)'),
        ('Adaptive', '分差自适应融合'),
        ('E6', '按需几何重排 (SIFT)'),
        ('Cascade', '★ 几何+加权级联'),
    ]

    x0, x1 = 308, 822  # leaves >=150px on the right for "100.00% (120/120)"
    for pct in (80, 85, 90, 95, 100):
        xp = x0 + (pct - 80) / 20 * (x1 - x0)
        c.line([(xp, 290), (xp, 742)], '#EDF1F7', 1.5)
        c.text(xp, 764, f'{pct}%', 16, MUTED, anchor='mm')

    for idx, (code, label) in enumerate(methods):
        y = 314 + idx * 73
        if code == 'Cascade':
            c.box(76, y - 16, 898, 62, '#EEFBF6', radius=10)
        d_row = table['dinov2-small', code]
        r_row = table['resnet50-v2', code]
        d_pct = float(d_row['accuracy_pct'])
        r_pct = float(r_row['accuracy_pct'])

        c.text(90, y + 14, label, 17.5, TEAL if code == 'Cascade' else INK, code in ('E2', 'Cascade'))

        dw = max(8, (d_pct - 80) / 20 * (x1 - x0))
        rw = max(8, (r_pct - 80) / 20 * (x1 - x0))
        c.box(x0, y - 6, dw, 17, BRAND, radius=5)
        c.text(x0 + dw + 10, y + 2, f"{d_pct:.2f}% ({d_row['hits']}/120)", 14.5, INK, True)

        c.box(x0, y + 17, rw, 17, TEAL, radius=5)
        c.text(
            x0 + rw + 10, y + 25,
            f"{r_pct:.2f}% ({r_row['hits']}/120)",
            14.5, TEAL if code == 'Cascade' else MUTED, code == 'Cascade',
        )

    c.box(1018, 214, 522, 584, WHITE, radius=18, outline=LINE)
    c.text(1048, 254, '两阶段级联决策机制与纠错收益', 22.5, INK, True)

    steps = [
        ('1. 异地点分差筛选', '计算首位与次高异地点余弦分差 Δ', 'Δ 高于本折阈值时直接输出 Top-1，跳过局部匹配', '#F2F4FF', BRAND),
        ('2. 按需 SIFT+RANSAC 验证', '分差不超过本折阈值时检验前 3 名', '检出有效单应内点 (I≥8, I/M≥25%) → 采纳几何重排', '#EEFBF6', TEAL),
        ('3. 几何失效时加权兜底', '前三候选均无有效几何支撑时', '采用 E2 的多视角指数加权投票结果', '#FFF7EA', AMBER),
    ]
    for i, (st, l1, l2, bg_col, bar_col) in enumerate(steps):
        sy = 292 + i * 114
        c.box(1048, sy, 462, 94, bg_col, radius=12)
        c.box(1048, sy, 7, 94, bar_col, radius=4)
        c.text(1070, sy + 24, st, 18, bar_col, True)
        c.text(1070, sy + 52, l1, 15.5, INK)
        c.text(1070, sy + 75, l2, 14.5, MUTED)

    c.box(1048, 642, 462, 130, '#1B2544', radius=14)
    c.text(1072, 672, 'ResNet50 相对 Top-1 的变化', 17.5, '#DCE4FF', True)
    c.text(1072, 706, '• E1 等权投票：纠正 3 张 / 误改 5 张 → 净 −2 张 (90.00%)', 15, '#FFD3C9')
    c.text(1072, 732, '• E2 加权投票：纠正 3 张 / 误改 2 张 → 净 +1 张 (92.50%)', 15, '#E8ECFF')
    c.text(1072, 758, '• Cascade 级联：纠正 7 张 / 误改 0 张 → 净 +7 张 (97.50%)', 15.5, '#7CF5D4', True)

    c.finish(
        'fusion_comparison',
        '数据来源：direction-d/results/fusion_summary.csv · 温度参数 τ=0.05 预先固定，分差阈值采用五折第 20 百分位（DINOv2 触发 29 张，ResNet50 触发 25 张）。',
    )


def figure_risk_coverage():
    rc = read_csv(HERE / 'results/risk_coverage.csv')
    res_full = [r for r in rc if r['model'] == 'resnet50-v2' and r['condition'] == 'full']
    dino_cross = [r for r in rc if r['model'] == 'dinov2-small' and r['condition'] == 'cross']

    c = Canvas(
        '02    /    分差可靠性与风险覆盖率',
        '按异地点分差 Δ 排序的风险–覆盖率曲线与三级置信度提示',
        'ResNet50 完整库按分差排序后，前 96 张的 Top-1 均命中。覆盖全部 120 张时，级联将错误率从 8.33% 降至 2.50%。',
    )

    def draw_rc_panel(px, title, sub, rows, series, max_risk, reference_cov):
        c.box(px, 214, 726, 464, WHITE, radius=18, outline=LINE)
        c.text(px + 30, 250, title, 22, INK, True)
        c.text(px + 30, 280, sub, 15.5, MUTED)

        gx0, gy0, gw, gh = px + 78, 383, 608, 227
        for r_tick in range(0, max_risk + 1, 2 if max_risk <= 10 else 3):
            yy = gy0 + gh - (r_tick / max_risk) * gh
            c.line([(gx0, yy), (gx0 + gw, yy)], '#EDF1F7', 1.5)
            c.text(gx0 - 12, yy, f'{r_tick}%', 15, MUTED, anchor='rm')

        for cov_tick in (20, 40, 60, 80, 100):
            xx = gx0 + (cov_tick / 100) * gw
            c.line([(xx, gy0), (xx, gy0 + gh)], '#F3F5FA', 1)
            c.text(xx, gy0 + gh + 24, f'{cov_tick}%', 15, MUTED, anchor='mm')
        c.text(gx0 + gw / 2, gy0 + gh + 48, '纳入查询覆盖率（按分差 Δ 从高到低）', 15.5, MUTED, anchor='mm')

        tx = gx0 + (reference_cov / 100) * gw
        c.box(tx, gy0, gx0 + gw - tx, gh, '#FFF8EE')
        c.line([(tx, gy0), (tx, gy0 + gh)], AMBER, 2)
        c.text(tx - 8, gy0 + 16, f'{reference_cov:.0f}% 覆盖率参考线', 14, TEAL, True, anchor='rm')


        for idx, (col, col_hex, name) in enumerate(series):
            pts = []
            for r in rows:
                cov = float(r['coverage_pct'])
                risk = float(r[col])
                xx = gx0 + (cov / 100) * gw
                yy = gy0 + gh - (min(max_risk, risk) / max_risk) * gh
                pts.append((xx, yy))
            c.line(pts, col_hex, 3.2 if 'Cascade' in name or 'E6' in name else 2.2)
            lx = gx0 - 40 + (idx % 2) * 325
            ly = 316 + (idx // 2) * 25
            c.box(lx, ly - 6, 18, 5, col_hex, radius=2)
            c.text(lx + 26, ly - 3, name, 14.5, INK, 'Cascade' in name or 'E6' in name)

    draw_rc_panel(
        60,
        'ResNet50 · 完整参考库（60 张）',
        '前 80% 覆盖率内原始错误率为 0.00%；全部 10 个错误均落在后 20% 低分差区',
        res_full,
        [
            ('risk_E1_pct', CORAL, 'E1 等权投票 (全量风险 10.00%)'),
            ('risk_E0_pct', SLATE, 'E0 Top-1 基线 (全量风险 8.33%)'),
            ('risk_E2_pct', BRAND, 'E2 加权投票 (全量风险 7.50%)'),
            ('risk_Cascade_pct', TEAL, '★ Cascade 级联 (全量风险 2.50%)'),
        ],
        max_risk=12,
        reference_cov=80.0,
    )

    draw_rc_panel(
        814,
        'DINOv2 Small · 跨视角子库（40 张）',
        '排除同方向参考图后，E6 和级联均命中 114/120，局部验证各触发 24 次。',
        dino_cross,
        [
            ('risk_E0_pct', SLATE, 'E0 跨视角 Top-1 (全量风险 7.50%)'),
            ('risk_E6_pct', TEAL, 'E6 几何重排 (全量风险 5.00%)'),
        ],
        max_risk=9,
        reference_cov=80.0,
    )

    # Bottom tier bar: 3-tier confidence engineering policy (3-line layout inside each card, no overflow)
    c.box(60, 694, 1480, 114, WHITE, radius=16, outline=LINE)
    tiers = [
        ('高置信直接定位', '触发条件：首位 s1 ≥ 0.50 且 Δ 高于分差阈值', '系统行为：直接采纳首位预测，跳过局部提取', '#E6F9F3', TEAL),
        ('低分差复核', '触发条件：s1 ≥ 0.50 且 Δ 不超过阈值（几何通过或加权 ≥ 55%）', '系统行为：展示 RANSAC 内点连线或多视角权重共识', '#ECEEFF', BRAND),
        ('低置信风险预警', '首位相似度不足，或低分差下复核证据不足', '建议换角度重拍或人工核对，仍保留本次预测', '#FFF4E0', AMBER),
    ]
    for i, (t_name, cond, act, bg_c, fg_c) in enumerate(tiers):
        bx = 78 + i * 486
        c.box(bx, 708, 468, 86, bg_c, radius=11)
        c.text(bx + 18, 728, t_name, 16.5, fg_c, True)
        c.text(bx + 18, 754, cond, 13.5, INK, True)
        c.text(bx + 18, 777, act, 13.5, MUTED)

    c.finish(
        'risk_coverage',
        '数据来源：direction-d/results/risk_coverage.csv · 80% 仅为排序参考位置。实际触发由各折阈值决定，置信等级不代表正确概率。',
    )


def figure_spatial_and_case():
    db = Campus()
    c = Canvas(
        '03    /    空间混淆模式与加权纠偏',
        '校园地图空间误判分布及指数相似度加权（τ=0.05）纠错机制',
        'ResNet50 完整库的 10 次 Top-1 误判中，7 次发生在同一路线，3 次跨路线。地图偏移按底图像素计算。',
    )

    c.box(60, 214, 700, 584, WHITE, radius=18, outline=LINE)
    c.text(88, 252, '校园底图空间混淆模式示意（20 个正式点位）', 22, INK, True)

    with Image.open(ROOT / 'direction-a/campus-map.png') as raw_map:
        mw, mh = raw_map.size
        target_w, target_h = 644, 488
        sc = min(target_w / mw, target_h / mh)
        nw, nh = int(mw * sc), int(mh * sc)
        map_im = raw_map.convert('RGB').resize((nw * S, nh * S), Image.Resampling.LANCZOS)
        map_im = Image.blend(map_im, Image.new('RGB', map_im.size, '#F6F8FC'), 0.22)
        ox = 60 + (700 - nw) // 2
        oy = 286 + (490 - nh) // 2
        c.im.paste(map_im, (ox * S, oy * S))

    def mxy(pid):
        p = db.places[pid]
        return ox + float(p['map_x_px']) * sc, oy + float(p['map_y_px']) * sc

    for pid in db.places:
        px, py = mxy(pid)
        c.circle(px, py, 5, fill='#7986A8', outline=WHITE, width=1.5)

    wx1, wy1 = mxy('P17')
    wx2, wy2 = mxy('P20')
    wx3, wy3 = mxy('P16')
    cx_w = (wx1 + wx2 + wx3) / 3
    cy_w = (wy1 + wy2 + wy3) / 3
    c.circle(cx_w, cy_w, 46, fill=None, outline=AMBER, width=2.5)
    c.arrow(wx1, wy1, wx2, wy2, color=AMBER, width=2.5)
    for pid in ('P16', 'P17', 'P20'):
        px, py = mxy(pid)
        c.circle(px, py, 7.5, fill=AMBER, outline=WHITE, width=2)
    c.box(ox + 12, oy + 12, 290, 60, '#FFF6E5', radius=9, outline=AMBER)
    c.text(ox + 24, oy + 31, '同路线案例 · ResNet50 首位误判', 15, AMBER, True)
    c.text(ox + 24, oy + 54, '西段 P16 三馆 / P17 化学馆 / P20 数学馆', 13.5, INK)

    p5x, p5y = mxy('P05')
    p15x, p15y = mxy('P15')
    c.arrow(p5x, p5y, p15x, p15y, color=CORAL, width=3)
    c.circle(p5x, p5y, 8.5, fill=TEAL, outline=WHITE, width=2)
    c.circle(p15x, p15y, 8.5, fill=CORAL, outline=WHITE, width=2)
    c.text(p5x + 12, p5y - 8, 'P05 图书馆 (真实)', 14, TEAL, True)
    c.text(p15x + 12, p15y + 4, 'P15 培训中心 (等权误判)', 14, CORAL, True)
    c.box(ox + 12, oy + nh - 74, 340, 60, '#FFEFE9', radius=9, outline=CORAL)
    c.text(ox + 24, oy + nh - 55, '跨路线案例 · DINOv2 等权误判', 15, CORAL, True)
    c.text(ox + 24, oy + nh - 32, '北段 P05 → 东南段 P15（偏移 254 px，加权已消除）', 13.5, INK)

    c.box(788, 214, 752, 278, WHITE, radius=18, outline=LINE)
    c.text(818, 252, '案例 A · DINOv2 图书馆 P05_B_front（加权消除 2:3 票数劣势）', 20.5, INK, True)
    d5 = db.case_detail('P05_B_front', model='dinov2-small', condition='full')
    c.text(818, 283, '前两名 P05 余弦相似度 0.9246 / 0.8365，高于后三名 P15（0.7108 / 0.6901 / 0.6553）', 15, MUTED)

    # Wider stacked bars (540px total) so all labels fit cleanly inside bars
    c.text(818, 325, 'E1 等权投票（误判 P15）', 16.5, CORAL, True)
    c.box(818, 346, 216, 28, TEAL, radius=5)
    c.text(830, 360, 'P05 图书馆：2 票 (40%)', 14, WHITE, True)
    c.box(1040, 346, 324, 28, CORAL, radius=5)
    c.text(1054, 360, 'P15 培训中心：3 票 (60%) [误判]', 14, WHITE, True)

    p5_share = d5['weight_shares']['P05']
    p15_share = d5['weight_shares']['P15']
    c.text(818, 403, 'E2 指数加权 τ=0.05（命中 P05）', 16.5, TEAL, True)
    w5 = int(540 * p5_share)
    c.box(818, 424, w5, 28, BRAND, radius=5)
    c.text(830, 438, f"P05 累计权重 {d5['weights']['P05']:.2f}（占比 {100*p5_share:.1f}%）[命中]", 14, WHITE, True)
    c.box(818 + w5, 424, 540 - w5, 28, '#DCE2EE', radius=5)
    c.text(1372, 438, f"P15 仅 {100*p15_share:.1f}%", 14, MUTED)

    c.box(788, 514, 752, 284, WHITE, radius=18, outline=LINE)
    c.text(818, 550, '案例 B · ResNet50 真实首位误判的正向纠错（级联互补性）', 20.5, INK, True)

    cards = [
        (
            'P17_C_front · 化学馆（傍晚正面）',
            'Top-1 与等权均误判 P20（分差 Δ=0.0020）',
            '• E2 加权投票：P17 累计权重反超 P20 → 成功纠正回 P17 [命中]',
            '• E6 几何重排：SIFT+RANSAC 检出一致单应内点 → 同样确认 P17 [命中]',
            '#EEFBF6', TEAL,
        ),
        (
            'P15_C_front · 中学校长培训中心（傍晚）',
            'Top-1 误判 P11（Δ=0.0076 ≤ 0.0654，触发验证）',
            '• 单独 E6 几何重排：前三均无有效单应支撑，退回首位，仍误判 P11',
            '• ★ Cascade 级联融合：几何无支撑时自动切换 E2 加权投票兜底 → 命中 P15 [命中]',
            '#F2F3FF', BRAND,
        ),
    ]
    for idx, (ct, l1, l2, l3, bg_c, bd_c) in enumerate(cards):
        cy = 580 + idx * 103
        c.box(818, cy, 692, 91, bg_c, radius=11)
        c.box(818, cy, 6, 91, bd_c, radius=3)
        c.text(838, cy + 20, ct, 16, bd_c, True)
        c.text(1494, cy + 20, l1, 13.5, MUTED, anchor='rm')
        c.text(838, cy + 47, l2, 14, INK)
        c.text(838, cy + 71, l3, 14, INK, True)

    c.finish(
        'spatial_and_case',
        '数据来源：direction-d/results/spatial_confusion.csv 与 fusion_predictions.csv · 底图坐标来自 direction-a/places.csv。',
    )


def figure_comparison():
    c = Canvas('04    /    跨视角与计算成本', '跨视角下的定位表现与完整库的 CPU 耗时',
               '相同的 120 张查询分别在两种图库上评估。跨视角排除同方向参考图，每次从 40 张中检索。')
    for x in (60,818):
        c.box(x,214,722,584,WHITE,16,LINE)
    c.text(88,253,'跨视角子库 · 各策略命中数',22,INK,True)
    c.text(846,253,'完整库 · ResNet50 平均组合耗时',22,INK,True)
    rows = read_csv(HERE/'results/cross_summary.csv')
    hits = {(r['model'],r['method']):int(r['hits']) for r in rows if r['split']=='all'}
    for j,(model,color) in enumerate([('dinov2-small',BRAND),('resnet50-v2',TEAL)]):
        x = 248+j*250
        c.text(x,303,['DINOv2 Small','ResNet50'][j],18,color,True)
        for i,m in enumerate(['E0','E1','E2','Adaptive','E6','Cascade']):
            y = 350+i*50
            if not j:
                c.text(90,y,m,19,INK,True)
            n = hits[model,m]
            c.box(x,y-8,156,16,BG,5)
            c.box(x,y-8,156*n/120,16,color,5)
            c.text(x+170,y,n,18,color,True)
    c.text(88,674,'ResNet50 的 E6 命中 104 张，级联命中 103 张。',19,INK,True)
    c.text(88,715,'P06_C_front 在几何验证无支撑时被加权兜底从 P06 改为 P09。',17,MUTED)
    c.text(88,754,'完整库中观察到的额外收益没有在跨视角子库复现。',17,MUTED)
    times=read_csv(HERE/'results/benchmark/summary.csv')
    peak=max(float(r['mean_ms']) for r in times)
    for x,t in [(846,'策略'),(976,'平均耗时（ms）'),(1360,'命中'),(1445,'调用')]:
        c.text(x,303,t,17,MUTED,True)
    for i,r in enumerate(times):
        y=350+i*50
        ms=float(r['mean_ms'])
        color=TEAL if r['mode']=='Cascade' else BRAND
        c.text(846,y,r['mode'],18,INK,True)
        c.box(976,y-8,255*ms/peak,16,color,5)
        c.text(1248,y,f'{ms:.1f}',18,color,True)
        c.text(1360,y,r['hits'],18,INK)
        c.text(1445,y,r['calls'],18,INK)
    c.text(846,674,'E3 与级联逐图预测一致，局部调用次数减少 79.17%。',19,INK,True)
    c.text(846,715,'每张查询共享一次全局检索，各方法分别实测后处理。',17,MUTED)
    c.text(846,754,'Linux 云端 CPU，4 线程，预热 10 张，单轮计时。',17,MUTED)
    c.finish('cross_and_cpu','数据来源  ·  cross_summary.csv、paired_e3.csv、benchmark/summary.csv    /    调用次数统计需要局部匹配的查询数。')


def figure_sensitivity():
    c=Canvas('05    /    参数敏感性','ResNet50 完整库中的加权投票与级联参数分析',
             '每次改变一个参数，沿用相同的 120 张查询。虚线位置对应正式配置，探索结果不替换正式成绩。')
    data=[r for r in read_csv(HERE/'results/sensitivity.csv') if r['model']=='resnet50-v2' and r['condition']=='full']
    for x,field,title in [(60,'tau','温度 τ  ·  固定 K = 5'),(818,'k','候选数 K  ·  固定 τ = 0.05')]:
        c.box(x,214,722,584,WHITE,16,LINE)
        c.text(x+30,257,title,23,INK,True)
        lookup={(float(r[field]),r['method']):int(r['hits']) for r in data
                if (int(r['k'])==5 if field=='tau' else float(r['tau'])==0.05)}
        ticks=sorted({v for v,m in lookup})
        def pos(i):
            return x+88+568*i/(len(ticks)-1)
        def y(n):
            return 630-(n-100)*13
        c.text(x+30,318,'命中数',15,MUTED)
        for n in range(100,121,5):
            c.line([(x+82,y(n)),(x+668,y(n))],LINE,1)
            c.text(x+66,y(n),n,16,MUTED,anchor='rm')
        for i,v in enumerate(ticks):
            selected=v==(.05 if field=='tau' else 5)
            if selected:
                for yy in range(355,635,12):
                    c.line([(pos(i),yy),(pos(i),yy+6)],AMBER,2)
            c.text(pos(i),658,f'{v:g}',16,AMBER if selected else INK,True,anchor='mm')
        for j,(m,color) in enumerate([('E2',BRAND),('Cascade',TEAL)]):
            pts=[(pos(i),y(lookup[v,m])) for i,v in enumerate(ticks)]
            c.text(x+325+j*160,318,['E2 加权','Cascade 级联'][j],17,color,True)
            c.line(pts,color,3)
            for i,(xx,yy) in enumerate(pts):
                c.circle(xx,yy,5,color)
                c.text(xx,yy-20 if j else yy+19,lookup[ticks[i],m],15,color,True,anchor='mm')
        c.text(x+30,733,'正式参数下，E2 命中 111 张，Cascade 命中 117 张。' if field=='tau' else
               'K 只控制投票范围，几何验证始终使用前三名。',18,INK,True)
    c.finish('sensitivity','数据来源  ·  results/sensitivity.csv    /    横轴按试验取值等距排列，纵轴为命中数（100 至 120 张）。')


def main():
    figure_fusion_comparison()
    figure_risk_coverage()
    figure_spatial_and_case()
    figure_comparison()
    figure_sensitivity()
    print('已生成 5 张 3200x1800 高清图表至', OUT)


if __name__ == '__main__':
    main()
