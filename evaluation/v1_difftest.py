#!/usr/bin/env python3
"""
v1_difftest.py — v1.0 MIF 정답 확인 장치 (차등 검증).

  C 소스 ──(GCC + v1 플러그인 main.py)──▶ MIF + symbols.json ──▶ v1_sim.py (가정 V1-A1..A17)
  C 소스 ──(gcc -O0 네이티브, 함수마다 새 프로세스)─────────────▶ 정답

함수마다 반환값과 출력 배열(A-bank 쓰기 배열)의 최종 내용을 비교한다. 각 함수는 C 초기 상태에서
시작한다 (V1-A10: 함수 진입 시 로더가 배열을 C 초기값으로 채운다). 입력 배열이 있는 함수는
C 초기값 시행에 더해 무작위 입력 시행(--trials, 기본 1)을 같은 값으로 양쪽에 넣어 비교한다.

상태:
  match           모든 시행에서 반환값·출력 배열 일치
  mismatch        하나라도 다름 (problems 에 첫 차이)
  v1_rejected     v1 이 MIF 를 만들지 않음 (체커/생성 거부)
  sim_unsupported 시뮬레이터 가정 밖의 구성 (UnsupportedSemantics) 또는 사이클 한도 초과
  error           컴파일러 충돌, 네이티브 빌드/실행 실패, 하네스가 재현할 수 없는 호출 등

추가 기록 (판정에는 쓰지 않음):
  observable      비교한 값 중 상수가 아닌 것이 있는가 (반환값이 상수뿐이고 배열이 없으면 False)
  alt             SUM_NEG/MAC 대안 의미(--sum-neg=negate, --mac=wide)에서의 일치 여부
  mac_comp        MAC 출력의 파이프라인 지연(2+트리 깊이)을 보정했을 때 앞부분 일치 여부

Usage:
  python3 v1_difftest.py [C 파일 ...] [--suite NAME ...] [--jobs 8] [--out results.jsonl]
  스위트: kernels, boundary, rtpg, diff, holdout, cex (각각 v1 PASS 목록만)
"""

import argparse
import csv
import glob
import hashlib
import json
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import traceback
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
from v1_sim import run_dir, UnsupportedSemantics  # noqa: E402

PLUGIN = os.path.join(ROOT, "gcc-python-plugin", "python.so")
MAIN = os.path.join(ROOT, "main.py")
WORK = os.environ.get("V1_DIFFTEST_WORK", "/tmp/v1oracle/work")
KEEP = os.environ.get("V1_DIFFTEST_KEEP", "/tmp/v1oracle/keep")
MAX_CYCLES = 2_000_000


def _pass_list(csv_path, col, val):
    with open(csv_path, encoding="utf-8") as f:
        return [r["filename"] for r in csv.DictReader(f) if r.get(col) == val]


def suite_files(name):
    ev = HERE
    if name == "kernels":
        return [os.path.join(ROOT, "gcc_eoppp", f) for f in ("eoppp_kernels.c", "eoppp_test.c")]
    if name == "boundary":
        d = os.path.join(ev, "eval_programs", "boundary")
        ref = os.path.join(ev, "boundary_rerun.csv")
        # boundary 의 v1 PASS 목록은 boundary_rerun.csv (없으면 전체를 돌려 v1_rejected 로 분류)
        if os.path.exists(ref):
            rows = list(csv.DictReader(open(ref, encoding="utf-8")))
            keys = rows[0].keys() if rows else []
            fcol = next((k for k in keys if "file" in k.lower()), None)
            vcol = next((k for k in keys if k.lower() in ("v1", "verdict", "result", "actual", "v1_verdict")), None)
            if fcol and vcol:
                names = [os.path.basename(r[fcol]) for r in rows if r[vcol].strip().lower() == "pass"]
                if names:
                    return [os.path.join(d, n) for n in names]
        return sorted(glob.glob(os.path.join(d, "*.c")))
    if name == "rtpg":
        d = os.path.join(ev, "rtpg_eval", "programs")
        return [os.path.join(d, n) for n in _pass_list(os.path.join(d, "manifest_v1.csv"), "expected", "pass")]
    sub = {"diff": "diff_suite", "holdout": "holdout_suite", "cex": "counterexamples"}[name]
    d = os.path.join(ev, sub)
    return [os.path.join(d, n) for n in _pass_list(os.path.join(d, "v1_reference.csv"), "v1", "pass")]


