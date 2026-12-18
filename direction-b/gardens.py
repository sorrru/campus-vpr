"""Prepare three Gardens Point Walking test pairs and retrieve with DINOv2."""
import argparse
import hashlib
from zipfile import ZipFile
from gardens_check import OUT, PAIRS, verify, write
from retrieval import HERE, ROOT, Retriever, batch, digest

ARCHIVE = HERE / "GardensPointWalking.zip"
MD5 = "1284fe9747dd5cb3e6c3358b37ae361f"


def prepare():
    with ARCHIVE.open("rb") as f:
        if hashlib.file_digest(f, "md5").hexdigest() != MD5:
            raise ValueError("Archive differs from Zenodo v1")
    routes = {}
    with ZipFile(ARCHIVE) as z:
        for route in ("day_left", "day_right", "night_right"):
            rows = []
            folder = HERE / "GardensPointWalking" / route
            folder.mkdir(parents=True, exist_ok=True)
            for frame in range(200):
                path = folder / f"Image{frame:03d}.jpg"
                path.write_bytes(z.read(f"{route}/{path.name}"))
                rows.append(dict(image_id=f"gp_{route}_{frame:03d}",
                                 path=path.relative_to(ROOT).as_posix(),
                                 place_id=f"gp_{frame:03d}", route=route,
                                 frame=frame, sha256=digest(path)))
            routes[route] = rows
    for name, (ref, query) in PAIRS.items():
        folder = OUT / name
        folder.mkdir(parents=True, exist_ok=True)
        rows = [dict(r, split="reference") for r in routes[ref]]
        rows.extend(dict(r, split="query") for r in routes[query])
        write(folder / "images.csv", rows)
        write(folder / "ground_truth.csv", [
            dict(query_id=q["image_id"], true_place_id=q["place_id"],
                 positive_reference_id=r["image_id"])
            for r, q in zip(routes[ref], routes[query], strict=True)])
        yield name, rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prepare-only", action="store_true")
    args = parser.parse_args()
    splits = dict(prepare())
    if not args.prepare_only:
        for name, rows in splits.items():
            cache = HERE / f"gp-{PAIRS[name][0]}.npz"
            engine = Retriever(rows=rows, cache_path=cache)
            batch(engine, 10, OUT / name, OUT / name / "images.csv")
        write(OUT / "summary.csv", [row for name in PAIRS for row in verify(name)])
