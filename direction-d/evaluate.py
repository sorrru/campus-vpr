"""比较双模型在 Top-1、等权投票、加权投票、自适应融合、按需几何重排与级联融合下的准确率、风险覆盖率及空间混淆。"""
import argparse
import csv
import json
from collections import Counter, defaultdict
from math import hypot, isclose, isfinite
from pathlib import Path

from fusion import (
    K, TAU, assess_confidence, decide, place_gap, resolve_cascade,
)

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
A = ROOT / 'direction-a'
B = ROOT / 'direction-b'
C = ROOT / 'direction-c'
OPT = B / 'optimization/results'

MODEL_SOURCES = {
    'dinov2-small': {
        'label': 'DINOv2 Small',
        'candidates': B / 'campus-20/candidates.csv',
        'top1_check': C / 'results/dinov2/campus-20/to_D.csv',
    },
    'resnet50-v2': {
        'label': 'ResNet50',
        'candidates': C / 'results/resnet50/campus-20/candidates.csv',
        'top1_check': C / 'results/resnet50/campus-20/to_D.csv',
    },
}

METHODS = [
    ('E0', 'top1', 'Top-1 首选'),
    ('E1', 'vote', 'Top-5 等权投票'),
    ('E2', 'weighted', f'Top-5 加权投票 (τ={TAU:g})'),
    ('Adaptive', 'adaptive', '分差自适应融合'),
    ('E6', 'rerank', '按需几何重排 (SIFT+RANSAC)'),
    ('Cascade', 'cascade', '几何优先+加权兜底级联'),
]


def read(path):
    with path.open(encoding='utf-8-sig', newline='') as stream:
        return list(csv.DictReader(stream))


def index(rows, field):
    result = {r[field]: r for r in rows}
    if '' in result or len(result) != len(rows):
        raise ValueError(f'{field} 有空值或重复值')
    return result


