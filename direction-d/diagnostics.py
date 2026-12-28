"""Supplementary analyses. Keep the published k=5 and tau=0.05 fixed."""
from collections import defaultdict

from fusion import K, TAU, decide, resolve_cascade


def confidence_summary(rows, condition):
    groups = defaultdict(list)
    for r in rows:
        groups[r['model'], r['confidence_level'], r['confidence_label']].append(r)
    for (model, level, label), group in sorted(groups.items()):
        total = sum(r['model'] == model for r in rows)
        hits = sum(r['cascade_correct'] for r in group)
        yield dict(model=model, condition=condition, level=level, label=label,
                   n=len(group), hits=hits, errors=len(group)-hits,
                   coverage_pct=round(100*len(group)/total, 3),
                   accuracy_pct=round(100*hits/len(group), 3))


def sensitivity(db, model, condition, split='all'):
    settings = [(K, t) for t in (.01, .02, .03, .05, .08, .1, .2, .5, 1.)]
    settings += [(k, TAU) for k in (1, 3, 7, 10) if condition == 'full' or k <= K]
    cases = [(db.candidates_for(q, model, condition), db.opt_predictions[model, condition, q])
             for q in db.queries if split == 'all' or db.queries[q]['split'] == split]
    for k, tau in settings:
        counts = {key: [0, 0, 0] for key in ('E2', 'Cascade')}
        for rows, opt in cases:
            d = decide(rows, k=k, tau=tau, threshold=opt['threshold'])
            final, _ = resolve_cascade(d['top1'], d['weighted'], dict(opt, final_place=opt['E6']))
            before = d['top1'] == opt['truth']
            for key, pred in [('E2', d['weighted']), ('Cascade', final)]:
                hit = pred == opt['truth']
                counts[key][0] += hit
                counts[key][1] += hit and not before
                counts[key][2] += before and not hit
        for method, (hits, fixed, introduced) in counts.items():
            yield dict(model=model, condition=condition, k=k, tau=tau, method=method,
                       n=len(cases), hits=hits, accuracy_pct=round(100*hits/len(cases), 3),
                       corrected=fixed, introduced=introduced)


def export(db, out, full, models, summarize, save):
    cross = [r for m in models for r in db.predictions(m, 'cross')]
    tables = dict(cross_predictions=cross, cross_summary=list(summarize(cross)),
                  confidence_summary=[], confidence_errors=[], sensitivity=[], paired_e3=[])
    for condition, rows in [('full', full), ('cross', cross)]:
        tables['confidence_summary'].extend(confidence_summary(rows, condition))
        tables['confidence_errors'].extend(dict(condition=condition, **r) for r in rows
                                           if not r['cascade_correct'])
        for model in models:
            tables['sensitivity'].extend(sensitivity(db, model, condition))
            group = [r for r in rows if r['model'] == model]
            pairs = [(db.opt_predictions[model, condition, r['query_id']]['E3'], r)
                     for r in group]
            tables['paired_e3'].append(dict(
                model=model, condition=condition, n=len(group),
                e3_hits=sum(p == r['true_place_id'] for p, r in pairs),
                cascade_hits=sum(r['cascade_correct'] for r in group),
                different_predictions=sum(p != r['cascade_place_id'] for p, r in pairs),
                e3_calls=len(group), cascade_calls=sum(r['triggered'] for r in group)))
    for name, rows in tables.items():
        fields = rows[0].keys() if rows else ['condition', *full[0]]
        save(out / (name + '.csv'), rows, fields)
