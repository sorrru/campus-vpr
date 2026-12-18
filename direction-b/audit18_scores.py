import csv
from datetime import datetime
from pathlib import Path
import numpy as np

base = Path(__file__).resolve().parent
out = base/'campus-18'


def read(name):
    with (out/name).open(encoding='utf-8-sig',newline='') as f:
        return list(csv.DictReader(f))


rows = read('images.csv')
with np.load(base/'audit18.npz') as data:
    x = data['features'].astype(float)
    dates = data['dates']
    thumbs = data['thumbs'].astype(np.float32)
x /= np.linalg.norm(x,axis=1,keepdims=True)
refs = [i for i,r in enumerate(rows) if r['round']=='A']
queries = [i for i,r in enumerate(rows) if r['round']!='A']
assert len(refs)==54 and len(queries)==108
np.random.default_rng(42).shuffle(refs)
scores = x[queries] @ x[refs].T
saved = read('candidates.csv')
assert len(saved)==1080
report=[]
errors=[]
for q,sim in zip(queries,scores):
    r=rows[q]
    order = sorted(refs,key=lambda j: float(x[q] @ x[j]),reverse=True)
    top = order[0]
    other = next(i for i in order if rows[i]['place_id']!=r['place_id'])
    cross = next(i for i in order if rows[i]['view']!=r['view'])
    paired = next(i for i in order if rows[i]['view']==r['view'] and rows[i]['place_id']==r['place_id'])
    result = sorted([c for c in saved if c['query_id']==r['image_id']],key=lambda c:int(c['rank']))
    assert len(result)==10
    for k,c in enumerate(result):
        i=order[k]
        assert (int(c['rank']),c['reference_id'],c['place_id'],c['reference_path']) == (k+1,rows[i]['image_id'],rows[i]['place_id'],'direction-a/'+rows[i]['path'])
        errors.append(abs(float(c['similarity'])-float(x[q] @ x[i])))
    def stamp(i):
        return datetime.strptime(dates[i],'%Y:%m:%d %H:%M:%S')
    dt = (stamp(q)-stamp(paired)).total_seconds() if dates[q] and dates[paired] else ''
    report.append(dict(query=r['image_id'],split=r['split'],best=rows[top]['image_id'],
        correct=int(rows[top]['place_id']==r['place_id']),same_view=int(top==paired),
        best_score=round(float(x[q]@x[top]),6),nearest_wrong=rows[other]['image_id'],
        gap=round(float(x[q]@(x[top]-x[other])),6),cross_view=rows[cross]['image_id'],
        cross_correct=int(rows[cross]['place_id']==r['place_id']),seconds_from_A=dt,
        paired_mae=round(float(np.abs(thumbs[q]-thumbs[paired]).mean()),3)))
print('max score error',max(errors))
assert max(errors)<1e-5
with (out/'audit.csv').open('w',encoding='utf-8',newline='') as f:
    writer=csv.DictWriter(f,fieldnames=list(report[0]))
    writer.writeheader()
    writer.writerows(report)
for split in ('query_day','query_dusk'):
    g=[r for r in report if r['split']==split]
    print(split,[sum(r[k] for r in g) for k in ('correct','same_view','cross_correct')])
    print('gap,score,mae', [np.percentile([r[k] for r in g],[0,50,100]).tolist() for k in ('gap','best_score','paired_mae')])
    print('time',[int(r['seconds_from_A']) for r in g if r['seconds_from_A']!=''])
    print('min gap',min(g,key=lambda r:r['gap']))
print('timestamps',sum(bool(t) for t in dates),sum(bool(r['captured_at']) for r in rows))
gray = thumbs.mean(-1)
for n in (224,32):
    a = gray.reshape(len(rows),n,224//n,n,224//n).mean((2,4)).reshape(len(rows),-1)
    corr = np.corrcoef(a)
    pairs = [(float(corr[i,j]),r['image_id'],s['image_id'])
             for i,r in enumerate(rows) for j,s in enumerate(rows)
             if i<j and r['round']!=s['round']]
    print(n,sorted(pairs,reverse=True)[:3])
