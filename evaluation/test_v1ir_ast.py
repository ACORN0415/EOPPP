#!/usr/bin/env python3
"""
test_v1ir_ast.py — Clang AST 백엔드(gcc_eoppp/v1ir/ast_check.py) 단독 검증.

  python3 evaluation/test_v1ir_ast.py --suite boundary|rtpg|csmith [--limit N] [--jobs 12]

결과: /tmp/claude-v1/ast_<suite>.json  (파일별 {file, result, verdict, checker_verdict, ms})
"""
import argparse
import csv
import glob
import json
import os
import re
import statistics
import sys
import time
from collections import Counter
from multiprocessing import Pool

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "gcc_eoppp", "v1ir"))
import ast_check  # noqa: E402
from spec import TAG_CATEGORIES, categories, verdict  # noqa: E402

SUITES = {
    "boundary": ("eval_programs/boundary", "*.c", []),
    "rtpg": ("rtpg_eval/programs", "rtpg_*.c", []),
    "csmith": ("csmith_eval/programs", "*.c", ["-I/usr/include/csmith"]),
}
UNSAFE_RE = re.compile(r" / \(| % \(| & | \| | \^ ")


def run_one(args):
    path, extra = args
    t = time.perf_counter()
    try:
        r = ast_check.check(path, extra)
    except Exception as e:                                  # 검사기 자체 오류도 error 로 기록
        r = {"targets": [], "functions": {}, "file_aux": [], "error": "crash: %r" % e}
    ms = (time.perf_counter() - t) * 1000
    return {"file": os.path.basename(path), "result": r, "verdict": verdict(r),
            "checker_verdict": verdict(r, use_structural=False), "ms": round(ms, 1)}


def construct_present(tag, src):
    if tag == "has_unsafe_op":
        m = re.search(r"int test_func\(void\)\s*\{(.*?)\n\}", src, re.S)
        return bool(m and UNSAFE_RE.search(m.group(1)))
    return True


def report(suite, d, rows):
    by = {r["file"]: r for r in rows}
    errs = [r for r in rows if r["result"].get("error")]
    print("files %d, errors %d, median %.1f ms" % (len(rows), len(errs), statistics.median(r["ms"] for r in rows)))
    for r in errs[:5]:
        print("  error", r["file"], r["result"]["error"][:150])
    if suite == "csmith":
        passed = [r["file"] for r in rows if r["verdict"] == "pass"]
        print("false acceptance (pass): %d  %s" % (len(passed), passed[:10]))
        c = Counter(k for r in rows if not r["result"].get("error") for k in categories(r["result"]))
        print("categories:", dict(c.most_common()))
        return
    man = "manifest.csv" if suite == "boundary" else "manifest_v1.csv"
    with open(os.path.join(d, man)) as f:
        manifest = [m for m in csv.DictReader(f) if m["filename"] in by]
    full = Counter((m["expected"], by[m["filename"]]["verdict"]) for m in manifest)
    ok = full[("pass", "pass")] + full[("reject", "reject")]
    print("full verdict: %d/%d  %s" % (ok, len(manifest), dict(full)))
    miss = Counter()
    for m in manifest:
        r = by[m["filename"]]
        if r["verdict"] != m["expected"]:
            key = (m["expected"], r["verdict"], m.get("v1_reason", m.get("description", "")),
                   ",".join(sorted(categories(r["result"]))),
                   ",".join(sorted(s for t in r["result"]["targets"] for s in r["result"]["functions"][t]["structural"])))
            if miss[key] == 0:
                print("  miss", m["filename"], key)
            miss[key] += 1
    for k, v in miss.most_common():
        print("  %5d  %s" % (v, k))
    if suite != "rtpg":
        return
    chk = Counter(("reject" if m["v1_reason"] == "unsupported feature tag" else "pass",
                   by[m["filename"]]["checker_verdict"]) for m in manifest)
    ok = chk[("pass", "pass")] + chk[("reject", "reject")]
    print("checker-stage verdict: %d/%d  %s" % (ok, len(manifest), dict(chk)))
    print("per-tag recall (construct present, tag categories ∩ detected ≠ ∅):")
    for tag, cats in TAG_CATEGORIES.items():
        hit = tot = 0
        for m in manifest:
            if tag not in m["features"].split("+"):
                continue
            with open(os.path.join(d, m["filename"])) as f:
                if not construct_present(tag, f.read()):
                    continue
            tot += 1
            hit += bool(cats & categories(by[m["filename"]]["result"]))
        print("  %-16s %5d/%-5d %s" % (tag, hit, tot, "%.4f" % (hit / tot) if tot else "-"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--suite", choices=SUITES, required=True)
    ap.add_argument("--limit", type=int)
    ap.add_argument("--jobs", type=int, default=12)
    a = ap.parse_args()
    sub, pat, extra = SUITES[a.suite]
    d = os.path.join(HERE, sub)
    files = sorted(glob.glob(os.path.join(d, pat)))[:a.limit]
    with Pool(a.jobs) as pool:
        rows = pool.map(run_one, [(f, extra) for f in files], chunksize=8)
    os.makedirs("/tmp/claude-v1", exist_ok=True)
    out = "/tmp/claude-v1/ast_%s.json" % a.suite
    with open(out, "w") as f:
        json.dump(rows, f)
    report(a.suite, d, rows)
    print("written", out)


if __name__ == "__main__":
    main()