class Campus:
    def __init__(self):
        self.places = index([r for r in read(A / 'places.csv')
                             if r['in_formal_scope'] == '1'], 'place_id')
        self.images = index(read(A / 'images.csv'), 'image_id')
        self.queries = {k: r for k, r in self.images.items() if r['split'] != 'reference'}
        expected = {(p, s): 3 for p in self.places
                    for s in ('reference', 'query_day', 'query_dusk')}
        actual = Counter((r['place_id'], r['split']) for r in self.images.values())
        if len(self.places) != 20 or actual != expected:
            raise ValueError('请使用正式 20 点清单，每轮每地点各 3 张照片')

        self.opt_config = json.loads((OPT / 'config.json').read_text(encoding='utf-8'))
        self.opt_predictions = self._load_opt_predictions()
        self.opt_evidence = self._load_opt_evidence()
        self.model_groups = {m: self.load_candidates(m) for m in MODEL_SOURCES}
        self.groups = self.model_groups['dinov2-small']

    def _load_opt_predictions(self):
        table = {}
        for r in read(OPT / 'predictions.csv'):
            key = (r['model'], r['condition'], r['query_id'])
            if key in table:
                raise ValueError(f'重复的重排预测记录 {key}')
            table[key] = {
                'fold': int(r['fold']),
                'truth': r['truth'],
                'gap': float(r['gap']),
                'threshold': float(r['threshold']),
                'triggered': bool(int(r['triggered'])),
                'fallback_reason': r['fallback_reason'],
                'top3_hit': bool(int(r['top3_hit'])),
                'E0': r['E0'],
                'E3': r['E3'],
                'E4': r['E4'],
                'E6': r['E6'],
            }
        return table

    def _load_opt_evidence(self):
        grouped = defaultdict(list)
        for r in read(OPT / 'evidence.csv'):
            key = (r['model'], r['condition'], r['query_id'])
            grouped[key].append({
                'reference_id': r['reference_id'],
                'place_id': r['place_id'],
                'old_rank': int(r['old_rank']),
                'new_rank': int(r['new_rank']),
                'similarity': float(r['similarity']),
                'matches': int(r['matches']),
                'inliers': int(r['inliers']),
                'inlier_ratio': float(r['inlier_ratio']),
                'local_score': float(r['local_score']),
                'final_score': float(r['final_score']),
                'reason': r['reason'],
            })
        for items in grouped.values():
            items.sort(key=lambda item: item['new_rank'])
        return dict(grouped)

    def load_candidates(self, model='dinov2-small'):
        spec = MODEL_SOURCES[model]
        groups = defaultdict(list)
        for r in read(spec['candidates']):
            ref = self.images.get(r['reference_id'])
            if (not ref or ref['split'] != 'reference' or r['model'] != model
                    or r['place_id'] != ref['place_id']
                    or r['reference_path'] != 'direction-a/' + ref['path']):
                raise ValueError(f"候选与参考库不一致 {model} {r['reference_id']}")
            r['rank'] = int(r['rank'])
            r['similarity'] = float(r['similarity'])
            groups[r['query_id']].append(r)

        top = index(read(spec['top1_check']), 'query_id')
        if not groups.keys() == top.keys() == self.queries.keys():
            raise ValueError(f'{model} 的 A、B、C 查询 ID 未对齐')
        for q, items in groups.items():
            items.sort(key=lambda r: r['rank'])
            scores = [r['similarity'] for r in items]
            if ([r['rank'] for r in items] != list(range(1, 11))
                    or len({r['reference_id'] for r in items}) != 10
                    or not all(isfinite(s) and abs(s) <= 1.00001 for s in scores)
                    or scores != sorted(scores, reverse=True)):
                raise ValueError(f'{model} {q} 的 Top-10 候选缺失、重复或排名有误')
            if (top[q]['top1_place_id'] != items[0]['place_id']
                    or top[q]['reference_id'] != items[0]['reference_id']
                    or not isclose(float(top[q]['similarity']), scores[0], abs_tol=1e-6)):
                raise ValueError(f'{model} {q} 与 C 的首位核对表不符')
            opt = self.opt_predictions.get((model, 'full', q))
            if opt is not None:
                delta, _ = place_gap(items)
                if (opt['truth'] != self.queries[q]['place_id']
                        or opt['E0'] != items[0]['place_id']
                        or not isclose(opt['gap'], delta, abs_tol=1e-6)):
                    raise ValueError(f'{model} {q} 与 B 的几何重排基线不一致')
        return dict(groups)

    def map_distance_px(self, place_a, place_b):
        pa, pb = self.places[place_a], self.places[place_b]
        return hypot(float(pa['map_x_px']) - float(pb['map_x_px']),
                     float(pa['map_y_px']) - float(pb['map_y_px']))

    def candidates_for(self, query_id, model='dinov2-small', condition='full'):
        if model not in self.model_groups:
            raise ValueError(f'未知模型 {model}')
        if condition not in ('full', 'cross'):
            raise ValueError(f'未知图库条件 {condition}')
        if query_id not in self.queries:
            raise KeyError(query_id)
        raw = self.model_groups[model][query_id]
        if condition == 'full':
            return [dict(r) for r in raw]
        q_view = self.images[query_id]['view']
        filtered = [dict(r) for r in raw if self.images[r['reference_id']]['view'] != q_view]
        for idx, row in enumerate(filtered, 1):
            row['full_rank'] = row['rank']
            row['rank'] = idx
        return filtered

    def deployment_threshold(self, model='dinov2-small'):
        return float(self.opt_config['deployment'][model]['threshold'])

    def case_detail(self, query_id, model='dinov2-small', condition='full'):
        rows = self.candidates_for(query_id, model=model, condition=condition)
        opt = self.opt_predictions[model, condition, query_id]
        evidence = [dict(item) for item in self.opt_evidence[model, condition, query_id]]
        truth = self.queries[query_id]['place_id']
        threshold = opt['threshold']

        if len(rows) >= K:
            d = decide(rows, tau=TAU, threshold=threshold)
            voting_available = True
            voting_note = ''
        else:
            delta, runner_up = place_gap(rows)
            top1 = rows[0]['place_id']
            d = {
                'top1': top1,
                'vote': None,
                'weighted': None,
                'adaptive': None,
                'counts': dict(Counter(r['place_id'] for r in rows)),
                'tied': [],
                'weights': {},
                'weight_shares': {},
                'weighted_tied': [],
                'hit_weights': [],
                'tau': TAU,
                'gap': delta,
                'threshold': threshold,
                'adaptive_triggered': bool(delta is not None and delta <= threshold),
                'runner_up': runner_up,
                'hits': rows,
            }
            voting_available = False
            voting_note = (f'原 Top-10 排除同方向后剩余 {len(rows)} 张候选（不足 5 张），'
                           '按实验规范不以少于 5 张候选计算 Top-5 投票，仅展示 Top-1 与前三重排。')

        if opt['triggered']:
            rerank_candidates = evidence
        else:
            rerank_candidates = [
                {
                    'reference_id': r['reference_id'],
                    'place_id': r['place_id'],
                    'old_rank': r['rank'],
                    'new_rank': r['rank'],
                    'similarity': r['similarity'],
                    'matches': None,
                    'inliers': None,
                    'inlier_ratio': None,
                    'local_score': None,
                    'final_score': (r['similarity'] + 1.0) / 2.0,
                    'reason': opt['fallback_reason'],
                }
                for r in rows[:3]
            ]

        rerank_detail = {
            'mode': 'E6',
            'source': 'replay',
            'fold': opt['fold'],
            'baseline_place': opt['E0'],
            'final_place': opt['E6'],
            'E3_place': opt['E3'],
            'E4_place': opt['E4'],
            'gap': opt['gap'],
            'threshold': opt['threshold'],
            'triggered': opt['triggered'],
            'fallback_reason': opt['fallback_reason'],
            'top3_hit': opt['top3_hit'],
            'candidates': rerank_candidates,
        }
        cascade_place, cascade_stage = resolve_cascade(
            d['top1'], d['weighted'], rerank_detail, voting_available=voting_available
        )
        confidence = assess_confidence(
            rows[0]['similarity'], d['gap'], threshold,
            weight_shares=d['weight_shares'], rerank_detail=rerank_detail,
        )

        return dict(
            d,
            query_id=query_id,
            model=model,
            model_label=MODEL_SOURCES[model]['label'],
            condition=condition,
            truth=truth,
            voting_available=voting_available,
            voting_note=voting_note,
            rerank=opt['E6'],
            cascade=cascade_place,
            cascade_stage=cascade_stage,
            confidence=confidence,
            rerank_detail=rerank_detail,
        )

    def predictions(self, model='dinov2-small'):
        for q, meta in self.queries.items():
            detail = self.case_detail(q, model=model, condition='full')
            opt = self.opt_predictions[model, 'full', q]
            truth = meta['place_id']
            before = detail['top1'] == truth
            after_vote = detail['vote'] == truth
            after_weighted = detail['weighted'] == truth
            after_adaptive = detail['adaptive'] == truth
            after_rerank = detail['rerank'] == truth
            after_cascade = detail['cascade'] == truth
            location = self.places[detail['vote']]
            weighted_location = self.places[detail['weighted']]
            cascade_location = self.places[detail['cascade']]
            yield dict(
                model=model,
                query_id=q,
                split=meta['split'],
                true_place_id=truth,
                top1_place_id=detail['top1'],
                vote_place_id=detail['vote'],
                weighted_place_id=detail['weighted'],
                adaptive_place_id=detail['adaptive'],
                rerank_place_id=detail['rerank'],
                cascade_place_id=detail['cascade'],
                cascade_stage=detail['cascade_stage'],
                confidence_level=detail['confidence']['level'],
                confidence_label=detail['confidence']['label'],
                top1_correct=int(before),
                vote_correct=int(after_vote),
                weighted_correct=int(after_weighted),
                adaptive_correct=int(after_adaptive),
                rerank_correct=int(after_rerank),
                cascade_correct=int(after_cascade),
                changed=int(detail['top1'] != detail['vote']),
                weighted_changed=int(detail['top1'] != detail['weighted']),
                adaptive_changed=int(detail['top1'] != detail['adaptive']),
                rerank_changed=int(detail['top1'] != detail['rerank']),
                cascade_changed=int(detail['top1'] != detail['cascade']),
                corrected=int(after_vote and not before),
                introduced=int(before and not after_vote),
                weighted_corrected=int(after_weighted and not before),
                weighted_introduced=int(before and not after_weighted),
                adaptive_corrected=int(after_adaptive and not before),
                adaptive_introduced=int(before and not after_adaptive),
                rerank_corrected=int(after_rerank and not before),
                rerank_introduced=int(before and not after_rerank),
                cascade_corrected=int(after_cascade and not before),
                cascade_introduced=int(before and not after_cascade),
                gap=f"{detail['gap']:.6f}",
                threshold=f"{opt['threshold']:.6f}",
                triggered=int(opt['triggered']),
                fallback_reason=opt['fallback_reason'],
                ranked_places='|'.join(h['place_id'] for h in detail['hits']),
                similarities='|'.join(f"{h['similarity']:.6f}" for h in detail['hits']),
                votes='|'.join(f'{p}={n}' for p, n in detail['counts'].items()),
                weights='|'.join(f'{p}={w:.4f}' for p, w in detail['weights'].items()),
                tied_places='|'.join(detail['tied']),
                query_path='direction-a/' + meta['path'],
                reference_ids='|'.join(h['reference_id'] for h in detail['hits']),
                vote_name=location['place_name'],
                weighted_name=weighted_location['place_name'],
                cascade_name=cascade_location['place_name'],
                map_x_px=location['map_x_px'],
                map_y_px=location['map_y_px'],
            )

    def all_model_predictions(self):
        for model in MODEL_SOURCES:
            yield from self.predictions(model)

    def risk_coverage_rows(self):
        """Sort queries by descending Δ to compute selective risk-coverage curves."""
        out = []
        for model in MODEL_SOURCES:
            full_rows = sorted(
                self.predictions(model),
                key=lambda r: (-float(r['gap']), r['query_id']),
            )
            n = len(full_rows)
            err = {'E0': 0, 'E1': 0, 'E2': 0, 'E6': 0, 'Cascade': 0}
            cols = {
                'E0': 'top1_correct', 'E1': 'vote_correct', 'E2': 'weighted_correct',
                'E6': 'rerank_correct', 'Cascade': 'cascade_correct',
            }
            for rank, row in enumerate(full_rows, 1):
                for key, col in cols.items():
                    err[key] += (1 - int(row[col]))
                out.append({
                    'model': model,
                    'condition': 'full',
                    'included': rank,
                    'queries': n,
                    'coverage_pct': f'{100 * rank / n:.2f}',
                    'min_gap': row['gap'],
                    'query_id': row['query_id'],
                    'risk_E0_pct': f"{100 * err['E0'] / rank:.3f}",
                    'risk_E1_pct': f"{100 * err['E1'] / rank:.3f}",
                    'risk_E2_pct': f"{100 * err['E2'] / rank:.3f}",
                    'risk_E6_pct': f"{100 * err['E6'] / rank:.3f}",
                    'risk_Cascade_pct': f"{100 * err['Cascade'] / rank:.3f}",
                })

            # Also emit cross-view 40-image gallery risk-coverage for E0 vs E6.
            cross_items = sorted(
                [(self.opt_predictions[model, 'cross', q], q) for q in self.queries],
                key=lambda pair: (-pair[0]['gap'], pair[1]),
            )
            err_e0 = err_e6 = 0
            for rank, (opt, q) in enumerate(cross_items, 1):
                err_e0 += int(opt['E0'] != opt['truth'])
                err_e6 += int(opt['E6'] != opt['truth'])
                out.append({
                    'model': model,
                    'condition': 'cross',
                    'included': rank,
                    'queries': len(cross_items),
                    'coverage_pct': f'{100 * rank / len(cross_items):.2f}',
                    'min_gap': f"{opt['gap']:.6f}",
                    'query_id': q,
                    'risk_E0_pct': f'{100 * err_e0 / rank:.3f}',
                    'risk_E1_pct': '',
                    'risk_E2_pct': '',
                    'risk_E6_pct': f'{100 * err_e6 / rank:.3f}',
                    'risk_Cascade_pct': '',
                })
        return out

    def spatial_confusion_rows(self, all_rows):
        """Classify localization errors into same-route cluster confusion vs cross-route facade confusion."""
        by_model = defaultdict(list)
        for r in all_rows:
            by_model[r['model']].append(r)

        col_map = {
            'E0': 'top1_place_id',
            'E1': 'vote_place_id',
            'E2': 'weighted_place_id',
            'Adaptive': 'adaptive_place_id',
            'E6': 'rerank_place_id',
            'Cascade': 'cascade_place_id',
        }
        records = []
        for model in MODEL_SOURCES:
            m_rows = by_model[model]
            for code, _, label in METHODS:
                col = col_map[code]
                errs = [r for r in m_rows if r[col] != r['true_place_id']]
                same_route = 0
                cross_route = 0
                dists = []
                examples = []
                for r in errs:
                    truth, pred = r['true_place_id'], r[col]
                    rt_t = self.places[truth]['route']
                    rt_p = self.places[pred]['route']
                    dist = self.map_distance_px(truth, pred)
                    dists.append(dist)
                    if rt_t == rt_p:
                        same_route += 1
                    else:
                        cross_route += 1
                    if len(examples) < 3:
                        examples.append(f"{r['query_id']}:{truth}->{pred}({dist:.0f}px)")
                records.append({
                    'model': model,
                    'method': code,
                    'label': label,
                    'total_errors': len(errs),
                    'same_route_errors': same_route,
                    'cross_route_errors': cross_route,
                    'mean_offset_px': f'{(sum(dists) / len(dists)):.1f}' if dists else '0.0',
                    'max_offset_px': f'{max(dists):.1f}' if dists else '0.0',
                    'examples': '; '.join(examples),
                })
        return records


