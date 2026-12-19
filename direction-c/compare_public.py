"""Verify strict public retrieval against raw candidates and compare paired outcomes."""
from collections import defaultdict
from math import isclose, isfinite
from evaluate import read, save, HERE, B, GROUPS, CAMPUS

RESULTS = HERE/"results"


def hits(group, folder, truth):
    ranks = defaultdict(list)
    for r in read(folder/group/"candidates.csv"):
        ranks[r["query_id"]].append((int(r["rank"]), r["reference_id"], float(r["similarity"])))
    assert ranks.keys() == truth.keys()
    outcome = {}
    for q, rows in ranks.items():
        rows.sort()
        assert [r[0] for r in rows] == list(range(1,11))
        assert all(isfinite(r[2]) for r in rows)
        assert all(a[2]>=b[2] for a,b in zip(rows,rows[1:]))
        outcome[q] = next((k for k,ref,_ in rows if ref==truth[q]),11)
    return outcome


def compare():
    summary = {(r["model"],r["dataset"]):r for r in read(RESULTS/"summary.csv")}
    table, details = [], []
    for group,(_,n) in GROUPS.items():
        if group==CAMPUS:
            continue
        truth = {r["query_id"]:r["positive_reference_id"] for r in read(B/group/"ground_truth.csv")}
        assert len(truth)==n
        d = hits(group,B,truth)
        r = hits(group,RESULTS/"resnet50",truth)
        for q in truth:
            details.append([group,q,truth[q],d[q] if d[q]<=10 else "",r[q] if r[q]<=10 else ""])
        for k in [1,5,10]:
            ds = {q for q in truth if d[q]<=k}
            rs = {q for q in truth if r[q]<=k}
            for name,matched in [("dinov2-small",ds),("resnet50-v2",rs)]:
                assert isclose(float(summary[name,group][f"R@{k}"]),len(matched)/n)
            table.append([group,k,n,len(ds),len(rs),round(100*(len(ds)-len(rs))/n,2),
                          len(ds&rs),len(ds-rs),len(rs-ds),len(truth.keys()-ds-rs)])
    save(RESULTS/"public_comparison.csv","dataset,K,queries,dino_hits,resnet_hits,dino_minus_resnet_pp,both,dino_only,resnet_only,neither",table)
    save(RESULTS/"public_ranks.csv","dataset,query_id,positive_reference_id,dino_rank_at_10,resnet_rank_at_10",details)


if __name__ == "__main__":
    compare()
