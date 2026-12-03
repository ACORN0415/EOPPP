#!/usr/bin/env python3
"""
frontend_compare.py — 같은 C 파일을 세 프런트엔드로 내려 같은 2.0 백엔드·시뮬레이터로 검증하고 비교한다.

  gcc    GCC GIMPLE SSA (gcc-python-plugin, main.py, EOPPP_V2=force)   — 현재 경로
  llvm   clang-14 LLVM IR + mem2reg  (gcc_eoppp/frontends/llvm_ir.py)
  ast    clang-14 AST JSON           (gcc_eoppp/frontends/clang_ast.py)

판정은 v2_difftest.py 와 같다: 함수마다 반환값·전역 배열을 네이티브 gcc -O0 실행과 비교
(시뮬레이터와 IR 인터프리터 둘 다).

Usage:
  python3 frontend_compare.py [C 파일 ...] [--rtpg DIR] [--limit N] [--frontends gcc,llvm,ast]
                              [--json OUT.json] [--jobs J]
"""

import argparse
import glob
import json
import os
import sys
import tempfile
import time
from concurrent.futures import ProcessPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))
sys.path.insert(0, os.path.join(ROOT, "gcc_eoppp"))
sys.path.insert(0, HERE)
import v2_difftest as dt                  # noqa: E402
from v2.sim import run_dir                # noqa: E402
from frontends import get as get_frontend  # noqa: E402
from frontends.pipeline import compile_with  # noqa: E402


def compile_one(fe, src, out):
    """→ (irs | None, fails, 프런트엔드+백엔드 시간 ms)"""
    t0 = time.perf_counter()
    if fe == "gcc":
        irs, fails = dt.compile_v2(src, out)
    else:
        r = compile_with(get_frontend(fe), src, out)
        irs, fails = (r["functions"], []) if r["ok"] else (None, r["fails"])
    return irs, fails, 1000.0 * (time.perf_counter() - t0)


def check(fe, src, work):
    out = os.path.join(work, fe)
    try:
        irs, fails, ms = compile_one(fe, src, out)
    except Exception as e:
        return {"status": "error", "detail": [f"compile {type(e).__name__}: {e}"[:300]]}
    if irs is None:
        return {"status": "rejected", "detail": fails[:2], "ms": ms}
    try:
        m, sym, status, res = run_dir(out)
        if status == "stack_overflow":
            return {"status": "resource_limit", "detail": ["runtime stack_overflow"], "ms": ms}
        ref = dt.native(src, irs, os.path.join(work, fe))
        itp = dt.interp(irs)
    except Exception as e:
        return {"status": "error", "detail": [f"run {type(e).__name__}: {e}"[:300]], "ms": ms}
    problems = []
    if status != "halt":
        problems.append(f"sim status {status}")
    for ir in irs:
        n = ir["name"]
        for stage, got in (("ir", itp.get(n)), ("sim", res.get(n))):
            if got is None:
                problems.append(f"{n}: {stage} did not reach exit")
                continue
            if got["return"] != ref[n]["return"]:
                problems.append(f"{n}: {stage} return {got['return']} != native {ref[n]['return']}")
            for a, vals in ref[n]["arrays"].items():
                g = got["arrays"].get(a)
                if g is None and stage == "sim" and dt.sym_array_dir(sym, n, a) == "in":
                    continue
                if list(g or [])[:len(vals)] != vals:
                    problems.append(f"{n}: {stage} array {a} differs")
    funcs = sym["functions"]
    return {"status": "mismatch" if problems else "match", "detail": problems[:3], "ms": ms,
            "functions": len(funcs), "rows": sym["n_rows"], "cycles": m.cycles,
            "cores": max(f["cores_used"] for f in funcs)}


def check_file(args):
    src, fes = args
    src = os.path.abspath(src)
    with tempfile.TemporaryDirectory() as work:
        return {"src": src, **{fe: check(fe, src, work) for fe in fes}}


def reason(r):
    d = r["detail"][0] if r.get("detail") else "?"
    d = d.split("FAIL", 1)[-1].strip()
    d = d.split(": ", 1)[-1] if ": " in d else d
    return d.split(": '")[0][:70]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="*")
    ap.add_argument("--rtpg")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--frontends", default="gcc,llvm,ast")
    ap.add_argument("--json")
    ap.add_argument("--jobs", type=int, default=os.cpu_count() or 4)
    ap.add_argument("--quiet", action="store_true")
    a = ap.parse_args()
    fes = a.frontends.split(",")
    files = list(a.files) or ([] if a.rtpg else dt.DEFAULT)
    if a.rtpg:
        files += sorted(glob.glob(os.path.join(a.rtpg, "*.c")))
    if a.limit:
        files = files[:a.limit]
    results = []
    with ProcessPoolExecutor(a.jobs) as ex:
        for r in ex.map(check_file, [(f, fes) for f in files], chunksize=4):
            results.append(r)
            if not a.quiet or any(r[fe]["status"] in ("mismatch", "error") for fe in fes):
                print(os.path.basename(r["src"]) + "  " + "  ".join(
                    f"{fe}={r[fe]['status']}" + (f"(rows {r[fe]['rows']}, cyc {r[fe]['cycles']}, "
                                                 f"cores {r[fe]['cores']})"
                                                 if r[fe]["status"] == "match" else "")
                    for fe in fes))
                for fe in fes:
                    if r[fe]["status"] in ("mismatch", "error") or (not a.quiet and r[fe]["status"] == "rejected"):
                        print(f"    {fe}: {r[fe]['detail'][:2]}")
    print(f"\nfiles: {len(results)}")
    for fe in fes:
        cnt, rs = {}, {}
        for r in results:
            s = r[fe]["status"]
            cnt[s] = cnt.get(s, 0) + 1
            if s == "rejected":
                k = reason(r[fe])
                rs[k] = rs.get(k, 0) + 1
        ms = sorted(r[fe]["ms"] for r in results if "ms" in r[fe])
        print(f"[{fe}] {cnt}  compile ms median {ms[len(ms) // 2]:.0f}" if ms else f"[{fe}] {cnt}")
        for k, v in sorted(rs.items(), key=lambda kv: -kv[1])[:8]:
            print(f"      {v:6d}  {k}")
    # 모든 프런트엔드가 일치한 파일끼리 코드 품질 비교
    both = [r for r in results if all(r[fe]["status"] == "match" for fe in fes)]
    if both and len(fes) > 1:
        print(f"\ncommon matches: {len(both)}")
        for key in ("rows", "cycles", "cores"):
            tot = {fe: sum(r[fe][key] for r in both) for fe in fes}
            print(f"  {key:7s} " + "  ".join(f"{fe}={tot[fe]}" for fe in fes))
    # 수락 집합 차이
    if len(fes) > 1:
        for fe in fes:
            only = [r for r in results if r[fe]["status"] == "match"
                    and any(r[o]["status"] != "match" for o in fes if o != fe)]
            print(f"  matched by {fe} but not by every other: {len(only)}")
    if a.json:
        with open(a.json, "w") as f:
            json.dump(results, f)
    bad = sum(1 for r in results for fe in fes if r[fe]["status"] in ("mismatch", "error"))
    return int(bool(bad))


if __name__ == "__main__":
    sys.exit(main())
