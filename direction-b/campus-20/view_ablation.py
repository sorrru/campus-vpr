"""Compute campus Recall@1 before and after excluding the query's view."""
import csv
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SOURCES = {
    "dinov2-small": HERE / "candidates.csv",
    "resnet50-v2": ROOT / "direction-c/results/resnet50/campus-20/candidates.csv",
}


def read(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def evaluate(model, path, images):
    queries = {i for i, r in images.items() if r["split"] != "reference"}
    groups = defaultdict(list)
    for row in read(path):
        ref = images[row["reference_id"]]
        if (row["model"] != model or ref["split"] != "reference"
                or ref["place_id"] != row["place_id"]):
            raise ValueError(f"Inconsistent reference in {path}: {row}")
        groups[row["query_id"]].append(row)
    if groups.keys() != queries:
        raise ValueError(f"Query IDs differ from the manifest in {path}")

    for q in sorted(queries):
        query = images[q]
        ranked = sorted(groups[q], key=lambda r: int(r["rank"]))
        if ([int(r["rank"]) for r in ranked] != list(range(1, 11))
                or len({r["reference_id"] for r in ranked}) != 10):
            raise ValueError(f"Invalid Top-10 for {model} / {q}")
        # Filtering an ordered prefix gives the exact new first hit if one survives.
        other = next((r for r in ranked if images[r["reference_id"]]["view"] != query["view"]), None)
        if other is None:
            raise ValueError(f"Need more candidates for {model} / {q}")
        truth = query["place_id"]
        yield dict(model=model, split=query["split"], query_id=q, true_place_id=truth,
                   view=query["view"], top1_reference=ranked[0]["reference_id"],
                   top1_correct=int(ranked[0]["place_id"] == truth),
                   filtered_reference=other["reference_id"], original_rank=other["rank"],
                   filtered_place_id=other["place_id"], filtered_correct=int(other["place_id"] == truth))


def main():
    rows = read(ROOT / "direction-a/images.csv")
    images = {r["image_id"]: r for r in rows}
    expected = {(f"P{i:02d}", split, view) for i in range(1, 21)
                for split in ("reference", "query_day", "query_dusk")
                for view in ("front", "left", "right")}
    if (len(rows) != len(images) or len(rows) != len(expected)
            or {(r["place_id"], r["split"], r["view"]) for r in rows} != expected):
        raise ValueError("Expected all 20 places with three views in each split")
    results = [r for model, path in SOURCES.items() for r in evaluate(model, path, images)]
    with (HERE / "view_ablation.csv").open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(results[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(results)
    for model in SOURCES:
        for split in ("query_day", "query_dusk", "all"):
            group = [r for r in results if r["model"] == model and split in ("all", r["split"])]
            before = sum(r["top1_correct"] for r in group)
            after = sum(r["filtered_correct"] for r in group)
            print(f"{model} {split}: {before}/{len(group)} -> {after}/{len(group)} ({after/len(group):.2%})")


if __name__ == "__main__":
    main()
