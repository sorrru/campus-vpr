"""Campus DINOv2 retrieval. Paths in candidates are relative to campus-vpr."""
import argparse
import csv
import hashlib
import json
import platform
import time
from pathlib import Path

import numpy as np
import onnxruntime as ort
import PIL
from PIL import Image, ImageOps

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DATA = ROOT / "direction-a"
MANIFEST = DATA / "images.csv"
MODEL = HERE / "dinov2-small.onnx"
SHA = "83141175ec78b4ff9a2bb58a4c7c264ba0054d1c2e122e5a8114b79a8d4179ea"
CACHE = HERE / "reference.npz"


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def read_images(manifest=MANIFEST):
    with manifest.open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    seen = set()
    for r in rows:
        key = r["image_id"]
        if not key or key in seen or not r["place_id"]:
            raise ValueError(f"Missing or duplicate ID: {key}")
        seen.add(key)
        if r["split"] not in ("reference", "query_day", "query_dusk"):
            raise ValueError(f"Invalid split: {key}")
        path = (DATA / r["path"]).resolve()
        if not path.is_file():
            raise FileNotFoundError(path)
        r["path"] = path.relative_to(ROOT).as_posix()
    return rows


def preprocess(image):
    rgb = ImageOps.exif_transpose(image).convert("RGB")
    crop = ImageOps.fit(rgb, (224, 224), method=Image.Resampling.BICUBIC)
    x = np.asarray(crop, dtype=np.float32) / 255
    x -= [0.485, 0.456, 0.406]
    x /= [0.229, 0.224, 0.225]
    return np.ascontiguousarray(x.transpose(2, 0, 1)[None])


class Retriever:
    def __init__(self, rebuild=False, *, rows=None, cache_path=CACHE, manifest=MANIFEST):
        if not MODEL.exists() or digest(MODEL) != SHA:
            raise ValueError("Missing or incorrect dinov2-small.onnx; see README.md")
        options = ort.SessionOptions()
        options.intra_op_num_threads = 4
        self.session = ort.InferenceSession(str(MODEL), options, providers=["CPUExecutionProvider"])
        if rows is None:
            rows = read_images(manifest)
        self.refs = [r for r in rows if r["split"] == "reference"]
        self.queries = [r for r in rows if r["split"] != "reference"]
        if not self.refs:
            raise ValueError("No reference images")
        hashes = [digest(ROOT / r["path"]) for r in self.refs]
        signature = [SHA, "fit224-cls-v1", PIL.__version__, ort.__version__, np.__version__, hashes]
        self.key = hashlib.sha256(json.dumps(signature).encode()).hexdigest()
        if cache_path.exists() and not rebuild:
            with np.load(cache_path) as cache:
                if cache["key"].item() == self.key:
                    self.features = cache["features"]
                    return
        self.features = np.stack([self.encode(ROOT / r["path"]) for r in self.refs])
        np.savez(cache_path, key=self.key, features=self.features)

    def encode(self, image):
        if isinstance(image, Image.Image):
            pixels = preprocess(image)
        else:
            with Image.open(image) as im:
                pixels = preprocess(im)
        cls = self.session.run(None, {"pixel_values": pixels})[0][0, 0]
        norm = np.linalg.norm(cls)
        if not np.isfinite(norm) or norm == 0:
            raise ValueError("Invalid feature")
        return cls / norm

    def query(self, image, k=5, query_id=None):
        """Accept a path, binary stream or PIL image. Return ranked JSON-ready rows."""
        if k < 1:
            raise ValueError("k must be positive")
        if query_id is None:
            query_id = Path(image).stem if isinstance(image, (str, Path)) else "upload"
        scores = self.features @ self.encode(image)
        results = []
        for rank, i in enumerate(np.argsort(-scores, kind="stable")[:k], 1):
            ref = self.refs[i]
            results.append(dict(model="dinov2-small", query_id=query_id, rank=rank,
                                reference_id=ref["image_id"], reference_path=ref["path"],
                                place_id=ref["place_id"], similarity=float(scores[i])))
        return results


def batch(engine, k, out, manifest=MANIFEST):
    if not engine.queries:
        raise ValueError("No queries")
    engine.query(ROOT / engine.queries[0]["path"], k)
    candidates, times = [], []
    for row in engine.queries:
        path = ROOT / row["path"]
        start = time.perf_counter()
        result = engine.query(path, k, row["image_id"])
        elapsed = (time.perf_counter() - start) * 1000
        times.append(elapsed)
        candidates.extend(result)
    out.mkdir(parents=True, exist_ok=True)
    with (out / "candidates.csv").open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(candidates[0]))
        writer.writeheader()
        writer.writerows(candidates)
    report = dict(manifest_sha256=digest(manifest), model_sha256=SHA, index_key=engine.key,
                  references=len(engine.refs), queries=len(times), k=len(result),
                  python=platform.python_version(), system=platform.platform(),
                  processor=platform.processor(), provider="CPUExecutionProvider", threads=4,
                  numpy=np.__version__, pillow=PIL.__version__, onnxruntime=ort.__version__,
                  mean_ms=round(float(np.mean(times)), 3), median_ms=round(float(np.median(times)), 3),
                  p95_ms=round(float(np.percentile(times, 95)), 3),
                  query_ms={q["image_id"]: round(t, 3) for q, t in zip(engine.queries, times)})
    (out / "run.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"{len(times)} queries, {len(candidates)} candidates, mean {report['mean_ms']} ms")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["build", "batch", "query"])
    parser.add_argument("--image", type=Path)
    parser.add_argument("--manifest", type=Path, default=MANIFEST)
    parser.add_argument("--out", type=Path, default=HERE / "results")
    parser.add_argument("-k", type=int, default=5)
    args = parser.parse_args()
    if args.command == "query" and not args.image:
        parser.error("query requires --image")
    retriever = Retriever(rebuild=args.command == "build", manifest=args.manifest)
    if args.command == "batch":
        batch(retriever, args.k, args.out, args.manifest)
    elif args.command == "query":
        print(json.dumps(retriever.query(args.image, args.k), ensure_ascii=False, indent=2))
    else:
        print(CACHE, retriever.features.shape)
