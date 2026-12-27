"""Offline replay. The only decision parameter fitted on queries is the gap threshold."""
import hashlib
import json
import random
import statistics

import numpy as np
from local_match import ROOT, cv, Image
from prepare import inputs, OUT, read, save, SOURCES
from rerank import combine, gap


def percentile(values):
    return float(np.percentile(values,20,method="linear"))


def main():
    images, _, groups = inputs()
    pairs = {}
    for r in read(OUT/"matches.csv"):
        pairs[r["query_id"],r["reference_id"]] = dict(
            matches=int(r["matches"]),inliers=int(r["inliers"]),inlier_ratio=float(r["inlier_ratio"]),
            local_score=float(r["local_score"]),reason=r["reason"])
    config = dict(opencv=cv.__version__,numpy=np.__version__,pillow=Image.__version__,
                  manifest_sha256=hashlib.sha256((ROOT/"direction-a/images.csv").read_bytes()).hexdigest(),
                  percentile=20,method="linear",folds={},deployment={})
    details, scores, summary, random_runs = [], [], [], []
    for model in SOURCES:
        for condition in ("full","cross"):
            queries = sorted(q for m,c,q in groups if (m,c)==(model,condition))
            folds = {q:int(images[q]["place_id"][1:])%5 for q in queries}
            gaps = {q:gap(groups[model,condition,q]) for q in queries}
            if None in gaps.values():
                raise ValueError("Missing competing place")
            thresholds = {i:percentile([gaps[q] for q in queries if folds[q]!=i]) for i in range(5)}
            config["folds"][model+"/"+condition] = thresholds
            if condition=="full":
                config["deployment"][model] = dict(mode="E6",threshold=percentile(list(gaps.values())))
            block=[]
            for q in queries:
                rows = groups[model,condition,q]
                threshold = thresholds[folds[q]]
                trigger = gaps[q]<=threshold
                stats = {r["reference_id"]:pairs[q,r["reference_id"]] for r in rows[:3]}
                raw = {i:dict(matches=s["matches"],local_score=min(1,s["matches"]/30)) for i,s in stats.items()}
                geom = combine(rows,stats)
                for r in geom:
                    scores.append(dict(model=model,condition=condition,query_id=q,**{
                        k:r[k] for k in ("reference_id","place_id","old_rank","new_rank","similarity",
                                         "matches","inliers","inlier_ratio","local_score","final_score","reason")}))
                truth = images[q]["place_id"]
                base = rows[0]["place_id"]
                final = geom[0]["place_id"]
                reason = "large_gap" if not trigger else (
                    "" if any(s["local_score"] for s in stats.values()) else "no_local_support")
                block.append(dict(model=model,condition=condition,query_id=q,split=images[q]["split"],
                                  fold=folds[q],truth=truth,gap=gaps[q],threshold=threshold,triggered=int(trigger),
                                  fallback_reason=reason,top3_hit=int(any(r["place_id"]==truth for r in rows[:3])),
                                  E0=base,E3=combine(rows,raw)[0]["place_id"],E4=final,E6=final if trigger else base))
            details.extend(block)
            for split in ("all","query_day","query_dusk"):
                subset=[r for r in block if split in ("all",r["split"])]
                for mode in ("E0","E3","E4","E6"):
                    correct=sum(r[mode]==r["truth"] for r in subset)
                    summary.append(dict(model=model,condition=condition,split=split,mode=mode,n=len(subset),
                        hits=correct,recall1_pct=round(100*correct/len(subset),3),
                        calls=sum(r["triggered"] if mode=="E6" else int(mode!="E0") for r in subset),
                        fixed=sum(r[mode]==r["truth"]!=r["E0"] for r in subset),
                        introduced=sum(r[mode]!=r["truth"]==r["E0"] for r in subset)))
            n=sum(r["triggered"] for r in block)
            random_hits=[]
            for seed in range(30):
                selected=set(random.Random(seed).sample(queries,n))
                hits=sum(r["truth"]==r["E4" if r["query_id"] in selected else "E0"] for r in block)
                random_hits.append(hits)
                random_runs.append(dict(model=model,condition=condition,seed=seed,calls=n,hits=hits,n=len(block)))
            print(model,condition,"E5 mean hits",round(statistics.mean(random_hits),2),
                  "range",min(random_hits),max(random_hits),"flagged errors",
                  sum(r["triggered"] and r["truth"]!=r["E0"] for r in block))
    save("predictions.csv",details)
    save("evidence.csv",scores)
    save("summary.csv",summary)
    save("random_control.csv",random_runs)
    (OUT/"config.json").write_text(json.dumps(config,indent=2)+"\n",encoding="utf8")


if __name__=="__main__":
    main()
