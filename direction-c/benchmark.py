"""Single-image campus latency, shared input processing and Top-10 retrieval."""
import os
import sys
import platform
import json
import tempfile
import time
from pathlib import Path

for key in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
    os.environ[key] = "4"

import numpy as np
import torch
import torchvision
import PIL
from PIL import Image
from evaluate import HERE, ROOT, B, CAMPUS, manifest, valid, save, read

sys.path.insert(0, str(B))
import retrieval as b

OUT = HERE / "results" / "efficiency"
WEIGHTS = HERE / "resnet50-11ad3fa6.pth"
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


@torch.inference_mode()
def main():
    torch.set_num_threads(4)
    torch.set_num_interop_threads(1)
    refs, queries = manifest(CAMPUS)
    if not all(valid(r) for r in [*refs.values(), *queries.values()]):
        raise ValueError("Campus image mismatch")
    with tempfile.TemporaryDirectory() as tmp:
        dino = b.Retriever(rebuild=True, cache_path=Path(tmp)/"index.npz")
    assert dino.session.get_providers() == ["CPUExecutionProvider"]
    assert dino.session.get_session_options().intra_op_num_threads == torch.get_num_threads() == 4
    assert list(refs) == [r["image_id"] for r in dino.refs]
    assert list(queries) == [r["image_id"] for r in dino.queries]
    engines = {"dinov2-small": dino, "resnet50-v2": ResNet(dino.refs)}
    paths = [(q, ROOT/r["path"], r["place_id"]) for q,r in queries.items()]
    rows, stats = [], []
    # B's query emits a fixed model tag. Only rankings are consumed here.
    query = b.Retriever.query
    for trial in range(1,4):
        order = list(engines) if trial != 2 else list(reversed(engines))
        for name in order:
            engine = engines[name]
            for q,path,_ in paths[:10]:
                query(engine,path,10,q)
            block = []
            for q,path,truth in paths:
                start = time.perf_counter_ns()
                result = query(engine,path,10,q)
                ms = (time.perf_counter_ns()-start)/1e6
                assert len(result)==10
                hit = next((r["rank"] for r in result if r["place_id"]==truth), "")
                block.append([name,trial,q,round(ms,6),truth,result[0]["place_id"],hit])
            rows.extend(block)
            stats.append(summarize(name,trial,block))
            print(stats[-1],flush=True)
    for name in engines:
        stats.append(summarize(name,"all",[r for r in rows if r[0]==name]))
        print(stats[-1],flush=True)
    save(OUT/"latency.csv","model,round,query_id,ms,truth,top1,first_hit_rank_at_10",rows)
    save(OUT/"summary.csv","model,round,n,mean_ms,median_ms,p95_ms,recall_at_1",stats)
    info = dict(cpu=platform.processor(),system=platform.platform(),python=platform.python_version(),
                torch=torch.__version__,torchvision=torchvision.__version__,numpy=np.__version__,
                pillow=PIL.__version__,onnxruntime=b.ort.__version__,device="cpu",threads=4,
                input_size=224,batch=1,references=60,queries=120,k=10,warmups_per_block=10,
                rounds=3,manifest_sha256=b.digest(b.MANIFEST),dino_sha256=b.SHA,resnet_sha256=RES_SHA)
    (OUT/"environment.json").write_text(json.dumps(info,indent=2),encoding="utf8")


def summarize(name,trial,rows):
    v = [r[3] for r in rows]
    return [name,trial,len(v),*[round(float(x),3) for x in
            (np.mean(v),np.median(v),np.percentile(v,95))],sum(r[-1]==1 for r in rows)/len(v)]


if __name__ == "__main__":
    main()
