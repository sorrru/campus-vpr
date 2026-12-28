"""Build the place-grouped validation manifest and audit B's frozen E6 split."""
import argparse
import csv
import hashlib
import json
import math
from pathlib import Path

HERE = Path(__file__).resolve().parent
MANIFEST = HERE.parent / "images.csv"
RESULTS = HERE.parents[1] / "direction-b/optimization/results"
VIEWS = ("front", "left", "right")
SPLITS = {"A": "reference", "B": "query_day", "C": "query_dusk"}


def read(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def require(ok, message):
    if not ok:
        raise ValueError(message)


def build():
    images = read(MANIFEST)
    expected = {(f"P{i:02}", r, v) for i in range(1, 21) for r in SPLITS for v in VIEWS}
    require(len(images) == len({x["path"] for x in images}) == 180, "Expected 180 paths")
    queries = {}
    for x in images:
        p, r, v = x["place_id"], x["round"], x["view"]
        q = x["image_id"]
        require((p, r, v) in expected, q)
        expected.remove((p, r, v))
        require(q == f"{p}_{r}_{v}" and x["split"] == SPLITS[r], q)
        require((MANIFEST.parent / x["path"]).is_file(), x["path"])
        if r != "A":
            queries[q] = dict(query_id=q, place_id=p, split=x["split"], view=v,
                              fold=int(p[1:]) % 5, path=x["path"])
    return queries


def audit(queries):
    cfg = json.loads((RESULTS / "config.json").read_text())
    # Git checkouts may use LF or CRLF. Accept only those two encodings of the same rows.
    lf = MANIFEST.read_bytes().replace(b"\r\n", b"\n")
    hashes = {hashlib.sha256(b).hexdigest() for b in (lf, lf.replace(b"\n", b"\r\n"))}
    require(cfg["manifest_sha256"] in hashes,
            "B used a different manifest")
    require(cfg["method"] == "linear" and cfg["percentile"] == 20, "Threshold protocol")
    groups = {m + "/" + c: {} for m in ("dinov2-small", "resnet50-v2") for c in ("full", "cross")}
    for row in read(RESULTS / "predictions.csv"):
        key = row["model"] + "/" + row["condition"]
        q = row["query_id"]
        x = queries[q]
        require(q not in groups[key] and (row["truth"], row["split"], int(row["fold"])) ==
                (x["place_id"], x["split"], x["fold"]), key + " " + q)
        groups[key][q] = row
    for key, rows in groups.items():
        require(rows.keys() == queries.keys(), key)
        for fold in range(5):
            dev = sorted(float(rows[q]["gap"]) for q, x in queries.items() if x["fold"] != fold)
            # Linear percentile: (96 - 1) * 0.20 = 19 exactly (zero-based).
            require(len(dev) == 96 and all(map(math.isfinite, dev)), key)
            tau = dev[19]
            require(math.isclose(tau, cfg["folds"][key][str(fold)], abs_tol=1e-12), key)
            for q, x in queries.items():
                if x["fold"] == fold:
                    row = rows[q]
                    require(math.isclose(float(row["threshold"]), tau, abs_tol=1e-12)
                            and int(row["triggered"]) == (float(row["gap"]) <= tau), key + " " + q)
    print("B audit passed: 480 rows, 20 thresholds, 480 trigger decisions")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--audit-b", action="store_true")
    args = parser.parse_args()
    queries = build()
    if args.audit_b:
        audit(queries)
    for i in range(5):
        held = [x for x in queries.values() if x["fold"] == i]
        print(i, sorted({x["place_id"] for x in held}), len(held), "validation")
    with (HERE / "query_folds.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=next(iter(queries.values())).keys(), lineterminator="\n")
        w.writeheader()
        w.writerows(queries.values())


if __name__ == "__main__":
    main()
