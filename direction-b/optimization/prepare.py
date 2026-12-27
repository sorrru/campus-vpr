"""Generate reusable evidence for offline ablations. Never use these caches for latency."""
import csv
from collections import defaultdict
from PIL import Image
from local_match import ROOT, HERE, extract, reference, verify

OUT = HERE / "results"
SOURCES = {"dinov2-small": HERE.parent/"campus-20/candidates.csv",
           "resnet50-v2": ROOT/"direction-c/results/resnet50/campus-20/candidates.csv"}


def read(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def save(name, rows):
    OUT.mkdir(exist_ok=True)
    with (OUT/name).open("w", encoding="utf8", newline="") as f:
        w = csv.DictWriter(f, list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def inputs():
    images = {r["image_id"]: r for r in read(ROOT/"direction-a/images.csv")}
    refs = {i: "direction-a/"+r["path"] for i,r in images.items() if r["split"]=="reference"}
    queries = images.keys()-refs.keys()
    if len(refs)!=60 or len(queries)!=120:
        raise ValueError("Expected 20-site split")
    groups = {}
    for model,path in SOURCES.items():
        ranked = defaultdict(list)
        for row in read(path):
            rid = row["reference_id"]
            if (refs[rid]!=row["reference_path"] or row["place_id"]!=images[rid]["place_id"]
                    or row["model"]!=model):
                raise ValueError(row)
            ranked[row["query_id"]].append(row)
        if ranked.keys()!=queries:
            raise ValueError(model)
        for q,rows in ranked.items():
            rows.sort(key=lambda r:int(r["rank"]))
            if [int(r["rank"]) for r in rows]!=list(range(1,11)) or len({r["reference_id"] for r in rows})!=10:
                raise ValueError(q)
            groups[model,"full",q] = rows
            cross = [r for r in rows if images[r["reference_id"]]["view"]!=images[q]["view"]]
            if len(cross)<3:
                raise ValueError(f"Need a deeper ranking for {q}")
            groups[model,"cross",q] = cross
    return images,refs,groups


if __name__ == "__main__":
    images, refs, groups = inputs()
    needed = defaultdict(set)
    for (_,_,q), rows in groups.items():
        needed[q].update(r["reference_id"] for r in rows[:3])
    index = {i:reference(p) for i,p in refs.items()}
    records = []
    for j,q in enumerate(sorted(needed),1):
        with Image.open(ROOT/"direction-a"/images[q]["path"]) as im:
            features = extract(im)
        for rid in sorted(needed[q]):
            records.append(dict(query_id=q, reference_id=rid, **verify(features,index[rid])))
        if j%20==0:
            print(j,len(records),flush=True)
    save("matches.csv",records)
