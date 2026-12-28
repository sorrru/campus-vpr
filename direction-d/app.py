"""Local demo. Plain HTTP + browser UI, with cascade fusion, SIFT reranking, confidence, and CSV replay."""
import argparse
import hashlib
import importlib.util
import io
import json
import sys
import threading
from functools import lru_cache
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from time import perf_counter
from urllib.parse import parse_qs, urlsplit

from PIL import Image, ImageOps, UnidentifiedImageError

from evaluate import (
    A, B, HERE, METHODS, MODEL_SOURCES, OPT, Campus, read, summarize, summarize_dual_models,
)
from fusion import TAU, assess_confidence, decide, resolve_cascade

MAX_BYTES = 20 * 1024 * 1024
LOCK = threading.Lock()
# Explicit media types keep ES modules independent of Windows registry settings.
STATIC = {
    '/logo.svg': ('logo.svg', 'image/svg+xml'),
    '/': ('index.html', 'text/html'),
    '/style.css': ('style.css', 'text/css'),
    '/results.js': ('results.js', 'text/javascript'),
    '/app.js': ('app.js', 'text/javascript'),
    '/analysis.js': ('analysis.js', 'text/javascript'),
}
MODEL = B / 'dinov2-small.onnx'
OPT_FIGURES = B / 'optimization/figures'


def has_opencv():
    return importlib.util.find_spec('cv2') is not None


def ensure_b_paths():
    for folder in (B / 'optimization', B):
        text = str(folder)
        if text not in sys.path:
            sys.path.insert(0, text)


@lru_cache(maxsize=1)
def engine():
    ensure_b_paths()
    from retrieval import Retriever
    return Retriever(manifest=A / 'images.csv')


@lru_cache(maxsize=1)
def local_matcher():
    if not has_opencv():
        return None
    ensure_b_paths()
    import local_match as lm
    import rerank as rr
    return lm, rr


@lru_cache(maxsize=1)
def sift_reference_index():
    mods = local_matcher()
    if mods is None:
        return None
    lm, _ = mods
    images = read(A / 'images.csv')
    return {
        r['image_id']: lm.reference('direction-a/' + r['path'])
        for r in images if r['split'] == 'reference'
    }


@lru_cache(maxsize=128)
def resized_dimensions(rel_path):
    mods = local_matcher()
    with Image.open(A.parent / rel_path) as im:
        if mods is not None:
            return list(mods[0].resized(im).size)
        pic = ImageOps.exif_transpose(im)
        w, h = pic.size
        scale = min(960 / max(w, h), 1.0)
        return [max(1, round(w * scale)), max(1, round(h * scale))]


def rr_gap_fallback(rows):
    best = rows[0]
    for row in rows[1:]:
        if row['place_id'] != best['place_id']:
            return float(best['similarity']) - float(row['similarity'])
    return None


