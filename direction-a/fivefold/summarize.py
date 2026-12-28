"""Summarize the paired E0/E4/E6 decisions after checking the five folds."""
import csv
from build import HERE, RESULTS, read, build, audit


def main():
    queries = build()
    audit(queries)
    rows = read(RESULTS / "predictions.csv")
    output = []
    for model, condition in sorted({(r["model"], r["condition"]) for r in rows}):
        group = [r for r in rows if (r["model"], r["condition"]) == (model, condition)]
        for split in ("query_day", "query_dusk", "all"):
            data = [r for r in group if split == "all" or r["split"] == split]
            for method in ("E0", "E4", "E6"):
                baseline = {r["query_id"] for r in data if r["E0"] == r["truth"]}
                correct = {r["query_id"] for r in data if r[method] == r["truth"]}
                calls = {"E0": 0, "E4": len(data), "E6": sum(int(r["triggered"]) for r in data)}
                output.append(dict(model=model, condition=condition, split=split, method=method,
                                   queries=len(data), hits=len(correct), recall_at_1=len(correct)/len(data),
                                   reviewed=calls[method], corrected=len(correct-baseline),
                                   introduced=len(baseline-correct),
                                   corrected_ids="|".join(sorted(correct-baseline)),
                                   introduced_ids="|".join(sorted(baseline-correct))))
    with (HERE / "by_period.csv").open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=output[0].keys(), lineterminator="\n")
        writer.writeheader()
        writer.writerows(output)


if __name__ == "__main__":
    main()
