"""ResNet50 ImageNet V2 baseline using B's crop and ranking protocol."""
import argparse
import json
import hashlib
from evaluate import HERE, ROOT, GROUPS, CAMPUS, FIELDS, manifest, valid, save


def run(group, smoke=False):
    refs, queries = manifest(group)
    for label, rows in [('reference',refs),('query',queries)]:
        missing = [k for k,r in rows.items() if not valid(r)]
        print(label,len(rows)-len(missing),'/',len(rows),flush=True)
        for k in missing:
            del rows[k]
        if missing and not smoke:
            raise SystemExit('Missing or corrupt: '+', '.join(missing[:5]))
    if smoke:
        queries = dict(list(queries.items())[:5])
    if not refs or not queries:
        raise SystemExit('Need references and queries')
    path = HERE/'resnet50-11ad3fa6.pth'
    sha = hashlib.sha256(path.read_bytes()).hexdigest()
    if not sha.startswith('11ad3fa6'):
        raise SystemExit('Incomplete or invalid ResNet50 weights')
    import torch
    import torchvision
    from PIL import Image, ImageOps
    from torchvision.transforms import ToTensor, Normalize
    torch.set_num_threads(min(4,torch.get_num_threads()))
    model = torchvision.models.resnet50(weights=None)
    model.load_state_dict(torch.load(path,map_location='cpu',weights_only=True))
    model.fc = torch.nn.Identity()
    model.eval()
    normalize = Normalize([.485,.456,.406],[.229,.224,.225])

    def load(row):
        with Image.open(ROOT/row['path']) as im:
            rgb = ImageOps.exif_transpose(im).convert('RGB')
            return normalize(ToTensor()(ImageOps.fit(rgb,(224,224),method=Image.Resampling.BICUBIC)))

    @torch.inference_mode()
    def embed(rows):
        rows = list(rows.values())
        batches = []
        for start in range(0,len(rows),8):
            x = torch.stack([load(r) for r in rows[start:start+8]])
            batches.append(torch.nn.functional.normalize(model(x),dim=1))
        return torch.cat(batches)

    index = embed(refs)
    scores = embed(queries) @ index.T
    if not torch.isfinite(scores).all():
        raise ValueError('Invalid similarity')
    records = []
    ids = list(refs)
    for q,values in zip(queries,scores):
        for k,i in enumerate(values.argsort(descending=True,stable=True)[:10].tolist(),1):
            key = ids[i]
            r = refs[key]
            records.append(['resnet50-v2',q,k,key,r['path'],r['place_id'],values[i].item()])
    out = HERE/('smoke' if smoke else 'results')/'resnet50'/group
    save(out/'candidates.csv',FIELDS,records)
    (out/'run.json').write_text(json.dumps(dict(weights_sha256=sha,torch=torch.__version__,
        torchvision=torchvision.__version__,device='cpu',references=len(refs),queries=len(queries),
        smoke=smoke,features=index.shape[1]),indent=2),encoding='utf-8')
    print(out,len(records))


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--group',choices=GROUPS,default=CAMPUS)
    p.add_argument('--smoke',action='store_true')
    args = p.parse_args()
    run(args.group,args.smoke)
