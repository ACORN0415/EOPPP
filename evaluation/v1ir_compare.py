#!/usr/bin/env python3
"""
v1ir_compare.py — v1.0 수용 판정을 세 IR (GCC GIMPLE / LLVM IR / Clang AST)에서 같은 명세(gcc_eoppp/v1ir/spec.py)로
계산해 라벨과 비교한다.

  gimple  기존 v1.0 체커·생성기 그대로 (gcc_eoppp/v1ir/gimple_probe.py, GCC 플러그인)
  llvm    gcc_eoppp/v1ir/llvm_check.py   (clang-14 -O0 -g)
  ast     gcc_eoppp/v1ir/ast_check.py    (clang-14 -ast-dump=json)

지표
  전체 정확도         full verdict vs 라벨 (boundary: manifest expected, rtpg: manifest_v1 expected,
                      csmith: 전부 reject)
  체커 단계 정확도    structural 제외 판정 vs (rtpg: v1_reason == 'unsupported feature tag')
  IR-only 정확도      aux/file_aux(소스 텍스트·debug info) 없이
  태그별 검출률       RTPG 미지원 태그마다 그 태그의 범주를 '맞는 이유'로 찾았는가 (IR-only / 보조 포함)

Usage:
  python3 v1ir_compare.py --suite boundary|rtpg|csmith [--limit N] [--irs gimple,llvm,ast] [--json OUT]
"""

import argparse
import csv
import glob
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))
sys.path.insert(0, os.path.join(ROOT, "gcc_eoppp"))
sys.path.insert(0, os.path.join(ROOT, "gcc_eoppp", "v1ir"))
import spec                                   # noqa: E402

PLUGIN = os.path.join(ROOT, "gcc-python-plugin", "python.so")
PROBE = os.path.join(ROOT, "gcc_eoppp", "v1ir", "gimple_probe.py")
SUITES = {
    "boundary": {"glob": "eval_programs/boundary/*.c", "extra": []},
    "rtpg": {"glob": "rtpg_eval/programs/rtpg_*.c", "extra": []},
    "csmith": {"glob": "csmith_eval/programs/*.c", "extra": ["-I/usr/include/csmith"]},
    # 차분 집합: 수용 프로그램에 변형 하나 (mutate_suite.py). 참조 = 실제 v1 컴파일러(main.py) 판정
    "diff": {"glob": "diff_suite/*.c", "extra": []},
    # 리뷰어 반례 모음 (참조 = 실제 v1 판정, counterexamples/v1_reference.csv)
    "cex": {"glob": "counterexamples/*.c", "extra": []},
}


def gimple_check(src, extra=()):
    with tempfile.TemporaryDirectory() as w:
        out = os.path.join(w, "probe.json")
        env = dict(os.environ, EOPPP_PROBE_OUT=out, EOPPP_PROBE_SRC=src, PYTHONIOENCODING="utf-8",
                   PYTHONPATH=os.path.join(ROOT, "gcc_eoppp"))
        r = subprocess.run(["gcc", f"-fplugin={PLUGIN}", f"-fplugin-arg-python-script={PROBE}", "-O0", "-w",
                            *extra, src, "-c", "-o", "/dev/null"], env=env, capture_output=True, text=True,
                           timeout=120)
        if not os.path.exists(out):
            err = (r.stderr.strip().splitlines() or ["no output"])[-1]
            return {"targets": [], "functions": {}, "file_aux": [], "error": err[:300]}
        with open(out) as f:
            return json.load(f)


def get_checker(name):
    if name == "gimple":
        return gimple_check
    if name == "llvm":
        import llvm_check
        return llvm_check.check
    if name == "ast":
        import ast_check
        return ast_check.check
    raise ValueError(name)


