"""Summarize campus retrieval results by model and query time."""

import argparse
import csv
import sys
from collections import Counter, defaultdict
from pathlib import Path


QUERY_SPLITS = ("query_day", "query_dusk")


def read_rows(path, required_fields):
    with path.open(encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)
        missing = set(required_fields).difference(reader.fieldnames or ())
        if missing:
            raise ValueError(f"{path} 缺少字段 {', '.join(sorted(missing))}")
        for line, row in enumerate(reader, start=2):
            if None in row or any(value is None for value in row.values()):
                raise ValueError(f"{path} 第 {line} 行字段数量有误")
            yield {key: value.strip() for key, value in row.items()}


def summarize(images_path, evaluation_path):
    queries = {}
    image_ids = set()
    for row in read_rows(images_path, ("image_id", "place_id", "split")):
        image_id, place, split = row["image_id"], row["place_id"], row["split"]
        if not image_id or not place or image_id in image_ids:
            raise ValueError(f"照片 ID 重复或缺少照片/地点标签 {image_id!r}")
        image_ids.add(image_id)
        if split in QUERY_SPLITS:
            queries[image_id] = (place, split)
        elif split != "reference":
            raise ValueError(f"未知数据划分 {image_id} / {split}")

    split_counts = Counter(split for _, split in queries.values())
    if any(split_counts[split] == 0 for split in QUERY_SPLITS):
        raise ValueError("照片清单需要同时包含白天查询和傍晚查询")

    outcomes = defaultdict(dict)
    fields = ("model", "query_id", "true_place_id", "top1_place_id", "first_hit_rank")
    for row in read_rows(evaluation_path, fields):
        model, query_id = row["model"], row["query_id"]
        if not model or query_id not in queries or query_id in outcomes[model]:
            raise ValueError(f"缺少模型名，或查询 ID 未知或重复 {model!r} / {query_id!r}")
        place, _ = queries[query_id]
        if row["true_place_id"] != place or not row["top1_place_id"]:
            raise ValueError(f"真值与清单不一致或缺少 Top-1 预测 {model} / {query_id}")
        rank = int(row["first_hit_rank"]) if row["first_hit_rank"] else None
        if rank is not None and rank < 1:
            raise ValueError(f"首次命中排名必须为正整数 {model} / {query_id}")
        if (rank == 1) != (row["top1_place_id"] == place):
            raise ValueError(f"首位预测与首次命中排名不一致 {model} / {query_id}")
        outcomes[model][query_id] = rank

    if not outcomes:
        raise ValueError("逐图结果表没有可汇总的数据")

    results = []
    for model, ranks in sorted(outcomes.items()):
        missing = queries.keys() - ranks.keys()
        if missing:
            examples = ", ".join(sorted(missing)[:5])
            raise ValueError(f"{model} 缺少 {len(missing)} 张查询的评测结果，例如 {examples}")
        for split in QUERY_SPLITS:
            group = [ranks[query_id] for query_id, (_, tag) in queries.items() if tag == split]
            hits_1 = sum(rank == 1 for rank in group)
            hits_5 = sum(rank is not None and rank <= 5 for rank in group)
            count = len(group)
            results.append((model, split, count, hits_1, hits_5, hits_1 / count, hits_5 / count))
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("images", type=Path)
    parser.add_argument("evaluation", type=Path)
    args = parser.parse_args()
    try:
        results = summarize(args.images, args.evaluation)
    except (OSError, ValueError) as error:
        parser.exit(2, f"{error}\n")
    writer = csv.writer(sys.stdout)
    writer.writerow(("model", "split", "query_count", "hits_at_1", "hits_at_5", "recall_at_1", "recall_at_5"))
    for model, split, count, hits_1, hits_5, recall_1, recall_5 in results:
        writer.writerow((model, split, count, hits_1, hits_5, f"{recall_1:.6f}", f"{recall_5:.6f}"))


if __name__ == "__main__":
    main()
