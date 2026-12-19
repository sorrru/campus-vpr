"""Fetch B's pinned weights on explicit request. Refuse to replace an unknown file."""
import hashlib
import shutil
import tempfile
import urllib.request
from pathlib import Path

PATH = Path(__file__).resolve().parents[1] / 'direction-b' / 'dinov2-small.onnx'
URL = ('https://huggingface.co/Xenova/dinov2-small/resolve/'
       'c2bb04a51fab207c420665f1946016107bffc701/onnx/model.onnx')
DIGEST = '83141175ec78b4ff9a2bb58a4c7c264ba0054d1c2e122e5a8114b79a8d4179ea'


def verify(path):
    with path.open('rb') as stream:
        if hashlib.file_digest(stream, 'sha256').hexdigest() != DIGEST:
            raise SystemExit(f'权重校验失败，请核对文件。未覆盖原文件。{path}')


if __name__ == '__main__':
    if not PATH.exists():
        print('正在下载 DINOv2 Small ONNX（约 89 MB）…')
        with tempfile.TemporaryDirectory(dir=PATH.parent) as folder:
            part = Path(folder) / 'model.part'
            with urllib.request.urlopen(URL, timeout=90) as src, part.open('wb') as dst:
                shutil.copyfileobj(src, dst)
            verify(part)
            part.replace(PATH)
    verify(PATH)
    print('DINOv2 Small 权重校验通过。')
