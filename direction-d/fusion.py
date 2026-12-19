"""Campus voting. Neither the image ID nor a ground-truth field enters the decision."""
from collections import Counter
from math import isfinite

K = 5


def decide(rows):
    """Each reference image has one vote. Resolve ties by earliest ranked supporter."""
    ranked = sorted(rows, key=lambda row: int(row['rank']))
    hits = ranked[:K]
    if [int(row['rank']) for row in hits] != list(range(1, K + 1)):
        raise ValueError('需要连续的第 1 至 5 名候选')
    if len({row['reference_id'] for row in hits}) != K:
        raise ValueError('同一参考照片不能重复投票')
    if len({(row['model'], row['query_id']) for row in hits}) != 1:
        raise ValueError('候选来自不同模型或查询')
    if any(not row['place_id'] or not isfinite(float(row['similarity'])) for row in hits):
        raise ValueError('地点或相似度无效')
    counts = Counter(row['place_id'] for row in hits)
    # Counter iterates in insertion order, i.e. order of first appearance.
    winners = [p for p, n in counts.items() if n == max(counts.values())]
    return {'top1': hits[0]['place_id'], 'vote': winners[0], 'counts': dict(counts),
            'tied': winners if len(winners) > 1 else [], 'hits': hits}