def run_live_rerank(image, rows, threshold):
    """Run B's E6 geometric verification before the PIL image closes, with graceful fallback."""
    config = {'mode': 'E6', 'threshold': threshold}
    ensure_b_paths()
    try:
        import rerank as rr
    except ImportError:
        top = [
            {
                'reference_id': r['reference_id'],
                'place_id': r['place_id'],
                'old_rank': int(r['rank']),
                'new_rank': int(r['rank']),
                'similarity': float(r['similarity']),
                'matches': None,
                'inliers': None,
                'inlier_ratio': None,
                'local_score': None,
                'final_score': (float(r['similarity']) + 1.0) / 2.0,
                'reason': 'rerank_unavailable',
            }
            for r in rows[:3]
        ]
        return {
            'mode': 'E6',
            'source': 'live_fallback',
            'baseline_place': rows[0]['place_id'],
            'final_place': rows[0]['place_id'],
            'gap': rr_gap_fallback(rows),
            'threshold': threshold,
            'triggered': False,
            'fallback_reason': ('large_gap' if (rr_gap_fallback(rows) or 0) > threshold
                                else 'rerank_unavailable'),
            'local_ms': 0.0,
            'candidates': top,
            'query_size': None,
        }

    ref_index = None
    if has_opencv() and (rr_gap_fallback(rows) or 0) <= threshold:
        try:
            ref_index = sift_reference_index()
        except (ImportError, OSError, ValueError):
            ref_index = None

    try:
        res = rr.rerank(image, rows, config=config, index=ref_index, evidence=True)
    except (OSError, ValueError):
        res = rr.rerank(image, rows, config={'mode': 'E0', 'threshold': threshold})
        res['fallback_reason'] = 'cache_unavailable'

    query_size = None
    mods = local_matcher() if res['triggered'] else None
    if mods is not None:
        query_size = list(mods[0].resized(image).size)
        for cand in res['candidates']:
            cand['ref_size'] = resized_dimensions(cand['reference_path'])

    return {
        'mode': 'E6',
        'source': 'live',
        'baseline_place': res['baseline_place'],
        'final_place': res['final_place'],
        'gap': res['gap'],
        'threshold': res['threshold'],
        'triggered': bool(res['triggered']),
        'fallback_reason': res['fallback_reason'],
        'local_ms': round(float(res['local_ms']), 3),
        'candidates': res['candidates'],
        'query_size': query_size,
    }


def infer(data, db=None):
    if not MODEL.is_file():
        raise RuntimeError('未找到 DINOv2 权重。请运行 python direction-d/download_model.py 后重试。')
    threshold = db.deployment_threshold('dinov2-small') if db is not None else 0.16303571462631225
    with LOCK:
        try:
            model = engine()
        except (ImportError, ValueError, OSError) as exc:
            raise RuntimeError('请检查 B 的依赖、60 张参考图和权重校验。可先使用样例回放。') from exc
        with Image.open(io.BytesIO(data), formats=['JPEG', 'PNG', 'WEBP']) as image:
            if image.width * image.height > 40_000_000:
                raise ValueError('图片超过 4000 万像素，请缩小后上传。')
            image.load()
            uid = 'upload_' + hashlib.sha256(data).hexdigest()[:12]
            t0 = perf_counter()
            rows = model.query(image, k=10, query_id=uid)
            global_ms = round((perf_counter() - t0) * 1000, 3)
            d = decide(rows, tau=TAU, threshold=threshold)
            rerank_detail = run_live_rerank(image, rows, threshold)
            rerank_detail['global_ms'] = global_ms


    cascade_place, cascade_stage = resolve_cascade(
        d['top1'], d['weighted'], rerank_detail, voting_available=True
    )
    confidence = assess_confidence(
        rows[0]['similarity'], d['gap'], threshold,
        weight_shares=d['weight_shares'], rerank_detail=rerank_detail,
    )

    rerank_detail['total_ms'] = round((perf_counter() - t0) * 1000, 3)
    return dict(
        d,
        query_id=uid,
        model='dinov2-small',
        model_label=MODEL_SOURCES['dinov2-small']['label'],
        condition='full',
        truth=None,
        voting_available=True,
        voting_note='',
        rerank=rerank_detail['final_place'],
        cascade=cascade_place,
        cascade_stage=cascade_stage,
        confidence=confidence,
        rerank_detail=rerank_detail,
        opt_figure=None,
        live_geometry_available=has_opencv(),
    )


