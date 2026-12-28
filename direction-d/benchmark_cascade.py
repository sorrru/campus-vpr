"""Paired ResNet50 full gallery benchmark. Run in a fresh process with C's CPU dependencies."""
import json
import platform
import sys
from pathlib import Path
from time import perf_counter_ns

from fusion import decide, resolve_cascade

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
import os
import csv
for key in ('OMP_NUM_THREADS', 'MKL_NUM_THREADS', 'OPENBLAS_NUM_THREADS'):
    os.environ[key] = '4'
import numpy as np
import torch
import torchvision
import PIL
from PIL import Image
from evaluate import read
sys.path.insert(0, str(ROOT / 'direction-b'))
import retrieval as b


def save(path, header, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('w', encoding='utf-8', newline='') as stream:
        writer = csv.writer(stream, lineterminator='\n')
        writer.writerow(header.split(','))
        writer.writerows(rows)


# Encoder from direction-c/benchmark.py, campus-vpr 2cb86c8.
WEIGHTS = ROOT / "direction-c" / "resnet50-11ad3fa6.pth"
RES_SHA = "11ad3fa62ca79e40addfd354a8ec4b7c75143b3038b8d2a807fbc68deab379ca"


class ResNet:
    def __init__(self, refs):
        if b.digest(WEIGHTS) != RES_SHA:
            raise ValueError("Wrong ResNet weights")
        self.refs = refs
        self.model = torchvision.models.resnet50(weights=None)
        self.model.load_state_dict(torch.load(WEIGHTS, map_location="cpu", weights_only=True))
        self.model.fc = torch.nn.Identity()
        self.model.eval()
        self.features = np.stack([self.encode(ROOT/r["path"]) for r in refs])

    def encode(self, path):
        if isinstance(path, Image.Image):
            x = b.preprocess(path)
        else:
            with Image.open(path) as im:
                x = b.preprocess(im)
        v = self.model(torch.from_numpy(x))[0].numpy()
        norm = np.linalg.norm(v)
        if not np.isfinite(norm) or norm == 0:
            raise ValueError(path)
        return v / norm



sys.path.insert(0, str(ROOT / 'direction-b/optimization'))
import local_match as lm
from rerank import rerank


@torch.inference_mode()
def main():
    torch.set_num_threads(4)
    torch.set_num_interop_threads(1)
    lm.cv.setNumThreads(4)
    model = 'resnet50-v2'
    out = HERE / 'results/benchmark'
    images = b.read_images()
    refs = [r for r in images if r['split'] == 'reference']
    queries = [r for r in images if r['split'] != 'reference']
    engine = ResNet(refs)
    index = {r['image_id']: lm.reference(r['path']) for r in refs}
    expected = {r['query_id']: r for r in read(HERE/'results/fusion_predictions.csv')
                if r['model'] == model}
    base = {r['query_id']: r for r in read(lm.HERE/'results/predictions.csv')
            if r['model'] == model and r['condition'] == 'full'}
    modes = ['E0','E2','E3','E4','E6','Cascade']
    data = []
    for j, q in enumerate(queries[:10] + queries):
        uid = q['image_id']
        threshold = float(base[uid]['threshold'])
        offset = j % len(modes)
        start = perf_counter_ns()
        with Image.open(ROOT/q['path']) as im:
            ranked = b.Retriever.query(engine, im, 10, uid)
            for r in ranked:
                r['model'] = model
            retrieval = (perf_counter_ns()-start)/1e6
            for mode in modes[offset:] + modes[:offset]:
                t = perf_counter_ns()
                pred, called = ranked[0]['place_id'], False
                if mode == 'E2':
                    pred = decide(ranked)['weighted']
                elif mode != 'E0':
                    method = 'E6' if mode == 'Cascade' else mode
                    res = rerank(im, ranked, dict(mode=method, threshold=threshold), index=index)
                    pred, called = res['final_place'], res['triggered']
                    if mode == 'Cascade':
                        d = decide(ranked, threshold=threshold)
                        pred, _ = resolve_cascade(d['top1'], d['weighted'], res)
                post = (perf_counter_ns()-t)/1e6
                if j < 10:
                    continue
                target = (expected[uid]['weighted_place_id'] if mode == 'E2' else
                          expected[uid]['cascade_place_id'] if mode == 'Cascade' else base[uid][mode])
                data.append([uid,mode,retrieval,post,retrieval+post,int(called),pred,target,q['place_id']])
        if j % 20 == 9:
            print(j-9, 'queries', flush=True)
    summary = []
    for mode in modes:
        group = [r for r in data if r[1] == mode]
        times = [r[4] for r in group]
        summary.append([mode,len(group),sum(r[6]==r[8] for r in group),
                        sum(r[6]!=r[7] for r in group),sum(r[5] for r in group),
                        *[round(float(v),3) for v in (np.mean(times),np.median(times),np.percentile(times,95))]])
    save(out/'queries.csv','query_id,mode,retrieval_ms,post_ms,combined_ms,called,prediction,offline,truth',data)
    save(out/'summary.csv','mode,n,hits,offline_mismatches,calls,mean_ms,median_ms,p95_ms',summary)
    (out/'environment.json').write_text(json.dumps(dict(model=model,condition='full',
        os=platform.system(),architecture=platform.machine(),python=platform.python_version(),
        torch=torch.__version__,torchvision=torchvision.__version__,opencv=lm.cv.__version__,
        pillow=PIL.__version__,numpy=np.__version__,threads=4,warmup=10,rounds=1,
        shared_retrieval=True,rotating_order=True),indent=2),encoding='utf-8')


if __name__ == '__main__':
    main()
