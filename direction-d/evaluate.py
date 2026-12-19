"""用 B 的正式候选比较 Top-1 与 Top-5 地点投票，并逐图核对 C 的首位预测。"""
import argparse
import csv
from collections import Counter, defaultdict
from math import isclose, isfinite
from pathlib import Path

from fusion import decide

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
A = ROOT / 'direction-a'
B = ROOT / 'direction-b'
CANDIDATES = B / 'campus-20/candidates.csv'
TOP1 = ROOT / 'direction-c/results/dinov2/campus-20/to_D.csv'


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
        self.groups = self.load_candidates()

    def load_candidates(self):
        groups = defaultdict(list)
        for r in read(CANDIDATES):
            ref = self.images.get(r['reference_id'])
            if (not ref or ref['split'] != 'reference' or r['model'] != 'dinov2-small'
                    or r['place_id'] != ref['place_id']
                    or r['reference_path'] != 'direction-a/' + ref['path']):
                raise ValueError(f"候选与参考库不一致 {r['reference_id']}")
            r['rank'] = int(r['rank'])
            r['similarity'] = float(r['similarity'])
            groups[r['query_id']].append(r)

        top = index(read(TOP1), 'query_id')
        if not groups.keys() == top.keys() == self.queries.keys():
            raise ValueError('A、B、C 的查询 ID 未对齐')
        for q, items in groups.items():
            items.sort(key=lambda r: r['rank'])
            scores = [r['similarity'] for r in items]
            if ([r['rank'] for r in items] != list(range(1, 11))
                    or len({r['reference_id'] for r in items}) != 10
                    or not all(isfinite(s) and abs(s) <= 1.00001 for s in scores)
                    or scores != sorted(scores, reverse=True)):
                raise ValueError(f'{q} 的 Top-10 候选缺失、重复或排名有误')
            if (top[q]['top1_place_id'] != items[0]['place_id']
                    or top[q]['reference_id'] != items[0]['reference_id']
                    or not isclose(float(top[q]['similarity']), scores[0], abs_tol=1e-6)):
                raise ValueError(f'{q} 与 C 的首位核对表不符')
        return groups

    def predictions(self):
        for q, meta in self.queries.items():
            d = decide(self.groups[q])
            truth = meta['place_id']
            before, after = d['top1'] == truth, d['vote'] == truth
            location = self.places[d['vote']]
            yield dict(query_id=q, split=meta['split'], true_place_id=truth,
                       top1_place_id=d['top1'], vote_place_id=d['vote'],
                       top1_correct=int(before), vote_correct=int(after),
                       changed=int(d['top1'] != d['vote']),
                       corrected=int(after and not before), introduced=int(before and not after),
                       ranked_places='|'.join(h['place_id'] for h in d['hits']),
                       similarities='|'.join(f"{h['similarity']:.6f}" for h in d['hits']),
                       votes='|'.join(f'{p}={n}' for p, n in d['counts'].items()),
                       tied_places='|'.join(d['tied']),
                       query_path='direction-a/' + meta['path'],
                       reference_ids='|'.join(h['reference_id'] for h in d['hits']),
                       vote_name=location['place_name'], map_x_px=location['map_x_px'],
                       map_y_px=location['map_y_px'])


def summarize(rows):
    for split in ('query_day', 'query_dusk', 'all'):
        group = [r for r in rows if split == 'all' or r['split'] == split]
        n = len(group)
        before = sum(r['top1_correct'] for r in group)
        after = sum(r['vote_correct'] for r in group)
        yield dict(split=split, queries=n, top1_hits=before, vote_hits=after,
                   top1_pct=f'{100*before/n:.2f}', vote_pct=f'{100*after/n:.2f}',
                   delta_pp=f'{100*(after-before)/n:.2f}',
                   corrected=sum(r['corrected'] for r in group),
                   introduced=sum(r['introduced'] for r in group))


def save(path, rows, fields):
    with path.open('w', encoding='utf-8-sig', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, lineterminator='\n')
        writer.writeheader()
        writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--out', type=Path, default=HERE / 'results')
    out = parser.parse_args().out
    rows = list(Campus().predictions())
    summary = list(summarize(rows))
    out.mkdir(exist_ok=True, parents=True)
    save(out / 'predictions.csv', rows, rows[0].keys())
    save(out / 'cases.csv', [r for r in rows if r['changed']], rows[0].keys())
    save(out / 'summary.csv', summary, summary[0].keys())
    print(f'已核对 {len(rows)} 条查询，全部与方向 C 的首位预测一致。')
    for r in summary:
        print('{split:11} Top-1 {top1_hits}/{queries}  Top-5 vote {vote_hits}/{queries} '
              '({delta_pp} pp)'.format(**r))


if __name__ == '__main__':
    main()
