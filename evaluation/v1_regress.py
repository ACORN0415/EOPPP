#!/usr/bin/env python3
"""v1_regress.py — v1 컴파일러(prechecker + main.py)를 전 스위트에 돌려 판정·사유·MIF 해시를 기록/비교.

  python3 v1_regress.py snap OUT.json [--suites boundary,rtpg,csmith,bench] [--jobs N]
  python3 v1_regress.py diff BEFORE.json AFTER.json
"""
import argparse, glob, hashlib, json, os, re, shutil, subprocess, sys, tempfile
from multiprocessing import Pool

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "gcc_eoppp"))
from prechecker import precheck  # noqa: E402

PLUGIN = os.path.join(ROOT, "gcc-python-plugin", "python.so")
SCRIPT = os.path.join(ROOT, "main.py")
SUITES = {
    "boundary": ("eval_programs/boundary/*.c", []),
    "rtpg": ("rtpg_eval/programs/*.c", []),
    "csmith": ("csmith_eval/programs/*.c", ["-I/usr/include/csmith"]),
    "bench": ("../gcc_eoppp/*.c", []),
    "diff": ("diff_suite/*.c", []),
    "holdout": ("holdout_suite/*.c", []),
    "cex": ("counterexamples/*.c", []),
}


def sha(p):
    return hashlib.sha1(open(p, "rb").read()).hexdigest()[:16] if os.path.exists(p) else None


def run_one(job):
    suite, path, extra = job
    key = f"{suite}/{os.path.basename(path)}"
    ok, msgs = precheck(path)
    if not ok:
        return key, {"verdict": "REJECT", "stage": "pre", "reasons": msgs, "z": None, "y": None}
    out = tempfile.mkdtemp(prefix="v1r_")
    env = dict(os.environ, EOPPP_OUT_DIR=out, PYTHONIOENCODING="utf-8")
    try:
        r = subprocess.run(["gcc", f"-fplugin={PLUGIN}", f"-fplugin-arg-python-script={SCRIPT}",
                            "-O0", "-w", "-c", *extra, path, "-o", "/dev/null"],
                           env=env, capture_output=True, text=True, timeout=600)
        rc, err = r.returncode, r.stderr
    except subprocess.TimeoutExpired:
        rc, err = -9, "timeout"
    clog = open(os.path.join(out, "checker.log"), encoding="utf-8").read() \
        if os.path.exists(os.path.join(out, "checker.log")) else ""
    reasons = [l.strip()[2:] for l in clog.splitlines() if l.strip().startswith("- ")]
    z, y = sha(os.path.join(out, "total_program_z.mif")), sha(os.path.join(out, "total_program_y.mif"))
    shutil.rmtree(out, ignore_errors=True)
    if z:
        v, stage = "PASS", ""
    elif reasons:
        v = "REJECT"
        stage = "gen" if all(x.startswith("Generation failed") for x in reasons) else "checker"
    else:
        v, stage = "ERROR", "crash"
        reasons = [f"rc={rc}"] + err.strip().splitlines()[-3:]
    return key, {"verdict": v, "stage": stage, "reasons": reasons, "z": z, "y": y}


def snap(a):
    jobs = []
    for s in a.suites.split(","):
        pat, extra = SUITES[s]
        jobs += [(s, p, extra) for p in sorted(glob.glob(os.path.join(HERE, pat)))]
    with Pool(a.jobs) as pool:
        res = dict(pool.imap_unordered(run_one, jobs, chunksize=8))
    json.dump(res, open(a.out, "w"), indent=0, sort_keys=True)
    from collections import Counter
    print(Counter((k.split("/")[0], v["verdict"]) for k, v in res.items()))


def diff(a):
    b, c = json.load(open(a.before)), json.load(open(a.after))
    from collections import Counter
    trans = Counter()
    mif_changed = []
    for k in sorted(set(b) | set(c)):
        x, y = b.get(k), c.get(k)
        if not x or not y:
            continue
        trans[(k.split("/")[0], x["verdict"], y["verdict"])] += 1
        if x["verdict"] == y["verdict"] == "PASS" and (x["z"], x["y"]) != (y["z"], y["y"]):
            mif_changed.append(k)
    for t, n in sorted(trans.items()):
        print(*t, n)
    print("PASS->PASS with MIF change:", len(mif_changed), mif_changed[:20])
    for k in sorted(set(b) & set(c)):
        if b[k]["verdict"] != c[k]["verdict"]:
            print(f"  {k}: {b[k]['verdict']} -> {c[k]['verdict']}  {c[k]['reasons'][:2] or b[k]['reasons'][:2]}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    p = sp.add_parser("snap"); p.add_argument("out"); p.add_argument("--suites", default="boundary,rtpg,csmith,bench")
    p.add_argument("--jobs", type=int, default=10)
    p = sp.add_parser("diff"); p.add_argument("before"); p.add_argument("after")
    a = ap.parse_args()
    snap(a) if a.cmd == "snap" else diff(a)
