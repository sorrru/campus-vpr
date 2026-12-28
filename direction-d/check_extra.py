"""Evaluate a separate, user-labeled folder with DINOv2's deployment threshold."""
import argparse
from pathlib import Path

from app import infer
from evaluate import Campus, read, save


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('manifest', type=Path, help='CSV: path,place_id,condition. Leave place_id empty for unknown places.')
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    db = Campus()
    records = []
    seen = set()
    for r in read(args.manifest):
        path = (args.manifest.parent/r['path']).resolve()
        label = r['place_id'].strip()
        if path in seen or not path.is_file() or (label and label not in db.places):
            raise ValueError(f'请检查文件、重复条目和地点标签 {path} {label}')
        seen.add(path)
        d = infer(path.read_bytes(), db)
        records.append(dict(path=r['path'], condition=r['condition'], truth=label,
                            top1=d['top1'], cascade=d['cascade'], stage=d['cascade_stage'],
                            level=d['confidence']['level'], gap=d['gap'], threshold=d['threshold'],
                            correct=int(d['cascade']==label) if label else ''))
    if not records or args.out.exists():
        raise ValueError('请确认清单非空并指定新的输出文件')
    args.out.parent.mkdir(parents=True, exist_ok=True)
    save(args.out, records, records[0].keys())
    known = [r for r in records if r['truth']]
    print(f"已知地点命中 {sum(r['correct'] for r in known)}/{len(known)}，未计分 {len(records)-len(known)}")


if __name__ == '__main__':
    main()
