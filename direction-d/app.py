"""Local demo. Plain HTTP + browser UI, with on-demand B inference and CSV replay."""
import argparse
import hashlib
import io
import json
import sys
import threading
from functools import lru_cache
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

from PIL import Image, ImageOps, UnidentifiedImageError

from evaluate import A, B, HERE, Campus, summarize
from fusion import decide

MAX_BYTES = 20 * 1024 * 1024
LOCK = threading.Lock()
# Explicit media types keep ES modules independent of Windows registry settings.
STATIC = {'/logo.svg': ('logo.svg', 'image/svg+xml'),
          '/': ('index.html', 'text/html'), '/style.css': ('style.css', 'text/css'),
          '/app.js': ('app.js', 'text/javascript'), '/analysis.js': ('analysis.js', 'text/javascript')}
MODEL = B / 'dinov2-small.onnx'


@lru_cache(maxsize=1)
def engine():
    sys.path.insert(0, str(B))
    from retrieval import Retriever
    return Retriever(manifest=A / 'images.csv')


def infer(data):
    if not MODEL.is_file():
        raise RuntimeError('未找到 DINOv2 权重。请运行 python direction-d/download_model.py 后重试。')
    with LOCK:
        try:
            model = engine()
        except (ImportError, ValueError, OSError) as exc:
            raise RuntimeError('请检查 B 的依赖、60 张参考图和权重校验。可先使用样例回放。') from exc
        with Image.open(io.BytesIO(data), formats=['JPEG', 'PNG', 'WEBP']) as image:
            if image.width * image.height > 40_000_000:
                raise ValueError('图片超过 4000 万像素，请缩小后上传。')
            uid = 'upload_' + hashlib.sha256(data).hexdigest()[:12]
            d = decide(model.query(image, k=5, query_id=uid))
    return dict(d, query_id=uid, truth=None)


@lru_cache(maxsize=100)
def thumb(path, small=False):
    with Image.open(path) as im:
        im.draft('RGB', (164, 128) if small else (900, 640))
        pic = ImageOps.exif_transpose(im).convert('RGB')
        pic.thumbnail((180, 140) if small else (1024, 900))
        b = io.BytesIO()
        pic.save(b, 'JPEG', quality=90)
        return b.getvalue()


class Handler(BaseHTTPRequestHandler):
    def send_data(self, data, kind='application/json', code=200, cache=False):
        if kind == 'application/json':
            data = json.dumps(data, ensure_ascii=False, allow_nan=False).encode()
        self.send_response(code)
        self.send_header('Content-Type', kind)
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', 'private, max-age=3600' if cache else 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Content-Security-Policy', "default-src 'self'; img-src 'self' blob:; style-src 'self' 'unsafe-inline'; object-src 'none'; base-uri 'none'")
        self.end_headers()
        try:
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError):
            # The photo browser may close while a thumbnail is loading.
            pass

    def problem(self, message, code=400):
        self.send_data({'error': message}, code=code)

    def do_GET(self):
        url = urlsplit(self.path)
        params = {k: v[0] for k, v in parse_qs(url.query).items()}
        db = self.server.db
        if url.path in STATIC:
            name, kind = STATIC[url.path]
            f = HERE / 'static' / name
            return self.send_data(f.read_bytes(), kind + '; charset=utf-8')
        if url.path == '/map.png':
            return self.send_data((A / 'campus-map.png').read_bytes(), 'image/png', cache=True)
        if url.path == '/api/catalog':
            return self.send_data(dict(self.server.catalog, model_file=MODEL.is_file()))
        if url.path == '/api/case':
            q = params.get('id')
            if q not in db.queries:
                return self.problem('找不到该查询。', 404)
            return self.send_data(dict(decide(db.groups[q]), query_id=q,
                                       truth=db.queries[q]['place_id']))
        if url.path == '/photo' and params.get('id') in db.images:
            path = (A / db.images[params['id']]['path']).resolve()
            if path.is_relative_to((A / 'photos').resolve()) and path.is_file():
                return self.send_data(thumb(path, params.get('size') == 'small'), 'image/jpeg', cache=True)
        return self.problem('找不到资源。', 404)

    def do_POST(self):
        if self.path != '/api/query':
            return self.problem('接口不存在。', 404)
        if self.headers.get('X-Campus-Upload') != '1':
            return self.problem('请通过本页上传照片。', 403)
        try:
            size = int(self.headers.get('Content-Length', '0'))
            if not 0 < size <= MAX_BYTES:
                return self.problem('请上传 20 MB 以内的非空照片。', 413)
            data = self.rfile.read(size)
            if len(data) != size:
                return self.problem('照片上传中断。')
            result = infer(data)
        except RuntimeError as exc:
            return self.problem(str(exc), 503)
        except (UnidentifiedImageError, Image.DecompressionBombError, OSError, ValueError, SyntaxError):
            return self.problem('图片无效或过大，请使用 4000 万像素以内的 JPG、PNG 或 WebP。')
        except Exception as exc:
            self.log_error('Inference error: %s', type(exc).__name__)
            return self.problem('检索失败，请检查环境和模型后重试。', 500)
        return self.send_data(result)


def catalog_data(db):
    """Use the same verified predictions as evaluate.py. Never add uploaded photos."""
    rows = list(db.predictions())
    queries = {r['query_id']: dict(place_id=r['true_place_id'], split=r['split'],
                                   top1=r['top1_place_id'], vote=r['vote_place_id'])
               for r in rows}
    return dict(places=db.places, queries=queries, summary=list(summarize(rows)),
                references=len(db.images) - len(queries))


def build_server(host, port):
    db = Campus()
    server = ThreadingHTTPServer((host, port), Handler)
    server.db = db
    server.catalog = catalog_data(db)
    return server


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--port', type=int, default=8501)
    args = parser.parse_args()
    with build_server('127.0.0.1', args.port) as server:
        print(f'http://127.0.0.1:{args.port}/', flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
