"""Campus candidate fusion, cascade decision, and reliability grading.

Neither the query ID nor any ground-truth label enters any decision function.
"""
from collections import Counter
from math import exp, isclose, isfinite

K = 5
TAU = 0.05
MIN_CONFIDENT_SIMILARITY = 0.50


def place_gap(ranked):
    """Score margin Δ between rank-1 and the highest-ranked candidate from a different place."""
    if not ranked:
        return None, None
    best = ranked[0]
    best_score = float(best['similarity'])
    for row in ranked[1:]:
        if row['place_id'] != best['place_id']:
            score = float(row['similarity'])
            return best_score - score, {
                'reference_id': row['reference_id'],
                'place_id': row['place_id'],
                'rank': int(row['rank']),
                'similarity': score,
            }
    return None, None


def resolve_cascade(top1, weighted, rerank_detail, voting_available=True):
    """Two-stage cascade: high gap -> Top-1; low gap + valid geometry -> E6; else -> E2 fallback."""
    if not rerank_detail or rerank_detail.get('fallback_reason') in (
            'opencv_unavailable', 'rerank_unavailable', 'cache_unavailable', 'need_other_place'):
        if voting_available and weighted:
            return weighted, 'unavailable_weighted'
        return top1, 'unavailable_top1'
    if not rerank_detail.get('triggered'):
        return top1, 'high_gap_top1'
    reason = rerank_detail.get('fallback_reason', '')
    if reason == '':
        return rerank_detail['final_place'], 'sift_ransac'
    if voting_available and weighted:
        return weighted, 'weighted_fallback'
    return rerank_detail.get('final_place') or top1, 'top1_fallback'


def assess_confidence(top1_similarity, gap, threshold, weight_shares=None, rerank_detail=None,
                      min_similarity=MIN_CONFIDENT_SIMILARITY):
    """Three-tier engineering reliability indicator without claiming open-set OOD rejection."""
    s1 = float(top1_similarity)
    triggered = bool(rerank_detail and rerank_detail.get('triggered'))
    reason = (rerank_detail or {}).get('fallback_reason', '')
    has_geom = triggered and reason == ''
    if gap is None or reason in ('opencv_unavailable', 'rerank_unavailable', 'cache_unavailable', 'need_other_place'):
        return dict(level='low', label='未完成几何复核',
                    reason='几何模块不可用或缺少异地点分差，请人工核对。')

    if s1 < min_similarity:
        return {
            'level': 'low',
            'label': '低置信风险预警',
            'reason': (f'首位余弦相似度偏低（{s1:.4f} < {min_similarity:.2f}），'
                       '疑似严重遮挡、极端光照或非库内校园点位，建议换角度重拍核验。'),
        }
    if threshold is not None and gap is not None and gap > threshold:
        return {
            'level': 'high',
            'label': '高置信直接定位',
            'reason': f'首位相似度 {s1:.4f}，且领先次高异地点 Δ = {gap:.4f} > τ = {threshold:.4f}。',
        }
    if has_geom:
        best_inliers = max(
            (int(c.get('inliers') or 0) for c in (rerank_detail.get('candidates') or [])),
            default=0,
        )
        return {
            'level': 'verified',
            'label': '低分差 · 几何内点确认',
            'reason': f'全局分差较小（Δ = {gap:.4f}），经 SIFT+RANSAC 单应矩阵核验通过（最高 {best_inliers} 个内点）。',
        }
    if not weight_shares or not triggered:
        return dict(level='low', label='复核证据不足',
                    reason='未完成几何验证或候选不足，不能确认加权结果，请人工核对。')
    top_share = max(weight_shares.values())
    if top_share >= 0.55:
        return {
            'level': 'verified',
            'label': '低分差 · 多视角加权核验',
            'reason': (f'全局分差较小（Δ = {gap:.4f}），局部几何未检出强单应支撑，'
                       f'由多视角指数加权投票（胜出权重占比 {100 * top_share:.1f}%）兜底确认。'),
        }
    return {
        'level': 'low',
        'label': '低置信易混淆预警',
        'reason': (f'异地点分差极小（Δ = {gap:.4f}），缺乏有效几何内点支撑且前五候选权重分散'
                   f'（最高仅 {100 * top_share:.1f}%），定位存在混淆风险，建议换站位复拍。'),
    }