def run_one(job):
    src, irs, extra = job
    out = {"file": os.path.basename(src)}
    for ir in irs:
        t0 = time.perf_counter()
        try:
            res = get_checker(ir)(src, extra)
        except Exception as e:
            res = {"targets": [], "functions": {}, "file_aux": [], "error": f"crash {type(e).__name__}: {e}"[:300]}
        ms = 1000.0 * (time.perf_counter() - t0)
        out[ir] = {"ms": ms, "error": res.get("error"),
                   "full": spec.verdict(res), "checker": spec.verdict(res, use_structural=False),
                   "ir_only": spec.verdict(res, use_aux=False, use_structural=False),
                   "ir_only_full": spec.verdict(res, use_aux=False),
                   "cats_ir": sorted(spec.categories(res, use_aux=False)),
                   "cats_all": sorted(spec.categories(res)),
                   "structural": sorted({s for f in res.get("functions", {}).values() for s in f["structural"]})}
    return out


def labels(suite):
    if suite == "boundary":
        rows = csv.DictReader(open(os.path.join(HERE, "eval_programs/boundary/manifest.csv")))
        return {r["filename"]: {"full": r["expected"], "checker": None, "features": []} for r in rows}
    if suite == "rtpg":
        rows = csv.DictReader(open(os.path.join(HERE, "rtpg_eval/programs/manifest_v1.csv")))
        return {r["filename"]: {"full": r["expected"],
                                "checker": "reject" if r["v1_reason"] == "unsupported feature tag" else "pass",
                                "features": r["features"].split("+")} for r in rows}
    if suite == "cex":
        rows = csv.DictReader(open(os.path.join(HERE, "counterexamples/v1_reference.csv")))
        return {r["filename"]: {"full": "reject" if r["v1"] == "error" else r["v1"], "checker": None,
                                "stage": r["stage"], "op": r["filename"][:-2], "seed": "", "features": []}
                for r in rows}
    if suite == "diff":
        man = {r["filename"]: r for r in csv.DictReader(open(os.path.join(HERE, "diff_suite/manifest.csv")))}
        rows = csv.DictReader(open(os.path.join(HERE, "diff_suite/v1_reference.csv")))
        return {r["filename"]: {"full": r["v1"], "checker": None if r["stage"] == "gen" else r["v1"],
                                "stage": r["stage"], "op": man[r["filename"]]["op"],
                                "seed": man[r["filename"]]["seed"], "features": []} for r in rows}
    return None


UNSAFE_RE = re.compile(r"\b\w+ = \w+ [/%&|^] ")


