"""Check the B handoff using IDs only, without the model or raw photos."""
import csv
import hashlib
import json
import math
from pathlib import Path

OUT = Path(__file__).resolve().parent / "sped-test"


def read(name):
    with (OUT / name).open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def check():
    images = read("images.csv")
    refs = {r["image_id"]: r for r in images if r["split"] == "reference"}
    queries = {r["image_id"]: r for r in images if r["split"] == "query"}
    truth = read("ground_truth.csv")
    run = json.loads((OUT / "run.json").read_text())
    if run["manifest_sha256"] != hashlib.sha256((OUT / "images.csv").read_bytes()).hexdigest():
        raise ValueError("Manifest digest mismatch")
    if not (len(images) == 1214 and len(refs) == len(queries) == len(truth) == 607
            and {t["query_id"] for t in truth} == queries.keys()
            and {t["positive_reference_id"] for t in truth} == refs.keys()):
        raise ValueError("Incomplete or duplicate IDs")
    groups = {q: [] for q in queries}
    for row in read("candidates.csv"):
        ref = refs[row["reference_id"]]
        if row["reference_path"] != ref["path"] or row["place_id"] != ref["place_id"]:
            raise ValueError(row)
        groups[row["query_id"]].append(row)
    hits = {1: 0, 5: 0, 10: 0}
    for t in truth:
        q, pos = t["query_id"], t["positive_reference_id"]
        if not queries[q]["place_id"] == t["true_place_id"] == refs[pos]["place_id"]:
            raise ValueError(t)
        rows = sorted(groups[q], key=lambda r: int(r["rank"]))
        ids = [r["reference_id"] for r in rows]
        scores = [float(r["similarity"]) for r in rows]
        if (len(set(ids)) != 10 or [int(r["rank"]) for r in rows] != list(range(1, 11))
                or not all(map(math.isfinite, scores)) or scores != sorted(scores, reverse=True)):
            raise ValueError(f"Invalid ranking: {q}")
        for k in hits:
            hits[k] += pos in ids[:k]
    for k, n in hits.items():
        print(f"Recall@{k}: {n}/{len(truth)} = {n / len(truth):.2%}")


if __name__ == "__main__":
    check()
