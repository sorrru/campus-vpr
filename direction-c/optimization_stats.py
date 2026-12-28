"""Recompute paired ablations and summarize the three online timing passes."""
import math, random, sys, json
from collections import defaultdict
import numpy as np
from evaluate import B, ROOT, HERE, read, save
sys.path.insert(0,str(ROOT/'direction-d'))
from fusion import decide

OUT=HERE/'results/optimization'
SRC=B/'optimization/results'
groups=defaultdict(dict)
for r in read(SRC/'predictions.csv'):
    groups[r['model'],r['condition']][r['query_id']]=r
assert len(groups)==4
random_b={(r['model'],r['condition'],int(r['seed'])):int(r['hits']) for r in read(SRC/'random_control.csv')}
votes={r['query_id']:r['vote_place_id'] for r in read(ROOT/'direction-d/results/predictions.csv')}
summary=[];timing=[];screen=[];places=[];curves=[];detail=[];diff=[]
for (model,cond),data in groups.items():
    key=[model,cond]
    ids=sorted(data)
    assert len(ids)==120
    byq=defaultdict(list)
    for a in read(OUT/f'top5_{model}_{cond}.csv'):
        byq[a['query_id']].append(dict(a,model=model))
    for q,r in data.items():
        rows=byq[q]
        assert len(rows)==5 and rows[0]['place_id']==r['E0']
        r['E1']=decide(rows)['vote']
        if key==['dinov2-small','full']:assert r['E1']==votes[q]
        scores=defaultdict(float)
        for a in rows:
            scores[a['place_id']]+=math.exp((float(a['similarity'])-float(rows[0]['similarity']))/.05)
        r['E2']=max(scores,key=scores.get)
        r['hit5']=int(r['truth'] in scores)
        assert int(r['triggered'])==(float(r['gap'])<=float(r['threshold']))
        assert r['E6']==(r['E4'] if int(r['triggered']) else r['E0'])
        detail.append(key+[q,r['truth'],r['E1'],r['E2'],r['hit5']])
    count=sum(int(r['triggered']) for r in data.values())
    samples=[set(random.Random(i).sample(ids,count)) for i in range(30)]
    for i,s in enumerate(samples):
        assert sum(data[q]['E4' if q in s else 'E0']==data[q]['truth'] for q in ids)==random_b[model,cond,i]
    for split in ('all','query_day','query_dusk'):
        sub=[q for q in ids if split in ('all',data[q]['split'])]
        n=len(sub)
        assert n==(120 if split=='all' else 60)
        bad={q for q in sub if data[q]['E0']!=data[q]['truth']}
        trig={q for q in sub if int(data[q]['triggered'])}
        screen.append(key+[split,n,len(trig),100*len(trig)/n,len(bad),len(trig&bad),
                          100*len(trig&bad)/len(bad) if bad else 'N/A',
                          sum(int(data[q]['top3_hit']) for q in trig&bad),sum(data[q]['hit5'] for q in sub)])
        for mode in ['E0','E1','E2','E3','E4','E5','E6']:
            runs=[]
            for s in (samples if mode=='E5' else [set()]):
                misses={q for q in sub if data[q][('E4' if q in s else 'E0') if mode=='E5' else mode]!=data[q]['truth']}
                runs.append([n-len(misses),len(bad-misses),len(misses-bad),len(bad)-len(misses)])
            hit,fixed,new,net=np.mean(runs,axis=0)
            summary.append(key+[split,mode,n,hit,100*hit/n,fixed,new,net,np.std(np.array(runs)[:,0])])
    for place in sorted({r['truth'] for r in data.values()}):
        sub=[r for r in data.values() if r['truth']==place]
        assert len(sub)==6
        for mode in ('E1','E2','E3','E4','E6'):
            fixed=sum(r[mode]==place!=r['E0'] for r in sub)
            new=sum(r[mode]!=place==r['E0'] for r in sub)
            places.append(key+[place,mode,fixed,new,fixed-new])
    for mode in ('E0','E4','E6'):
        err=0
        for k,q in enumerate(sorted(ids,key=lambda q:(-float(data[q]['gap']),q)),1):
            err+=data[q][mode]!=data[q]['truth']
            curves.append(key+[mode,k,100*k/120,100*err/k,data[q]['gap']])
    live=read(OUT/f'{model}_{cond}.csv')
    assert len(live)==1080
    for mode in ('E0','E4','E6'):
        rows=[r for r in live if r['mode']==mode]
        assert {(r['trial'],r['query_id']) for r in rows}=={(str(i),q) for i in range(1,4) for q in ids}
        for r in rows:
            q=r['query_id']
            expected=int(mode=='E4' or (mode=='E6' and int(data[q]['triggered'])))
            if r['prediction']!=data[q][mode] or int(r['called'])!=expected:
                diff.append(key+[mode,r['trial'],q,data[q][mode],r['prediction'],expected,r['called']])
        for trial in ('1','2','3','all'):
            z=[r for r in rows if trial in ('all',r['trial'])]
            v=[float(r['ms']) for r in z]
            assert min(v)>0 and np.isfinite(v).all()
            timing.append(key+[mode,trial,len(z),sum(int(r['called']) for r in z),
                               np.mean(v),np.median(v),np.percentile(v,95),100*sum(r['prediction']==r['truth'] for r in z)/len(z)])
for name,cols,rows in [
 ('ablation','split,mode,n,hits,accuracy_pct,fixed,introduced,net,hit_sd',summary),
 ('screening','split,n,calls,trigger_pct,errors,flagged_errors,error_coverage_pct,correctable,top5_hits',screen),
 ('places','place,mode,fixed,introduced,net',places),
 ('risk','mode,accepted,coverage_pct,risk_pct,gap',curves),
 ('votes','query_id,truth,E1,E2,top5_hit',detail),
 ('timing','mode,trial,n,calls,mean_ms,median_ms,p95_ms,online_accuracy_pct',timing),
 ('discrepancies','mode,trial,query_id,offline,online,expected_call,actual_call',diff)]:
    save(OUT/(name+'.csv'),'model,condition,'+cols,[[round(x,6) if isinstance(x,float) else x for x in r] for r in rows])
print('Online differences:',len(diff))
