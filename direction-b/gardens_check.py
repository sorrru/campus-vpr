"""Verify the three Gardens Point runs with the standard library only."""
import csv
import hashlib
import json
import math
from pathlib import Path

OUT = Path(__file__).resolve().parent / "gardens-point"
PAIRS = {
    "view": ("day_left", "day_right"),
    "night": ("day_right", "night_right"),
    "both": ("day_left", "night_right"),
}


def write(path, rows):
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def read(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def verify(name):
    folder = OUT / name
    manifest = folder / "images.csv"
    images = read(manifest)
    run = json.loads((folder / "run.json").read_text())
    if hashlib.sha256(manifest.read_bytes()).hexdigest() != run["manifest_sha256"]:
        raise ValueError(f"{name}: manifest changed")
    refs, queries = {}, {}
    for split, target, route in zip(("reference", "query"), (refs, queries), PAIRS[name]):
        for row in images:
            if row["split"] == split:
                if row["route"] != route or row["image_id"] in target:
                    raise ValueError(row)
                target[row["image_id"]] = row
    truth = read(folder / "ground_truth.csv")
    if not (len(images) == 400 and len(refs) == len(queries) == len(truth) == 200
            and {t["query_id"] for t in truth} == queries.keys()
            and {t["positive_reference_id"] for t in truth} == refs.keys()):
        raise ValueError(f"{name}: invalid split or truth")
    groups = {q: [] for q in queries}
    for row in read(folder / "candidates.csv"):
        r = refs[row["reference_id"]]
        if row["place_id"] != r["place_id"] or row["reference_path"] != r["path"]:
            raise ValueError(row)
        groups[row["query_id"]].append(row)
    details = []
    for t in truth:
        q = t["query_id"]
        pos = refs[t["positive_reference_id"]]
        if not queries[q]["place_id"] == t["true_place_id"] == pos["place_id"]:
            raise ValueError(t)
        rows = sorted(groups[q], key=lambda r: int(r["rank"]))
        scores = [float(r["similarity"]) for r in rows]
        if ([int(r["rank"]) for r in rows] != list(range(1, 11))
                or len({r["reference_id"] for r in rows}) != 10
                or not all(map(math.isfinite, scores)) or scores != sorted(scores, reverse=True)):
            raise ValueError(q)
        offsets = [abs(int(refs[r["reference_id"]]["frame"]) - int(queries[q]["frame"])) for r in rows]
        details.append(dict(**t, top1_reference_id=rows[0]["reference_id"],
                            first_hit_rank=next((i for i,d in enumerate(offsets,1) if d == 0), ""),
                            first_hit_rank_pm2=next((i for i,d in enumerate(offsets,1) if d <= 2), "")))
    write(folder / "per_query.csv", details)
    # Keep identical frame coverage across the three sensitivity runs.
    reduced = [r for r in details if r["true_place_id"] not in {"gp_179", "gp_183"}]
    for tolerance, key, sample in [(0, "first_hit_rank", details),
                                   (2, "first_hit_rank_pm2", details),
                                   (0, "first_hit_rank", reduced)]:
        counts = [sum((r[key] or 11) <= k for r in sample) for k in (1, 5, 10)]
        print(name, tolerance, len(sample), counts, run["mean_ms"])
        yield dict(experiment=name, tolerance=tolerance, queries=len(sample),
                   **{f"recall_at_{k}": n / len(sample) for k,n in zip((1,5,10),counts)},
                   mean_ms=run["mean_ms"])


if __name__ == "__main__":
    write(OUT / "summary.csv", [row for name in PAIRS for row in verify(name)])
