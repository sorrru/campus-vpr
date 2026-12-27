"""Compare full, view-matched and view-excluded campus reference sets."""
import csv
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
VIEWS = ("front", "left", "right")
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
        first = {}
        for excluded in VIEWS:
            for candidate in ranked:
                if images[candidate["reference_id"]]["view"] != excluded:
                    first[excluded] = candidate
                    break
            else:
                raise ValueError(f"Need more candidates for {model} / {q} excluding {excluded}")
        other = first.pop(query["view"])
        truth = query["place_id"]
        controls = {}
        for i, (removed, hit) in enumerate(first.items(), 1):
            controls[f"control{i}_removed"] = removed
            controls[f"control{i}_reference"] = hit["reference_id"]
            controls[f"control{i}_correct"] = int(hit["place_id"] == truth)
        yield dict(model=model, split=query["split"], query_id=q, true_place_id=truth,
                   view=query["view"], top1_reference=ranked[0]["reference_id"],
                   top1_correct=int(ranked[0]["place_id"] == truth),
                   filtered_reference=other["reference_id"], original_rank=other["rank"],
                   filtered_place_id=other["place_id"], filtered_correct=int(other["place_id"] == truth),
                   **controls, control_mean=(controls["control1_correct"] + controls["control2_correct"]) / 2)


def write(filename, rows):
    with (HERE / filename).open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def main():
    rows = read(ROOT / "direction-a/images.csv")
    images = {r["image_id"]: r for r in rows}
    expected = {(f"P{i:02d}", split, view) for i in range(1, 21)
                for split in ("reference", "query_day", "query_dusk")
                for view in VIEWS}
    if (len(rows) != len(images) or len(rows) != len(expected)
            or {(r["place_id"], r["split"], r["view"]) for r in rows} != expected):
        raise ValueError("Expected all 20 places with three views in each split")
    results = [r for model, path in SOURCES.items() for r in evaluate(model, path, images)]
    write("view_ablation.csv", results)
    summary = []
    for model in SOURCES:
        for split in ("query_day", "query_dusk", "all"):
            group = [r for r in results if r["model"] == model and split in ("all", r["split"])]
            before = sum(r["top1_correct"] for r in group)
            after = sum(r["filtered_correct"] for r in group)
            kept = sum(r["control_mean"] for r in group)
            n = len(group)
            summary.append(dict(model=model, split=split, queries=n, full_hits=before,
                                kept_hits_two_trials=int(2*kept), excluded_hits=after,
                                full_pct=round(100*before/n, 4), kept_pct=round(100*kept/n, 4),
                                excluded_pct=round(100*after/n, 4), gap_pp=round(100*(kept-after)/n, 4)))
            print(f"{model} {split}: full {before/n:.2%}, kept {kept/n:.2%}, excluded {after/n:.2%}")
    write("view_ablation_summary.csv", summary)


if __name__ == "__main__":
    main()