# --------------------------------------------------------------------------- v1 컴파일
def compile_v1(src, out):
    env = dict(os.environ, EOPPP_OUT_DIR=out, PYTHONIOENCODING="utf-8")
    try:
        p = subprocess.run(["gcc", f"-fplugin={PLUGIN}", f"-fplugin-arg-python-script={MAIN}",
                            "-O0", "-w", "-c", src, "-o", "/dev/null"],
                           env=env, cwd=ROOT, capture_output=True, text=True, timeout=600)
        rc, err = p.returncode, p.stderr
    except subprocess.TimeoutExpired:
        rc, err = -9, "timeout"
    if os.path.exists(os.path.join(out, "total_program_z.mif")):
        return "ok", []
    clog = os.path.join(out, "checker.log")
    reasons = []
    if os.path.exists(clog):
        reasons = [l.strip()[2:] for l in open(clog, encoding="utf-8") if l.strip().startswith("- ")]
    if reasons:
        return "rejected", reasons
    return "crash", [f"rc={rc}"] + err.strip().splitlines()[-3:]


# --------------------------------------------------------------------------- 네이티브
def _c_ident(s):
    return re.fullmatch(r"[A-Za-z_]\w*", s or "") is not None


def build_native(src, sym, work):
    lines = ["#include <stdio.h>", "#include <stdlib.h>", "#include <string.h>",
             "#define main eoppp_original_main", f'#include "{src}"', "#undef main",
             "int main(int argc, char **argv) {",
             "  FILE *in = argc > 2 ? fopen(argv[2], \"r\") : NULL;",
             "  char nm[256]; long long k, v;"]
    for f in sym["functions"]:
        name = f["name"]
        args = f.get("call_args")
        if args is None or any(a is None for a in args):
            raise HarnessError(f"{name}: call arguments are not constants ({args})")
        lines.append(f'  if (!strcmp(argv[1], "{name}")) {{')
        arrays = f.get("arrays", {})
        ins = [a for a, i in arrays.items() if i["dir"] == "in" and _c_ident(a)]
        if ins:
            lines.append("    while (in && fscanf(in, \"%255s %lld %lld\", nm, &k, &v) == 3) {")
            for a in ins:
                lines.append(f'      if (!strcmp(nm, "{a}")) {a}[k] = v;')
            lines.append("    }")
        call = f"{name}({', '.join(str(a) for a in args)})"
        rtype = (f.get("return_type") or "void").strip()
        if rtype == "void":
            lines.append(f"    {call};")
            lines.append('    printf("@@ret void\\n");')
        else:
            lines.append(f"    long long r = (long long){call};")
            lines.append('    printf("@@ret %lld\\n", r);')
        for a, info in arrays.items():
            if not _c_ident(a) or not info.get("size"):
                continue
            lines.append(f'    for (int q = 0; q < {info["size"]}; q++) '
                         f'printf("@@arr {a} %lld\\n", (long long){a}[q]);')
        lines.append("    return 0;")
        lines.append("  }")
    lines += ["  return 3;", "}"]
    harness = os.path.join(work, "harness.c")
    Path(harness).write_text("\n".join(lines) + "\n", encoding="utf-8")
    exe = os.path.join(work, "harness")
    r = subprocess.run(["gcc", "-O0", "-w", "-o", exe, harness, "-lm"], capture_output=True, text=True,
                       timeout=120)
    if r.returncode:
        raise HarnessError(f"native build failed: {r.stderr.strip()[:300]}")
    return exe


def run_native(exe, fname, input_file=None):
    cmd = [exe, fname] + ([input_file] if input_file else [])
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=20)
    except subprocess.TimeoutExpired:
        raise HarnessError(f"native {fname} timed out")
    if p.returncode:
        raise HarnessError(f"native {fname} exited with {p.returncode}")
    ret, arrays = "missing", {}
    for l in p.stdout.splitlines():
        if l.startswith("@@ret "):
            t = l.split()[1]
            ret = None if t == "void" else int(t)
        elif l.startswith("@@arr "):
            _, a, v = l.split()
            arrays.setdefault(a, []).append(int(v))
    if ret == "missing":
        raise HarnessError(f"native {fname} produced no result")
    return {"return": ret, "arrays": arrays}


class HarnessError(Exception):
    pass


# --------------------------------------------------------------------------- 비교
def _type_range(t):
    t = (t or "int").replace("signed ", "")
    if "char" in t:
        return (0, 200) if "unsigned" in t else (-100, 100)
    if "unsigned" in t:
        return (0, 1000)
    return (-1000, 1000)


def random_inputs(sym, seed):
    rng = random.Random(seed)
    out = {}
    for f in sym["functions"]:
        ins = {a: i for a, i in f.get("arrays", {}).items() if i["dir"] == "in" and i.get("size")}
        if ins:
            out[f["name"]] = {a: [rng.randint(*_type_range(i.get("elem_type"))) for _ in range(i["size"])]
                              for a, i in ins.items()}
    return out


