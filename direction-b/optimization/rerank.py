"""Integration API. Accept a PIL image and the original ordered global candidates."""
import json
from time import perf_counter
from pathlib import Path

HERE = Path(__file__).resolve().parent


def gap(rows):
    best = rows[0]
    for row in rows[1:]:
        if row["place_id"] != best["place_id"]:
            return float(best["similarity"]) - float(row["similarity"])
    return None


def combine(rows, stats=None):
    """Only the first three ranks are eligible. Preserve global scores and ranks."""
    top = []
    for i,row in enumerate(rows[:3],1):
        info = dict(matches=None, inliers=None, inlier_ratio=None, reason="", local_score=None)
        if stats is not None:
            info.update(stats[row["reference_id"]])
        g = (float(row["similarity"]) + 1) / 2
        score = g if stats is None else .8*g + .2*info["local_score"]
        top.append(dict(row, old_rank=i, final_score=score, **info))
    top.sort(key=lambda r:-r["final_score"])
    for i,r in enumerate(top,1):
        r["new_rank"] = i
    return top


def rerank(image, candidates, config=None, *, index=None, evidence=False):
    """Use a trusted reference index, never query filenames or true labels."""
    start = perf_counter()
    rows = sorted(candidates, key=lambda r:int(r["rank"]))
    if len(rows)<3 or len({r["reference_id"] for r in rows})!=len(rows):
        raise ValueError("Supply at least three distinct reference images")
    model = rows[0]["model"]
    if config is None:
        config = json.loads((HERE/"results/config.json").read_text(encoding="utf8"))["deployment"][model]
    mode = config.get("mode","E6")
    if mode not in ("E0","E3","E4","E6"):
        raise ValueError(mode)
    delta = gap(rows)
    threshold = config.get("threshold")
    reason = ""
    stats = None
    if delta is None:
        reason = "need_other_place"
    elif mode=="E0" or (mode=="E6" and delta>threshold):
        reason = "baseline" if mode=="E0" else "large_gap"
    else:
        try:
            if __package__:
                from . import local_match as lm
            else:
                import local_match as lm
        except ImportError:
            reason = "opencv_unavailable"
        else:
            features = lm.extract(image)
            stats = {}
            for r in rows[:3]:
                rid = r["reference_id"]
                ref = index[rid] if index is not None else lm.reference(r["reference_path"])
                stats[rid] = lm.verify(features, ref, geometry=mode!="E3", evidence=evidence)
            if not any(r["local_score"] for r in stats.values()):
                reason = "no_local_support"
    top = combine(rows,stats)
    return dict(query_id=rows[0]["query_id"], model=model, baseline_place=rows[0]["place_id"],
                final_place=top[0]["place_id"], gap=delta, threshold=threshold, triggered=stats is not None,
                fallback_reason=reason, candidates=top, local_ms=(perf_counter()-start)*1000)


def query(engine, image, query_id="upload", config=None, **kwargs):
    """End-to-end single-image entry point for DINOv2. Use the decoded PIL image."""
    start = perf_counter()
    rows = engine.query(image,k=10,query_id=query_id)
    global_ms = (perf_counter()-start)*1000
    result = rerank(image,rows,config,**kwargs)
    result.update(global_ms=global_ms, total_ms=(perf_counter()-start)*1000)
    return result
