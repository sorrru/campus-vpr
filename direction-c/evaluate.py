import argparse
import csv
import hashlib
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
B = ROOT / "direction-b"
CAMPUS = "campus-20"
GROUPS = {CAMPUS: (60,120), "sped-test": (607,607),
          **{"gardens-point/"+g:(200,200) for g in ("view","night","both")}}
FIELDS = "model,query_id,rank,reference_id,reference_path,place_id,similarity"


def read(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def save(path, header, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(header.split(","))
        w.writerows(rows)


def manifest(group):
    rows = read((ROOT/"direction-a" if group == CAMPUS else B/group)/"images.csv")
    if group == CAMPUS:
        import subprocess
        listing = subprocess.check_output(["git","ls-tree","-r","HEAD","direction-a/photos"],cwd=ROOT,text=True)
        hashes = {line.split("\t")[1]:line.split()[2] for line in listing.splitlines()}
    refs, queries = {}, {}
    for r in rows:
        key = r["image_id"]
        if not key or key in refs or key in queries:
            raise ValueError(key)
        if group == CAMPUS:
            r["path"] = "direction-a/" + r["path"]
            r["blob"] = hashes[r["path"]]
        (refs if r["split"] == "reference" else queries)[key] = r
    if (len(refs),len(queries)) != GROUPS[group]:
        raise ValueError("Incomplete manifest")
    if group == CAMPUS and Counter(r["split"] for r in queries.values()) != {"query_day":60,"query_dusk":60}:
        raise ValueError("Invalid split")
    return refs, queries


def valid(row):
    path = ROOT/row["path"]
    if not path.is_file():
        return False
    data = path.read_bytes()
    if "blob" in row:
        return hashlib.sha1(f"blob {len(data)}\0".encode()+data).hexdigest() == row["blob"]
    return hashlib.sha256(data).hexdigest() == row["sha256"]


def evaluate(group, path, out):
    refs, queries = manifest(group)
    truth = {q:r["place_id"] for q,r in queries.items()}
    if group != CAMPUS:
        truth = {r["query_id"]:r["positive_reference_id"] for r in read(B/group/"ground_truth.csv")}
        if truth.keys() != queries.keys() or not set(truth.values()) <= refs.keys():
            raise ValueError("Invalid ground truth")
    ranks = defaultdict(dict)
    models = set()
    for r in read(path):
        q,k,ref = r["query_id"],int(r["rank"]),r["reference_id"]
        if k in ranks[q] or ref not in refs or r["place_id"] != refs[ref]["place_id"]:
            raise ValueError((q,k,ref))
        ranks[q][k] = r
        models.add(r["model"])
    if len(models)!=1 or ranks.keys()!=queries.keys():
        raise ValueError(f"Incomplete or mixed predictions: {path}")
    model = models.pop()
    results = defaultdict(list)
    a,d,details = [],[],[]
    for q,row in queries.items():
        candidates = ranks[q]
        if sorted(candidates)!=list(range(1,11)) or len({r["reference_id"] for r in candidates.values()})!=10:
            raise ValueError(q)
        field = "place_id" if group == CAMPUS else "reference_id"
        hit = next((k for k in range(1,11) if candidates[k][field]==truth[q]),11)
        top = candidates[1]
        results[row["split"]].append(hit)
        details.append([q,truth[q],top[field],hit if hit<=10 else ""])
        if group == CAMPUS:
            a.append([model,q,truth[q],top[field],hit if hit<=5 else ""])
            d.append([q,top[field],top["reference_id"],top["similarity"]])
    if a:
        save(out/"to_A.csv","model,query_id,true_place_id,top1_place_id,first_hit_rank",a)
        save(out/"to_D.csv","query_id,top1_place_id,reference_id,similarity",d)
    save(out/"per_query.csv","query_id,truth,top1,first_hit_rank_at_10",details)
    return [[model,group,s,len(h),*[sum(i<=k for i in h)/len(h) for k in (1,5,10)]] for s,h in results.items()]


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--group", choices=GROUPS)
    args = parser.parse_args()
    summary = []
    for g in ([args.group] if args.group else GROUPS):
        for name,source in [("dinov2", B),("resnet50", HERE/"results/resnet50")]:
            path = source/g/"candidates.csv"
            if path.exists():
                summary.extend(evaluate(g,path,HERE/"results"/name/g))
            else:
                print("Missing",path)
    for row in summary:
        print(*row)
    save(HERE/"results"/("summary.csv" if not args.group else args.group.replace("/","-")+".csv"),
         "model,dataset,split,queries,R@1,R@5,R@10",summary)
