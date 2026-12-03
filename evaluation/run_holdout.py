"""hold-out 평가: v1ir_compare.run_one 재사용. usage: python3 run_holdout.py OUT.json [irs]"""
import csv, glob, json, sys, os
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import v1ir_compare as V
irs = (sys.argv[2] if len(sys.argv) > 2 else "gimple,llvm,ast").split(",")
D = os.path.join(os.path.dirname(os.path.abspath(__file__)), "holdout_suite")
files = sorted(glob.glob(D + "/*.c"))
man = {r["filename"]: r["op"] for r in csv.DictReader(open(D + "/manifest.csv"))}
ref = {r["filename"]: r for r in csv.DictReader(open(D + "/v1_reference.csv"))}
SEEN = set(__import__("mutate_suite").OPS)
with ProcessPoolExecutor(10) as ex:
    res = list(ex.map(V.run_one, [(f, irs, []) for f in files], chunksize=8))
json.dump(res, open(sys.argv[1], "w"))
print("constant reject", sum(r["v1"] == "reject" for r in ref.values()), "/", len(ref))
for grp in ("seen-op", "new-op", "all"):
    sel = [r for r in res if grp == "all" or (man[r["file"]] in SEEN) == (grp == "seen-op")]
    print(grp, len(sel), {ir: sum(r[ir]["full"] != ref[r["file"]]["v1"] for r in sel) for ir in irs})
print(f"{'op':18s}" + "".join(f"{ir:>8s}" for ir in irs) + "     n  v1pass")
for op in sorted(set(man.values())):
    sel = [r for r in res if man[r["file"]] == op]
    print(f"{op:18s}" + "".join(f"{sum(r[ir]['full'] != ref[r['file']]['v1'] for r in sel):8d}" for ir in irs)
          + f"  {len(sel):4d}  {sum(ref[r['file']]['v1'] == 'pass' for r in sel):4d}" + ("" if op in SEEN else "  NEW"))
