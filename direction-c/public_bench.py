"""Prepare pinned archives without modifying B's manifests, then run C's public benchmarks."""
import argparse
import hashlib
from pathlib import Path
from zipfile import ZipFile

from evaluate import B, ROOT, HERE, manifest, evaluate, save
from resnet50 import run

DATA = {
    "SPEDTEST": ("sha256", "83900c358c003c9d2fa107eef40b8239891c50e725935ffcda4effa67c07026e",
                 ["sped-test"], 1214),
    "GardensPointWalking": ("md5", "1284fe9747dd5cb3e6c3358b37ae361f",
                            ["gardens-point/"+s for s in ("view","night","both")], 600),
}


def prepare(name, archive):
    algorithm, expected, groups, count = DATA[name]
    with archive.open("rb") as f:
        if hashlib.file_digest(f,algorithm).hexdigest() != expected:
            raise ValueError(f"Archive checksum mismatch: {archive}")
    images = {}
    for group in groups:
        for split in manifest(group):
            for row in split.values():
                target = (ROOT/row["path"]).resolve()
                target.relative_to((B/name).resolve())
                if images.setdefault(target,row["sha256"]) != row["sha256"]:
                    raise ValueError(target)
    if len(images) != count:
        raise ValueError(f"Expected {count} files")
    with ZipFile(archive) as z:
        for target,digest in images.items():
            member = target.relative_to(B if name=="SPEDTEST" else B/name).as_posix()
            data = z.read(member)
            if hashlib.sha256(data).hexdigest()!=digest:
                raise ValueError(member)
            target.parent.mkdir(parents=True,exist_ok=True)
            if target.exists():
                if target.read_bytes()!=data:
                    raise ValueError(f"Existing image differs: {target}")
            else:
                target.write_bytes(data)
    print(name, count, "verified images", flush=True)


def benchmark(group):
    run(group)
    for model,source in [("resnet50",HERE/"results/resnet50"),("dinov2",B)]:
        out = HERE/"results"/model/group
        scores = evaluate(group,source/group/"candidates.csv",out)
        save(out/"metrics.csv","model,dataset,split,queries,R@1,R@5,R@10",scores)
        print(scores,flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("dataset",choices=DATA)
    parser.add_argument("--archive",type=Path)
    args = parser.parse_args()
    prepare(args.dataset,args.archive or ROOT/".venv"/(args.dataset+".zip"))
    for group in DATA[args.dataset][2]:
        benchmark(group)