def pair_geometry(db, query_id, ref_id):
    """Compute on-demand SIFT+RANSAC point correspondences for a formal query-reference pair."""
    mods = local_matcher()
    if mods is None:
        raise RuntimeError('当前环境未安装 opencv-python-headless，已使用离线几何证据表回放。')
    if query_id not in db.queries or ref_id not in db.images or db.images[ref_id]['split'] != 'reference':
        raise KeyError('无效的查询图或参考图编号')
    lm, _ = mods
    q_rel = 'direction-a/' + db.images[query_id]['path']
    r_rel = 'direction-a/' + db.images[ref_id]['path']
    with LOCK:
        t0 = perf_counter()
        ref_idx = sift_reference_index()
        ref_feat = ref_idx[ref_id] if ref_idx is not None else lm.reference(r_rel)
        with Image.open(A.parent / q_rel) as q_img:
            q_size = list(lm.resized(q_img).size)
            q_feat = lm.extract(q_img)
        stats = lm.verify(q_feat, ref_feat, geometry=True, evidence=True)
        elapsed_ms = round((perf_counter() - t0) * 1000, 3)
    return dict(
        query_id=query_id,
        reference_id=ref_id,
        query_size=q_size,
        ref_size=resized_dimensions(r_rel),
        elapsed_ms=elapsed_ms,
        **stats,
    )


@lru_cache(maxsize=120)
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
        self.send_header(
            'Content-Security-Policy',
            "default-src 'self'; img-src 'self' blob:; style-src 'self' 'unsafe-inline'; "
            "object-src 'none'; base-uri 'none'",
        )
        self.end_headers()
        try:
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError):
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
            return self.send_data(dict(
                self.server.catalog,
                model_file=MODEL.is_file(),
                opencv=has_opencv(),
            ))
        if url.path == '/api/case':
            q = params.get('id')
            model = params.get('model', 'dinov2-small')
            condition = params.get('condition', 'full')
            if q not in db.queries:
                return self.problem('找不到该查询。', 404)
            if model not in MODEL_SOURCES or condition not in ('full', 'cross'):
                return self.problem('不支持的模型或图库条件。', 400)
            detail = db.case_detail(q, model=model, condition=condition)
            fig = OPT_FIGURES / f'{q}.png'
            detail['opt_figure'] = (f'/opt-figure?id={q}' if model == 'dinov2-small'
                                    and condition == 'cross' and fig.is_file() else None)
            detail['live_geometry_available'] = has_opencv()
            return self.send_data(detail)
        if url.path == '/api/geometry':
            q = params.get('id', '')
            ref = params.get('ref', '')
            try:
                return self.send_data(pair_geometry(db, q, ref))
            except KeyError:
                return self.problem('找不到对应的查询图或参考图。', 404)
            except RuntimeError as exc:
                return self.problem(str(exc), 503)
        if url.path == '/opt-figure':
            qid = params.get('id', '')
            if qid in db.queries:
                fig = (OPT_FIGURES / f'{qid}.png').resolve()
                if fig.is_relative_to(OPT_FIGURES.resolve()) and fig.is_file():
                    return self.send_data(fig.read_bytes(), 'image/png', cache=True)
            return self.problem('找不到预渲染匹配图。', 404)
        if url.path == '/photo' and params.get('id') in db.images:
            path = (A / db.images[params['id']]['path']).resolve()
            if path.is_relative_to((A / 'photos').resolve()) and path.is_file():
                return self.send_data(
                    thumb(path, params.get('size') == 'small'), 'image/jpeg', cache=True
                )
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
            result = infer(data, db=self.server.db)
        except RuntimeError as exc:
            return self.problem(str(exc), 503)
        except (UnidentifiedImageError, Image.DecompressionBombError, OSError, ValueError, SyntaxError):
            return self.problem('图片无效、损坏或过大，请使用 4000 万像素以内的 JPG、PNG 或 WebP。')
        except Exception as exc:
            self.log_error('Inference error: %s', type(exc).__name__)
            return self.problem('检索失败，请检查环境和模型后重试。', 500)
        return self.send_data(result)


