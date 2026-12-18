"""Prepare the fixed SPEDTEST archive and run the campus encoder on its test split."""
import argparse
import csv
import zipfile
from retrieval import HERE, ROOT, Retriever, batch, digest

ARCHIVE = HERE / "SPEDTEST.zip"
ARCHIVE_SHA = "83900c358c003c9d2fa107eef40b8239891c50e725935ffcda4effa67c07026e"
OUT = HERE / "sped-test"
MANIFEST = OUT / "images.csv"


def write_csv(path, rows):
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def prepare():
    if not ARCHIVE.exists() or digest(ARCHIVE) != ARCHIVE_SHA:
        raise ValueError("Download the pinned SPEDTEST.zip described in README.md")
    OUT.mkdir(exist_ok=True)
    rows, truth = [], []
    with zipfile.ZipFile(ARCHIVE) as z:
        for folder, split in [("ref", "reference"), ("query", "query")]:
            names = [f"SPEDTEST/{folder}/{i:07d}.jpg" for i in range(607)]
            if sorted(n for n in z.namelist() if n.startswith(f"SPEDTEST/{folder}/") and n.endswith(".jpg")) != names:
                raise ValueError(f"Unexpected SPEDTEST split: {folder}")
            for i, name in enumerate(names):
                path = HERE / name
                path.parent.mkdir(exist_ok=True, parents=True)
                path.write_bytes(z.read(name))
                place = f"sped_{i:07d}"
                image_id = f"{place}_{folder}"
                rows.append(dict(image_id=image_id, path=path.relative_to(ROOT).as_posix(),
                                 place_id=place, split=split, sha256=digest(path)))
                if split == "query":
                    truth.append(dict(query_id=image_id, true_place_id=place,
                                      positive_reference_id=f"{place}_ref"))
        for name in ("SPEDTEST/ReadMe.txt", "SPEDTEST/ground_truth_new.npy"):
            (HERE / name).write_bytes(z.read(name))
    write_csv(MANIFEST, rows)
    write_csv(OUT / "ground_truth.csv", truth)
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prepare-only", action="store_true")
    args = parser.parse_args()
    rows = prepare()
    if not args.prepare_only:
        engine = Retriever(rows=rows, cache_path=HERE / "sped-reference.npz")
        batch(engine, 10, OUT, MANIFEST)