def compare_fn(f, got, ref):
    """한 함수의 sim 결과(got)와 네이티브(ref) 비교 → 문제 목록."""
    n = f["name"]
    probs = []
    if got is None:
        return [f"{n}: simulation never reached/left this function"]
    if not got.get("completed", True):
        probs.append(f"{n}: function did not complete (program status not halt)")
    rtype = (f.get("return_type") or "void").strip()
    if rtype != "void":
        if got["return"] is None:
            probs.append(f"{n}: return value not tracked by v1 (native {ref['return']})")
        elif isinstance(got["return"], dict):
            probs.append(f"{n}: unparsed return location {got['return']}")
        elif got["return"] != ref["return"]:
            probs.append(f"{n}: return {got['return']} != native {ref['return']}")
    for a, info in f.get("arrays", {}).items():
        if info["dir"] != "out":
            continue
        want = ref["arrays"].get(a)
        if want is None:
            probs.append(f"{n}: native did not report array {a}")
            continue
        have = list(got["arrays"].get(a, []))
        size = len(want)
        if len(have) < size:
            probs.append(f"{n}: simulator reported {len(have)} of {size} words for {a}")
        elif len(have) > size:
            probs.append(f"{n}: A-bank write past the end of {a}[{size}] ({len(have) - size} extra words)")
        for k, (actual, expected) in enumerate(zip(have, want)):
            if actual != expected:
                probs.append(f"{n}: array {a}[{k}] = {actual} != native {expected} "
                             f"(sim {have[max(0,k-2):k+6]} / native {want[max(0,k-2):k+6]})")
                break
    return probs


def mac_compensated(f, got, ref):
    """MAC 출력: sim A[k+L] 와 native[k] (k < 실행 반복 − L) 비교, L = 2 + 트리 깊이."""
    mac = f.get("mac") or {}
    if not mac.get("depth"):
        return None
    L = 2 + mac["depth"]
    out = {}
    for a, info in f.get("arrays", {}).items():
        if info["dir"] != "out":
            continue
        have, want = got["arrays"].get(a, []), ref["arrays"].get(a, [])
        trip = f.get("trip_count") or len(want)
        k_max = max(0, min(trip, len(want)) - L)
        ok = all(k + L < len(have) and have[k + L] == want[k] for k in range(k_max))
        out[a] = {"latency": L, "compared": k_max, "match": ok,
                  "missing_tail": min(trip, len(want)) - k_max}
    return out


def _observable(sym):
    for f in sym["functions"]:
        if any(i["dir"] == "out" for i in f.get("arrays", {}).values()):
            return True
        r = f.get("return")
        if r and "core" in r:
            return True
    return False


def _trial_inputs_file(work, inputs, fname, tag):
    p = os.path.join(work, f"in_{tag}_{fname}.txt")
    with open(p, "w") as fh:
        for a, vals in inputs.get(fname, {}).items():
            for k, v in enumerate(vals):
                fh.write(f"{a} {k} {v}\n")
    return p