def dashboard_data(db, full, cross):
    """Keep the scope explicit, including the fixed population of the CPU benchmark."""
    from diagnostics import sensitivity
    rows = []
    for condition, records in [('full', full), ('cross', cross)]:
        for r in records:
            q, model = r['query_id'], r['model']
            opt = db.opt_predictions[model, condition, q]
            rows.append(dict(id=q, model=model, gallery=condition, split=r['split'],
                             truth=r['true_place_id'], gap=opt['gap'], called=bool(r['triggered']),
                             level=r['confidence_level'], stage=r['cascade_stage'], E3=opt['E3'], E4=opt['E4'],
                             **{code: r[key+'_place_id'] for code, key, _ in METHODS}))
    scans = [dict(r, split=split) for model in MODEL_SOURCES for condition in ('full', 'cross')
             for split in ('all', 'query_day', 'query_dusk')
             for r in sensitivity(db, model, condition, split)]
    bench = HERE / 'results/benchmark'
    try:
        times = read(bench/'queries.csv')
        env = json.loads((bench/'environment.json').read_text(encoding='utf8'))
        expected = {r['id']: r for r in rows if r['model']=='resnet50-v2' and r['gallery']=='full'}
        modes = ('E0', 'E2', 'E3', 'E4', 'E6', 'Cascade')
        if (len(times) != len(expected)*len(modes) or
                {(r['query_id'], r['mode']) for r in times} != {(q,m) for q in expected for m in modes}):
            raise ValueError('测速记录不完整')
        for r in times:
            q, mode = r['query_id'], r['mode']
            if (r['truth'] != expected[q]['truth'] or r['offline'] != expected[q][mode]
                    or not 0 <= float(r['combined_ms']) < float('inf') or r['called'] not in ('0','1')):
                raise ValueError('测速基准不一致')
    except (OSError, KeyError, TypeError, ValueError):
        times, env = [], {}
    return dict(rows=rows, scans=scans, times=times, environment=env)


def catalog_data(db):
    """Use the exact verified predictions from evaluate.py. Never mix in uploaded photos."""
    all_rows = list(db.all_model_predictions())
    from diagnostics import confidence_summary
    cross = [r for m in MODEL_SOURCES for r in db.predictions(m, 'cross')]
    dual_summary = list(summarize_dual_models(all_rows))
    rc_rows = db.risk_coverage_rows()
    spatial_rows = db.spatial_confusion_rows(all_rows)
    models_payload = {}
    for model, spec in MODEL_SOURCES.items():
        m_rows = [r for r in all_rows if r['model'] == model]
        models_payload[model] = {
            'label': spec['label'],
            'deployment_threshold': db.deployment_threshold(model),
            'summary': list(summarize(m_rows)),
            'queries': {
                r['query_id']: {
                    'place_id': r['true_place_id'],
                    'split': r['split'],
                    'top1': r['top1_place_id'],
                    'vote': r['vote_place_id'],
                    'weighted': r['weighted_place_id'],
                    'adaptive': r['adaptive_place_id'],
                    'rerank': r['rerank_place_id'],
                    'cascade': r['cascade_place_id'],
                    'cascade_stage': r['cascade_stage'],
                    'confidence_level': r['confidence_level'],
                    'confidence_label': r['confidence_label'],
                    'triggered': bool(r['triggered']),
                    'gap': float(r['gap']),
                    'threshold': float(r['threshold']),
                }
                for r in m_rows
            },
        }
    cross_summary = [
        r for r in read(OPT / 'summary.csv')
        if r['condition'] == 'cross'
    ]
    dino = models_payload['dinov2-small']
    return {
        'places': db.places,
        'references': len(db.images) - len(db.queries),
        'tau': TAU,
        'methods': [{'code': c, 'key': k, 'label': lbl} for c, k, lbl in METHODS],
        'models': models_payload,
        'dual_summary': dual_summary,
        'dashboard': dashboard_data(db, all_rows, cross),
        'cross_fusion': list(summarize_dual_models(cross)),
        'confidence_summary': [*confidence_summary(all_rows, 'full'), *confidence_summary(cross, 'cross')],
        'cross_summary': cross_summary,
        'risk_coverage': rc_rows,
        'spatial_confusion': spatial_rows,
        'queries': dino['queries'],
        'summary': dino['summary'],
    }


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