def summarize(rows):
    """Single-model summary across splits with all 6 methods."""
    for split in ('query_day', 'query_dusk', 'all'):
        group = [r for r in rows if split == 'all' or r['split'] == split]
        n = len(group)
        before = sum(int(r['top1_correct']) for r in group)
        after = sum(int(r['vote_correct']) for r in group)
        weighted = sum(int(r['weighted_correct']) for r in group)
        adaptive = sum(int(r['adaptive_correct']) for r in group)
        rerank = sum(int(r['rerank_correct']) for r in group)
        cascade = sum(int(r['cascade_correct']) for r in group)
        triggered = sum(int(r['triggered']) for r in group)
        yield dict(
            split=split,
            queries=n,
            top1_hits=before,
            vote_hits=after,
            weighted_hits=weighted,
            adaptive_hits=adaptive,
            rerank_hits=rerank,
            cascade_hits=cascade,
            top1_pct=f'{100 * before / n:.2f}',
            vote_pct=f'{100 * after / n:.2f}',
            weighted_pct=f'{100 * weighted / n:.2f}',
            adaptive_pct=f'{100 * adaptive / n:.2f}',
            rerank_pct=f'{100 * rerank / n:.2f}',
            cascade_pct=f'{100 * cascade / n:.2f}',
            delta_pp=f'{100 * (after - before) / n:.2f}',
            weighted_delta_pp=f'{100 * (weighted - before) / n:.2f}',
            adaptive_delta_pp=f'{100 * (adaptive - before) / n:.2f}',
            rerank_delta_pp=f'{100 * (rerank - before) / n:.2f}',
            cascade_delta_pp=f'{100 * (cascade - before) / n:.2f}',
            corrected=sum(int(r['corrected']) for r in group),
            introduced=sum(int(r['introduced']) for r in group),
            weighted_corrected=sum(int(r['weighted_corrected']) for r in group),
            weighted_introduced=sum(int(r['weighted_introduced']) for r in group),
            adaptive_corrected=sum(int(r['adaptive_corrected']) for r in group),
            adaptive_introduced=sum(int(r['adaptive_introduced']) for r in group),
            rerank_corrected=sum(int(r['rerank_corrected']) for r in group),
            rerank_introduced=sum(int(r['rerank_introduced']) for r in group),
            cascade_corrected=sum(int(r['cascade_corrected']) for r in group),
            cascade_introduced=sum(int(r['cascade_introduced']) for r in group),
            triggered_calls=triggered,
        )