def check_file(job):
    src, suite, trials = job
    key = f"{suite}/{os.path.basename(src)}"
    work = tempfile.mkdtemp(prefix="v1d_", dir=WORK)
    keep = False
    rec = {"key": key, "src": src}
    try:
        out = os.path.join(work, "out")
        os.makedirs(out)
        st, reasons = compile_v1(src, out)
        if st == "rejected":
            rec.update(status="v1_rejected", detail=reasons[:2])
            return rec
        if st == "crash":
            rec.update(status="error", detail=["v1 compiler crash"] + reasons[:3])
            keep = True
            return rec
        sym = json.loads(Path(out, "symbols.json").read_text(encoding="utf-8"))
        bad = [f["name"] for f in sym["functions"] if "symbols_error" in f]
        if bad:
            rec.update(status="error", detail=[f"symbols.json error in {bad}"])
            keep = True
            return rec
        funcs = sym["functions"]
        rec.update(functions=len(funcs), kinds=sorted({f.get("kind") for f in funcs}),
                   observable=_observable(sym))
        seed = int(hashlib.sha1(key.encode()).hexdigest()[:8], 16)
        trial_inputs = [("init", None)] + [(f"rnd{t}", random_inputs(sym, seed + t)) for t in range(trials)]
        trial_inputs = [(t, i) for t, i in trial_inputs if t == "init" or i]

        def simulate(inputs, **kw):
            m, _, status, res = run_dir(out, inputs=inputs, max_cycles=MAX_CYCLES, **kw)
            return m, status, res

        try:
            sims = {}
            used = set()
            for tag, inp in trial_inputs:
                m, status, res = simulate(inp)
                sims[tag] = (status, res, m.cycles)
                used |= m.used
        except UnsupportedSemantics as e:
            rec.update(status="sim_unsupported", detail=[str(e)])
            return rec
        rec["constructs"] = sorted(used)
        if any(s == "timeout" for s, _, _ in sims.values()):
            rec.update(status="sim_unsupported", detail=[f"cycle limit {MAX_CYCLES} exceeded"])
            return rec
        exe = build_native(src, sym, work)
        problems = []
        alt_need = []
        if "SUM_NEG(sub)" in used or "SUM_NEG(branch)" in used:
            alt_need.append(("sum_neg_negate", {"sum_neg": "negate"}))
        if "MAC mult (SMT+XX_LEFT_XD+Y_LEFT_XD)" in used:
            alt_need.append(("mac_wide", {"mac": "wide"}))
        alt = {name: True for name, _ in alt_need}
        mac_comp = {}
        for tag, inp in trial_inputs:
            status, res, cyc = sims[tag]
            if status != "halt":
                problems.append(f"[{tag}] sim status {status} at cycle {cyc}")
            alt_res = {}
            for name, kw in alt_need:
                try:
                    alt_res[name] = simulate(inp, **kw)[2]
                except UnsupportedSemantics:
                    alt_res[name] = None
            for f in funcs:
                inf = _trial_inputs_file(work, inp, f["name"], tag) if inp and f["name"] in inp else None
                ref = run_native(exe, f["name"], inf)
                got = res.get(f["name"])
                problems += [f"[{tag}] {p}" for p in compare_fn(f, got, ref)]
                for name, ares in alt_res.items():
                    if ares is None or compare_fn(f, ares.get(f["name"]), ref):
                        alt[name] = False
                if f.get("kind") == "mac" and got is not None:
                    mac_comp[f"q31:{tag}:{f['name']}"] = mac_compensated(f, got, ref)
                    w = (alt_res.get("mac_wide") or {}).get(f["name"])
                    if w is not None:
                        mac_comp[f"wide:{tag}:{f['name']}"] = mac_compensated(f, w, ref)
        rec["alt"] = alt
        if mac_comp:
            rec["mac_comp"] = mac_comp
        rec["cycles"] = sims["init"][2]
        rec["trials"] = [t for t, _ in trial_inputs]
        if problems:
            rec.update(status="mismatch", detail=problems[:6])
            keep = True
        else:
            rec.update(status="match", detail=[])
        return rec
    except HarnessError as e:
        rec.update(status="error", detail=[f"harness: {e}"])
        keep = True
        return rec
    except Exception as e:
        rec.update(status="error", detail=[f"{type(e).__name__}: {e}", traceback.format_exc()[-400:]])
        keep = True
        return rec
    finally:
        if keep:
            dst = os.path.join(KEEP, key.replace("/", "__"))
            shutil.rmtree(dst, ignore_errors=True)
            shutil.copytree(work, dst, ignore=shutil.ignore_patterns("harness"))
            shutil.copy(src, dst)
            rec["kept"] = dst
        shutil.rmtree(work, ignore_errors=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="*")
    ap.add_argument("--suite", action="append", default=[],
                    help="kernels, boundary, rtpg, diff, holdout, cex (여러 번 지정 가능)")
    ap.add_argument("--jobs", type=int, default=8)
    ap.add_argument("--trials", type=int, default=1, help="입력 배열이 있는 함수의 무작위 입력 시행 수")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--out", default="/tmp/v1oracle/results.jsonl")
    ap.add_argument("--quiet", action="store_true")
    a = ap.parse_args()
    os.makedirs(WORK, exist_ok=True)
    os.makedirs(KEEP, exist_ok=True)
    jobs = [(os.path.abspath(f), "files", a.trials) for f in a.files]
    for s in a.suite:
        fs = suite_files(s)
        if a.limit:
            fs = fs[:a.limit]
        jobs += [(f, s, a.trials) for f in fs]
    counts = {}
    with open(a.out, "w", encoding="utf-8") as fo, ProcessPoolExecutor(min(a.jobs, 8)) as ex:
        for r in ex.map(check_file, jobs, chunksize=4):
            fo.write(json.dumps(r, ensure_ascii=False) + "\n")
            suite = r["key"].split("/")[0]
            counts.setdefault(suite, {}).setdefault(r["status"], 0)
            counts[suite][r["status"]] += 1
            if not a.quiet or r["status"] in ("mismatch", "error", "sim_unsupported"):
                print(f"[{r['status']}] {r['key']}")
                for d in r.get("detail", [])[:4]:
                    print(f"    {d}")
    print("summary:")
    for s, c in counts.items():
        print(f"  {s}: {dict(sorted(c.items()))}")
    return int(any(c.get("mismatch") or c.get("error") for c in counts.values()))


if __name__ == "__main__":
    sys.exit(main())
