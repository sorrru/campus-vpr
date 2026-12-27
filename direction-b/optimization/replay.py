"""Live DINOv2 cross-view internal validation. Separate from C's formal benchmark."""
import sys
from time import perf_counter

from PIL import Image
from prepare import OUT, inputs, read, save
from local_match import ROOT, HERE, reference
from rerank import rerank
sys.path.insert(0, str(HERE.parent))
from retrieval import Retriever


def main():
    images, refs, _ = inputs()
    expected = [r for r in read(OUT/"predictions.csv")
                if r["model"]=="dinov2-small" and r["condition"]=="cross"]
    index = {i:reference(p) for i,p in refs.items()}
    engine = Retriever()
    results = []
    for row in expected:
        q = row["query_id"]
        start = perf_counter()
        with Image.open(ROOT/"direction-a"/images[q]["path"]) as image:
            ranked = engine.query(image, k=60, query_id=q)
            filtered = [r for r in ranked if images[r["reference_id"]]["view"]!=images[q]["view"]]
            global_ms = (perf_counter()-start)*1000
            output = rerank(image,filtered,{"threshold":float(row["threshold"])},index=index)
            total_ms = (perf_counter()-start)*1000
        if (len(filtered)!=40 or output["baseline_place"]!=row["E0"] or output["final_place"]!=row["E6"]
                or int(output["triggered"])!=int(row["triggered"])):
            raise ValueError(f"Replay mismatch {q}: {output}")
        results.append(dict(query_id=q,baseline=output["baseline_place"],final=output["final_place"],
                            triggered=int(output["triggered"]),fallback_reason=output["fallback_reason"],
                            global_ms=round(global_ms,3),local_ms=round(output["local_ms"],3),
                            total_ms=round(total_ms,3)))
    if len(results)!=120:
        raise ValueError("Missing queries")
    save("live_cross.csv",results)
    print("Verified",len(results),"live predictions")


if __name__=="__main__":
    main()
