"""Validate timing records against campus predictions and plot measured latency."""
from statistics import mean, median, quantiles
from evaluate import HERE, read
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

out = HERE/'results/efficiency'
records = read(out/'latency.csv')
summary = read(out/'summary.csv')
assert len(records)==720 and len(summary)==8
keys = ['mean_ms','median_ms','p95_ms']
models = ['dinov2-small','resnet50-v2']
for m,folder in zip(models,['dinov2','resnet50']):
    truth = {r['query_id']:r for r in read(HERE/'results'/folder/'campus-20/to_A.csv')}
    for trial in ['1','2','3','all']:
        rows = [r for r in records if r['model']==m and trial in ('all',r['round'])]
        assert len(rows)==(360 if trial=='all' else 120)
        assert {r['query_id'] for r in rows}==truth.keys()
        for r in rows:
            original = truth[r['query_id']]
            assert (r['truth'],r['top1'],r['first_hit_rank_at_10']) == (original['true_place_id'],original['top1_place_id'],original['first_hit_rank'])
        v=[float(r['ms']) for r in rows]
        s=next(r for r in summary if r['model']==m and r['round']==trial)
        for key,value in zip(keys,[mean(v),median(v),quantiles(v,n=100,method='inclusive')[94]]):
            assert abs(value-float(s[key]))<=0.000501
        print(m,trial,'OK')
fig,ax=plt.subplots(figsize=(10,4.8))
for j,(model,color) in enumerate(zip(models,['#126878','#ce6129'])):
    s=next(r for r in summary if r['model']==model and r['round']=='all')
    bars=ax.barh([i+j*.34 for i in range(3)],[float(s[k]) for k in keys],height=.3,color=color,label=['DINOv2-small / ONNX Runtime','ResNet50 / PyTorch'][j])
    ax.bar_label(bars,fmt='%.3f',padding=6)
ax.set(yticks=[.17,1.17,2.17],yticklabels=['Mean','Median','P95'],xlim=(0,320),xlabel='End-to-end latency per query (ms)')
ax.invert_yaxis()
ax.spines[:].set_visible(False)
ax.grid(axis='x',alpha=.18)
ax.set_axisbelow(True)
ax.legend(loc='lower left',bbox_to_anchor=(0,1),ncol=2,frameon=False)
fig.suptitle('Campus retrieval   /   CPU, 4 threads, 60 references, 120 queries × 3 runs',fontsize=14)
fig.tight_layout(rect=(0,0,1,.94))
fig.savefig(out/'latency.png',dpi=180)
