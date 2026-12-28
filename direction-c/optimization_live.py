"""Online, counterbalanced evaluation. No query feature or match cache."""
import json, sys, time, tempfile, platform
from benchmark import torch, torchvision, np, PIL, Image, ResNet, b
from evaluate import B, ROOT, HERE, manifest, valid, CAMPUS, read, save
sys.path.insert(0,str(B/'optimization'))
import local_match as lm
from rerank import rerank

OUT=HERE/'results/optimization'
SRC=B/'optimization/results'

@torch.inference_mode()
def main():
    torch.set_num_threads(4)
    torch.set_num_interop_threads(1)
    lm.cv.setNumThreads(4)
    refs,qs=manifest(CAMPUS)
    assert all(valid(r) for r in [*refs.values(),*qs.values()])
    cfg=json.loads((SRC/'config.json').read_text())
    assert b.digest(b.MANIFEST)==cfg['manifest_sha256']
    expected={(r['model'],r['condition'],r['query_id']):r for r in read(SRC/'predictions.csv')}
    OUT.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        lm.CACHE=lm.Path(tmp)
        d=b.Retriever(rebuild=True,cache_path=lm.CACHE/'global.npz')
        engines={'dinov2-small':d,'resnet50-v2':ResNet(d.refs)}
        index={i:lm.reference(r['path']) for i,r in refs.items()}
        size=sum(p.stat().st_size for p in lm.CACHE.glob('*-v1.npz'))
    assert d.session.get_session_options().intra_op_num_threads==torch.get_num_threads()==lm.cv.getNumThreads()==4
    info=dict(cpu=platform.processor(),os=platform.platform(),python=platform.python_version(),opencv=lm.cv.__version__,
        numpy=np.__version__,pillow=PIL.__version__,torch=torch.__version__,torchvision=torchvision.__version__,
        ort=b.ort.__version__,threads=4,warmup=10,rounds=3,local_index_bytes=size,
        local_array_bytes=sum(a.nbytes for pair in index.values() for a in pair),config_sha256=b.digest(SRC/'config.json'))
    (OUT/'environment.json').write_text(json.dumps(info,indent=2))
    for name,engine in engines.items():
        if '--resnet-only' in sys.argv and name!='resnet50-v2':continue
        for cond in ('cross','full'):
            data=[]; candidates=[]
            for trial,modes in enumerate([('E0','E4','E6'),('E4','E6','E0'),('E6','E0','E4')],1):
                for mode in modes:
                    times=[]
                    for j,q in enumerate(list(qs)[:10]+list(qs)):
                        row=expected[name,cond,q]
                        threshold=cfg['folds'][name+'/'+cond][row['fold']]
                        assert threshold==float(row['threshold'])
                        path=ROOT/qs[q]['path']
                        start=time.perf_counter_ns()
                        with Image.open(path) as im:
                            ranked=b.Retriever.query(engine,im,60,q)
                            if cond=='cross':
                                ranked=[r for r in ranked if refs[r['reference_id']]['view']!=qs[q]['view']]
                            top=ranked[:10]
                            for r in top:r['model']=name
                            result=rerank(im,top,{'mode':mode,'threshold':threshold},index=index)
                        ms=(time.perf_counter_ns()-start)/1e6
                        if j<10:continue
                        assert len(ranked)==(40 if cond=='cross' else 60)
                        if trial==1 and mode=='E0':
                            candidates.extend([[q,i,r['reference_id'],r['place_id'],r['similarity']] for i,r in enumerate(top[:5],1)])
                        call=int(result['triggered'])
                        assert call==int(mode=='E4' or (mode=='E6' and result['gap']<=threshold))
                        pred=result['final_place']
                        data.append([name,cond,trial,mode,q,round(ms,6),call,result['gap'],threshold,pred,row[mode],row['truth'],result['fallback_reason']])
                        times.append(ms)
                    print(name,cond,trial,mode,round(np.mean(times),2),sum(r[9]!=r[10] for r in data[-120:]),flush=True)
                save(OUT/f'top5_{name}_{cond}.csv','query_id,rank,reference_id,place_id,similarity',candidates)
                save(OUT/f'{name}_{cond}.csv','model,condition,trial,mode,query_id,ms,called,gap,threshold,prediction,offline,truth,reason',data)

if __name__=='__main__':main()
