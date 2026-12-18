"""Independent pixel-only replay of the campus-18 experiment, without retrieval.py."""
import csv
import hashlib
import json
from pathlib import Path
import numpy as np
import onnxruntime as ort
from PIL import Image, ImageOps

base = Path(__file__).resolve().parent
out = base / 'campus-18'
model = base / 'dinov2-small.onnx'


def sha(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def read(name):
    with (out/name).open(encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))


run = json.loads((out/'run.json').read_text())
assert sha(model) == run['model_sha256'] and sha(out/'images.csv') == run['manifest_sha256']
rows = read('images.csv')
assert len(rows) == len({r['sha256'] for r in rows}) == len({r['image_id'] for r in rows}) == 162
opt = ort.SessionOptions()
opt.intra_op_num_threads = 4
session = ort.InferenceSession(str(model), opt, providers=['CPUExecutionProvider'])
features, thumbs, dates, pixels = [], [], [], []
for r in rows:
    path = base.parent/'direction-a'/r['path']
    assert sha(path) == r['sha256']
    assert path.stem == r['image_id'] == '_'.join([r['place_id'],r['round'],r['view']])
    assert r['split'] == dict(A='reference', B='query_day', C='query_dusk')[r['round']]
    with Image.open(path) as im:
        exif = im.getexif()
        dates.append(str(exif.get_ifd(34665).get(36867, '')))
        rgb = ImageOps.exif_transpose(im).convert('RGB')
        pixels.append(hashlib.sha256(rgb.tobytes()).hexdigest())
        crop = ImageOps.fit(rgb, (224,224), Image.Resampling.BICUBIC)
        thumbs.append(np.asarray(crop))
        x = np.asarray(crop, dtype=np.float32)/255
        x -= [0.485,0.456,0.406]
        x /= [0.229,0.224,0.225]
        token = session.run(['last_hidden_state'], {'pixel_values':x.transpose(2,0,1)[None].copy()})[0][0,0]
        features.append(token)
    if len(features) % 54 == 0:
        print('encoded',len(features),flush=True)

assert len(set(pixels)) == len({hashlib.sha256(t).digest() for t in thumbs}) == 162
np.savez(base/'audit18.npz', features=features, thumbs=thumbs, dates=dates)
