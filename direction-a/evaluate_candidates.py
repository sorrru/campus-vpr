"""Join ranked image candidates to campus ground truth and emit per-query results."""

from __future__ import annotations

import argparse
import csv
import sys
from collections import defaultdict
from pathlib import Path

from summarize_recall import QUERY_SPLITS, read_rows


def evaluate(manifest: Path, candidates: Path) -> list[tuple[str, str, str, str, int | str]]:
    fields = ("image_id", "place_id", "split")
    images: dict[str, dict[str, str]] = {}
    for row in read_rows(manifest, fields):
        image_id = row["image_id"]
        if image_id in images or not image_id or not row["place_id"]:
            raise ValueError(f"Invalid or duplicate manifest ID: {image_id!r}")
        if row["split"] not in (*QUERY_SPLITS, "reference"):
            raise ValueError(f"Invalid split for {image_id}: {row['split']}")
        images[image_id] = row

    queries = {key: row["place_id"] for key, row in images.items() if row["split"] in QUERY_SPLITS}
    references = {key: row["place_id"] for key, row in images.items() if row["split"] == "reference"}
    ranked: dict[str, dict[str, list[tuple[int, str]]]] = defaultdict(lambda: defaultdict(list))
    fields = ("model", "query_id", "reference_id", "rank", "place_id")
    for row in read_rows(candidates, fields):
        model, query_id, reference_id = row["model"], row["query_id"], row["reference_id"]
        if not model or query_id not in queries or reference_id not in references:
            raise ValueError(f"Invalid candidate: {model!r} / {query_id!r} / {reference_id!r}")
        if row["place_id"] != references[reference_id]:
            raise ValueError(f"Candidate place disagrees with manifest: {reference_id}")
        ranked[model][query_id].append((int(row["rank"]), reference_id))

    if not ranked:
        raise ValueError("Candidate file has no data")
    results = []
    for model, by_query in sorted(ranked.items()):
        missing = queries.keys() - by_query.keys()
        if missing:
            raise ValueError(f"{model} is missing {len(missing)} queries, including {min(missing)}")
        for query_id, truth in sorted(queries.items()):
            items = sorted(by_query[query_id])
            ranks = [rank for rank, _ in items]
            if len(items) < 5 or ranks != list(range(1, len(items) + 1)):
                raise ValueError(f"Expected at least five consecutive ranks for {model} / {query_id}")
            if len({reference_id for _, reference_id in items}) != len(items):
                raise ValueError(f"Duplicate reference for {model} / {query_id}")
            best_place = references[items[0][1]]
            first_hit = next((rank for rank, reference_id in items if references[reference_id] == truth), "")
            results.append((model, query_id, truth, best_place, first_hit))
    return results


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("candidates", type=Path)
    args = parser.parse_args()
    try:
        rows = evaluate(args.manifest, args.candidates)
    except (OSError, ValueError) as error:
        parser.exit(2, f"{error}\n")

    writer = csv.writer(sys.stdout, lineterminator="\n")
    writer.writerow(("model", "query_id", "true_place_id", "top1_place_id", "first_hit_rank"))
    writer.writerows(rows)


if __name__ == "__main__":
    main()