def summarize_dual_models(all_rows):
    """Long-format comparison table across models, splits, and E0/E1/E2/Adaptive/E6/Cascade."""
    by_model = defaultdict(list)
    for row in all_rows:
        by_model[row['model']].append(row)

    spec_map = {
        'E0': ('top1_correct', None, None, lambda g: 0),
        'E1': ('vote_correct', 'corrected', 'introduced', lambda g: len(g)),
        'E2': ('weighted_correct', 'weighted_corrected', 'weighted_introduced', lambda g: len(g)),
        'Adaptive': ('adaptive_correct', 'adaptive_corrected', 'adaptive_introduced',
                     lambda g: sum(int(r['triggered']) for r in g)),
        'E6': ('rerank_correct', 'rerank_corrected', 'rerank_introduced',
               lambda g: sum(int(r['triggered']) for r in g)),
        'Cascade': ('cascade_correct', 'cascade_corrected', 'cascade_introduced',
                    lambda g: sum(int(r['triggered']) for r in g)),
    }
    for model in MODEL_SOURCES:
        m_rows = by_model[model]
        for split in ('query_day', 'query_dusk', 'all'):
            group = [r for r in m_rows if split == 'all' or r['split'] == split]
            n = len(group)
            base_hits = sum(int(r['top1_correct']) for r in group)
            for code, key, label in METHODS:
                hit_col, corr_col, intro_col, call_fn = spec_map[code]
                hits = sum(int(r[hit_col]) for r in group)
                corrected = 0 if corr_col is None else sum(int(r[corr_col]) for r in group)
                introduced = 0 if intro_col is None else sum(int(r[intro_col]) for r in group)
                yield dict(
                    model=model,
                    split=split,
                    method=code,
                    method_key=key,
                    label=label,
                    queries=n,
                    hits=hits,
                    accuracy_pct=f'{100 * hits / n:.2f}',
                    delta_pp=f'{100 * (hits - base_hits) / n:.2f}',
                    corrected=corrected,
                    introduced=introduced,
                    net_gain=hits - base_hits,
                    triggered_calls=call_fn(group),
                )


