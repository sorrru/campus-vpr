"""Build the 18-place snapshot from the paired photos without editing A's manifest."""
import csv
from itertools import product
from retrieval import DATA, HERE, MANIFEST, Retriever, batch, digest

OUT = HERE / "campus-18"
SPLITS = dict(A="reference", B="query_day", C="query_dusk")


def prepare():
    with MANIFEST.open(encoding="utf-8-sig", newline="") as f:
        original = {r["image_id"]: r for r in csv.DictReader(f)}
    rows = {}
    hashes = set()
    for path in (DATA / "photos/paired").rglob("*.jpg"):
        place, rnd, view = path.stem.split("_")
        if place in {"P04", "P18"}:
            continue
        sha = digest(path)
        if sha in hashes or path.stem in rows:
            raise ValueError(f"Duplicate photo or ID: {path}")
        hashes.add(sha)
        old = original.get(path.stem, {})
        rows[path.stem] = dict(image_id=path.stem, path=path.relative_to(DATA).as_posix(),
                               place_id=place, round=rnd, view=view,
                               captured_at=old.get("captured_at", ""), split=SPLITS[rnd],
                               notes=old.get("notes", ""), sha256=sha)
    expected = {f"P{i:02d}_{rnd}_{view}" for i,rnd,view in
                product(range(1,21), SPLITS, ("front","left","right")) if i not in (4,18)}
    if rows.keys() != expected:
        raise ValueError(sorted(rows.keys() ^ expected))
    OUT.mkdir(exist_ok=True)
    manifest = OUT / "images.csv"
    with manifest.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(next(iter(rows.values()))))
        writer.writeheader()
        writer.writerows(rows[key] for key in sorted(rows))
    return manifest


if __name__ == "__main__":
    manifest = prepare()
    batch(Retriever(manifest=manifest), 10, OUT, manifest)