def tag_present(tag, src_text):
    """태그 코드가 실제로 소스에 있는가 (has_unsafe_op 는 코드 없이 태그만 붙는 경우가 있다)."""
    if tag == "has_unsafe_op":
        return bool(UNSAFE_RE.search(src_text))
    return True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--suite", required=True, choices=SUITES)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--irs", default="gimple,llvm,ast")
    ap.add_argument("--jobs", type=int, default=os.cpu_count() or 4)
    ap.add_argument("--json")
    a = ap.parse_args()
    irs = a.irs.split(",")
    files = sorted(glob.glob(os.path.join(HERE, SUITES[a.suite]["glob"])))
    if a.limit:
        files = files[:a.limit]
    with ProcessPoolExecutor(a.jobs) as ex:
        results = list(ex.map(run_one, [(f, irs, SUITES[a.suite]["extra"]) for f in files], chunksize=8))
    lab = labels(a.suite)
    print(f"suite {a.suite}: {len(results)} files")
    full_exp = [("reject" if a.suite == "csmith" else lab[r["file"]]["full"]) for r in results]
    print(f"[baseline] constant 'reject': {sum(e == 'reject' for e in full_exp)}/{len(full_exp)}"
          f"   constant 'pass': {sum(e == 'pass' for e in full_exp)}/{len(full_exp)}")
    for ir in irs:
        rs = [r[ir] for r in results]
        errs = sum(1 for x in rs if x["error"])
        ms = sorted(x["ms"] for x in rs)
        line = f"[{ir:6s}] errors {errs}  median {ms[len(ms) // 2]:.0f} ms"
        for key, name in (("full", "full"), ("checker", "checker-stage"), ("ir_only", "IR-only checker"),
                          ("ir_only_full", "IR-only full")):
            if a.suite == "csmith":
                exp = {r["file"]: "reject" for r in results}
            elif key in ("full", "ir_only_full"):
                exp = {f: v["full"] for f, v in lab.items()}
            else:
                exp = {f: v["checker"] for f, v in lab.items() if v["checker"]}
            pairs = [(exp[r["file"]], r[ir][key]) for r in results if exp.get(r["file"])]
            if not pairs:
                continue
            ok = sum(e == g for e, g in pairs)
            fa = sum(e == "reject" and g == "pass" for e, g in pairs)
            fr = sum(e == "pass" and g == "reject" for e, g in pairs)
            line += f"\n    {name:16s} {ok}/{len(pairs)}  FA {fa}  FR {fr}"
        print(line)
    if a.suite == "rtpg":
        print("\nper-tag detection ('right reason'): IR-only / with aux")
        texts = {r["file"]: open(os.path.join(HERE, "rtpg_eval/programs", r["file"])).read() for r in results}
        print(f"  {'tag':18s}" + "".join(f"{ir:>20s}" for ir in irs) + "      n")
        for tag, cats in spec.TAG_CATEGORIES.items():
            sel = [r for r in results if tag in lab[r["file"]]["features"] and tag_present(tag, texts[r["file"]])]
            cells = []
            for ir in irs:
                a1 = sum(1 for r in sel if cats & set(r[ir]["cats_ir"]))
                a2 = sum(1 for r in sel if cats & set(r[ir]["cats_all"]))
                cells.append(f"{100 * a1 / max(1, len(sel)):7.1f}% / {100 * a2 / max(1, len(sel)):5.1f}%")
            print(f"  {tag:18s}" + "".join(f"{c:>20s}" for c in cells) + f"  {len(sel):5d}")
        # 잘못된 범주 (태그에 없는데 검출) — 오탐 이유
        print("\nspurious categories (detected, but no tag implies it), files:")
        implied = defaultdict(set)
        for tag, cats in spec.TAG_CATEGORIES.items():
            for c in cats:
                implied[c].add(tag)
        implied["undefined_call"] |= {"has_malloc"}
        implied["pointer"] |= {"has_malloc"}
        implied["global_write"] |= set()
        for ir in irs:
            sp = Counter()
            for r in results:
                feats = set(lab[r["file"]]["features"])
                for c in r[ir]["cats_all"]:
                    if not (implied.get(c, set()) & feats):
                        sp[c] += 1
            print(f"  [{ir}] " + ", ".join(f"{c} {n}" for c, n in sp.most_common()))
    if a.suite == "cex":
        print("\nfiles where an IR disagrees with v1:")
        for r in results:
            bad = [ir for ir in irs if r[ir]["full"] != lab[r["file"]]["full"]]
            if bad:
                print(f"  {r['file']:28s} v1={lab[r['file']]['full']:6s} " +
                      " ".join(f"{ir}={r[ir]['full']}" for ir in irs))
    if a.suite == "diff":
        print("\nper-mutation disagreement with v1 (full verdict; n = programs):")
        ops = sorted({lab[r["file"]]["op"] for r in results})
        print(f"  {'op':18s}" + "".join(f"{ir:>8s}" for ir in irs) + "      n   v1 pass")
        tot = Counter()
        for op in ops:
            sel = [r for r in results if lab[r["file"]]["op"] == op]
            cells = []
            for ir in irs:
                d = sum(1 for r in sel if r[ir]["full"] != lab[r["file"]]["full"])
                tot[ir] += d
                cells.append(f"{d:8d}")
            npass = sum(1 for r in sel if lab[r["file"]]["full"] == "pass")
            print(f"  {op:18s}" + "".join(cells) + f"  {len(sel):5d}  {npass:5d}")
        print(f"  {'TOTAL':18s}" + "".join(f"{tot[ir]:8d}" for ir in irs) + f"  {len(results):5d}")
        # 생성 단계에서만 거부된 프로그램 vs 체커 단계에서 거부된 프로그램
        for stage in ("pass", "pre", "checker", "gen"):
            sel = [r for r in results if (lab[r["file"]]["stage"] or "pass") == stage]
            print(f"  v1 stage {stage:8s} n={len(sel):5d}  disagree: " +
                  ", ".join(f"{ir} {sum(1 for r in sel if r[ir]['full'] != lab[r['file']]['full'])}" for ir in irs))
    if a.json:
        with open(a.json, "w") as f:
            json.dump(results, f)


if __name__ == "__main__":
    main()
