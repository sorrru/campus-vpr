"""Pixel-only SIFT matching. Cache only the reference set in normal use."""
import hashlib
from pathlib import Path

import cv2 as cv
import numpy as np
from PIL import Image, ImageOps

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
CACHE = HERE / "cache"
cv.setNumThreads(4)
SIZE = 960
LIMIT = 1500


def resized(image):
    rgb = ImageOps.exif_transpose(image).convert("RGB")
    rgb.thumbnail((SIZE, SIZE), Image.Resampling.LANCZOS)
    return rgb


def extract(image):
    gray = np.asarray(resized(image).convert("L"))
    keys, desc = cv.SIFT_create(nfeatures=LIMIT).detectAndCompute(gray, None)
    if desc is None:
        return np.empty((0, 2), np.float32), np.empty((0, 128), np.float32)
    return np.float32([k.pt for k in keys[:LIMIT]]), desc[:LIMIT]


def reference(path):
    path = ROOT / path
    with path.open("rb") as f:
        digest = hashlib.file_digest(f, "sha256").hexdigest()
    key = f"{digest}-{cv.__version__}-{Image.__version__}-{SIZE}-{LIMIT}-v1"
    dest = CACHE / (key + ".npz")
    if dest.exists():
        with np.load(dest, allow_pickle=False) as data:
            return data["xy"], data["desc"]
    CACHE.mkdir(exist_ok=True)
    with Image.open(path) as image:
        xy, desc = extract(image)
    np.savez(dest, xy=xy, desc=desc)
    return xy, desc


def verify(query, ref, geometry=True, evidence=False):
    q, a = query
    r, b = ref
    unique = {}
    if len(a) and len(b) >= 2:
        pairs = cv.BFMatcher(cv.NORM_L2).knnMatch(a, b, k=2)
        for best, second in pairs:
            if best.distance < .75 * second.distance:
                prev = unique.get(best.trainIdx)
                if prev is None or best.distance < prev.distance:
                    unique[best.trainIdx] = best
    matches = list(unique.values())
    n = len(matches)
    src = q[[m.queryIdx for m in matches]]
    dst = r[[m.trainIdx for m in matches]]
    mask = np.zeros(n, bool)
    reason = "too_few_matches" if n < 8 else ""
    if geometry and n >= 8:
        try:
            h, valid = cv.findHomography(src, dst, cv.RANSAC, 4.0)
            if h is None or valid is None or not np.isfinite(h).all() or np.linalg.matrix_rank(h) < 3:
                reason = "invalid_geometry"
            else:
                mask = valid.ravel().astype(bool)
                if mask.sum() < 8 or mask.mean() < .25:
                    reason = "weak_geometry"
        except (cv.error, np.linalg.LinAlgError):
            reason = "invalid_geometry"
    count = int(mask.sum())
    ratio = count / n if n else 0.
    score = 0. if reason else min(count / 30, 1.) * ratio
    result = dict(matches=n, inliers=count if geometry else None,
                  inlier_ratio=ratio if geometry else None, reason=reason,
                  local_score=score if geometry else min(n / 30, 1.))
    if evidence:
        result.update(points_query=src.tolist(), points_reference=dst.tolist(), mask=mask.tolist())
    return result