def decide(rows, *, tau=TAU, threshold=None, k=K):
    """Compare Top-1 (E0), Top-5 equal vote (E1), similarity-weighted vote (E2), and adaptive fusion."""
    ranked = sorted(rows, key=lambda row: int(row['rank']))
    if type(k) is not int or k < 1 or len(ranked) < k:
        raise ValueError(f'候选不足或 k 无效: {k}')
    if [int(row['rank']) for row in ranked] != list(range(1, len(ranked) + 1)):
        raise ValueError('候选排名需要从 1 开始连续递增')
    if len({row['reference_id'] for row in ranked}) != len(ranked):
        raise ValueError('同一参考照片不能重复投票')
    if len({(row['model'], row['query_id']) for row in ranked}) != 1:
        raise ValueError('候选来自不同模型或查询')
    if any(not row['place_id'] or not isfinite(float(row['similarity'])) for row in ranked):
        raise ValueError('地点或相似度无效')
    scores = [float(row['similarity']) for row in ranked]
    if any(scores[i] < scores[i + 1] - 1e-12 for i in range(len(scores) - 1)):
        raise ValueError('候选未按余弦相似度降序排列')
    tau = float(tau)
    if not isfinite(tau) or tau <= 0:
        raise ValueError('温度参数 tau 必须为有限正数')
    if threshold is not None:
        threshold = float(threshold)
        if not isfinite(threshold) or threshold < 0:
            raise ValueError('分差阈值 threshold 无效')

    hits = ranked[:k]
    top1 = hits[0]['place_id']

    # E1: Top-5 equal-weight majority vote; ties broken by earliest rank.
    counts = Counter(row['place_id'] for row in hits)
    best_count = max(counts.values())
    winners = [p for p, n in counts.items() if n == best_count]

    # E2: Top-5 similarity-weighted vote S(p) = sum_{i=1..K} 1(p_i = p) * exp((s_i - s_max) / tau).
    smax = float(hits[0]['similarity'])
    hit_weights = [exp((float(row['similarity']) - smax) / tau) for row in hits]
    weights = {}
    for row, w in zip(hits, hit_weights):
        pid = row['place_id']
        weights[pid] = weights.get(pid, 0.0) + w
    total_weight = sum(weights.values())
    weight_shares = {p: w / total_weight for p, w in weights.items()}
    best_weight = max(weights.values())
    weighted_winners = [
        p for p, w in weights.items()
        if isclose(w, best_weight, rel_tol=1e-12, abs_tol=1e-12)
    ]

    # Adaptive fusion: keep Top-1 when place margin Δ > threshold; fuse via E2 when Δ <= threshold.
    delta, runner_up = place_gap(ranked)
    if threshold is None:
        adaptive_triggered = None
        adaptive = weighted_winners[0]
    else:
        adaptive_triggered = bool(delta is not None and delta <= threshold)
        adaptive = weighted_winners[0] if adaptive_triggered else top1

    return {
        'top1': top1,
        'vote': winners[0],
        'weighted': weighted_winners[0],
        'adaptive': adaptive,
        'counts': dict(counts),
        'tied': winners if len(winners) > 1 else [],
        'weights': weights,
        'weight_shares': weight_shares,
        'weighted_tied': weighted_winners if len(weighted_winners) > 1 else [],
        'hit_weights': hit_weights,
        'tau': tau,
        'gap': delta,
        'threshold': threshold,
        'adaptive_triggered': adaptive_triggered,
        'runner_up': runner_up,
        'hits': hits,
    }