def save(path, rows, fields):
    with path.open('w', encoding='utf-8-sig', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=list(fields), lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--out', type=Path, default=HERE / 'results')
    out = parser.parse_args().out
    db = Campus()

    dino_rows = list(db.predictions('dinov2-small'))
    dino_summary = list(summarize(dino_rows))
    all_rows = list(db.all_model_predictions())
    dual_summary = list(summarize_dual_models(all_rows))
    dual_cases = [
        r for r in all_rows
        if (r['changed'] or r['weighted_changed'] or r['adaptive_changed']
            or r['rerank_changed'] or r['cascade_changed'] or not r['top1_correct'])
    ]
    rc_rows = db.risk_coverage_rows()
    spatial_rows = db.spatial_confusion_rows(all_rows)

    out.mkdir(exist_ok=True, parents=True)
    save(out / 'predictions.csv', dino_rows, dino_rows[0].keys())
    save(out / 'cases.csv', [r for r in dino_rows if r['changed']], dino_rows[0].keys())
    save(out / 'summary.csv', dino_summary, dino_summary[0].keys())
    save(out / 'fusion_predictions.csv', all_rows, all_rows[0].keys())
    save(out / 'fusion_cases.csv', dual_cases, all_rows[0].keys())
    save(out / 'fusion_summary.csv', dual_summary, dual_summary[0].keys())
    save(out / 'risk_coverage.csv', rc_rows, rc_rows[0].keys())
    save(out / 'spatial_confusion.csv', spatial_rows, spatial_rows[0].keys())

    print(f'已核对双模型共 {len(all_rows)} 条查询，已导出风险–覆盖率曲线与空间误判统计。')
    for model in MODEL_SOURCES:
        print(f"\n[{MODEL_SOURCES[model]['label']} · 全部 120 张查询]")
        for r in dual_summary:
            if r['model'] == model and r['split'] == 'all':
                print('  {method:8} {label:24} {hits:3}/{queries} ({accuracy_pct:>6}%)  '
                      '净变化 {delta_pp:>6} pp  纠正 {corrected} / 新增误判 {introduced}  '
                      '触发/调用 {triggered_calls}'.format(**r))


if __name__ == '__main__':
    main()
