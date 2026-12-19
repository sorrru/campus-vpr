"""Recheck local files and run all available campus steps."""
import hashlib
import shutil
import subprocess
import sys
from evaluate import HERE, CAMPUS, B, manifest, valid, GROUPS, evaluate, save

def run(script,*args):
    subprocess.run([sys.executable,str(HERE/script),*args],check=True)

def ready(path):
    return path.exists() and hashlib.sha256(path.read_bytes()).hexdigest().startswith("11ad3fa6")

def main():
    weights = HERE/"resnet50-11ad3fa6.pth"
    if not ready(weights) and ready(HERE/"weights.part"):
        shutil.copyfile(HERE/"weights.part",weights)
    counts = [sum(map(valid,rows.values())) for rows in manifest(CAMPUS)]
    print("Verified references and queries:",counts,flush=True)
    if ready(weights) and all(counts):
        if tuple(counts)==GROUPS[CAMPUS]:
            run("resnet50.py")
        else:
            run("resnet50.py","--smoke")
    else:
        print("Waiting for valid weights and images.")
    summary = []
    for g in GROUPS:
        for model,base in [("dinov2",B),("resnet50",HERE/"results/resnet50")]:
            path = base/g/"candidates.csv"
            if not path.exists():
                continue
            try:
                summary.extend(evaluate(g,path,HERE/"results"/model/g))
            except (ValueError,TypeError,KeyError) as exc:
                print("Excluded invalid file",path,exc)
    save(HERE/"results/summary.csv","model,dataset,split,queries,R@1,R@5,R@10",summary)
    run("visualize.py")

if __name__=="__main__":
    main()
