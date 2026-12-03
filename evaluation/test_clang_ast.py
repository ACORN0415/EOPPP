#!/usr/bin/env python3
"""
test_clang_ast.py — clang AST JSON 프런트엔드(gcc_eoppp/frontends/clang_ast.py) 종단 간 검증.

  C ──clang_ast.lower_program──▶ pipeline.compile_with ──▶ MIF ──▶ sim.py
  C ──gcc -O0 네이티브 (v2_difftest.native)───────────────────────▶ 정답

판정은 v2_difftest._check_file 과 같다 (함수마다 반환값 + 전역 배열, 시뮬레이터·IR 인터프리터 둘 다).

  python3 test_clang_ast.py                     # unittest (기본 C 파일 + 거부 규칙)
  python3 test_clang_ast.py --batch [파일 ...] [--rtpg DIR --limit N]   # 일괄 실행, 요약
"""

import glob
import os
import sys
import tempfile
import unittest
from concurrent.futures import ProcessPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))
sys.path.insert(0, os.path.join(ROOT, "gcc_eoppp"))
sys.path.insert(0, HERE)
import v2_difftest as dt                       # noqa: E402
from v2.backend import V2Error                 # noqa: E402
from v2.sim import run_dir                     # noqa: E402
from frontends import clang_ast                # noqa: E402
from frontends.pipeline import compile_with    # noqa: E402

DEFAULT = dt.DEFAULT


def check(src):
    """→ {"src", "status": match|mismatch|rejected|resource_limit|error, "detail"}"""
    src = os.path.abspath(src)
    try:
        with tempfile.TemporaryDirectory() as work:
            out = os.path.join(work, "out")
            r = compile_with(clang_ast, src, out)
            if not r["ok"]:
                return {"src": src, "status": "rejected", "detail": r["fails"][:3]}
            irs = r["functions"]
            m, sym, status, res = run_dir(out)
            if status == "stack_overflow" and not m.warnings:
                return {"src": src, "status": "resource_limit", "detail": ["stack_overflow"]}
            ref, itp = dt.native(src, irs, work), dt.interp(irs)
            problems = [f"sim status {status}"] if status != "halt" else []
            if m.warnings:
                problems.append(f"sim warnings {m.warnings[:2]}")
            for ir in irs:
                n = ir["name"]
                for stage, got in (("ir", itp.get(n)), ("sim", res.get(n))):
                    if got is None:
                        problems.append(f"{n}: {stage} did not reach the function exit")
                        continue
                    if got["return"] != ref[n]["return"]:
                        problems.append(f"{n}: {stage} return {got['return']} != native {ref[n]['return']}")
                    for a, vals in ref[n]["arrays"].items():
                        g = got["arrays"].get(a)
                        if g is None and stage == "sim" and dt.sym_array_dir(sym, n, a) == "in":
                            continue
                        if list(g or [])[:len(vals)] != vals:
                            problems.append(f"{n}: {stage} array {a} {list(g or [])[:8]} != native {vals[:8]}")
            return {"src": src, "status": "mismatch" if problems else "match", "detail": problems[:4]}
    except Exception as e:                      # noqa: BLE001
        return {"src": src, "status": "error", "detail": [f"{type(e).__name__}: {e}"]}


def lower_text(code):
    with tempfile.NamedTemporaryFile("w", suffix=".c", delete=False) as f:
        f.write(code)
    try:
        return clang_ast.lower_program(f.name)
    finally:
        os.unlink(f.name)


class DefaultFiles(unittest.TestCase):
    def test_default_files_match_native(self):
        for src in DEFAULT:
            with self.subTest(src=os.path.basename(src)):
                r = check(src)
                self.assertIn(r["status"], ("match", "resource_limit"), r["detail"])
                self.assertNotEqual(r["status"], "mismatch")

    def test_v2_test_matches(self):
        self.assertEqual(check(DEFAULT[0])["status"], "match")


class Lowering(unittest.TestCase):
    def test_stream_index_shape(self):
        t, lib = lower_text("int a[8]; void f(void){int i; for(i=0;i<8;i++) a[i]=i;}"
                            "int main(){f();return 0;}")
        ins = [i for b in lib["f"]["blocks"] for i in b["instrs"]]
        self.assertIn({"op": "store", "array": "a", "index": ("var", "i"), "a": ("var", "i")}, ins)
        self.assertIn({"op": "add", "dst": "i", "a": ("var", "i"), "b": ("const", 1)}, ins)

    def test_targets_and_shadowing(self):
        t, lib = lower_text("static int g(int x){return x+1;}"
                            "int f(void){int x=1; {int x=2; x=g(x);} return x;}"
                            "int h(void){return 3;} int main(){h(); f(); h(); return 0;}")
        self.assertEqual(t, ["h", "f"])
        self.assertEqual(set(lib), {"h", "f", "g"})
        self.assertEqual(lib["f"]["calls"], ["g"])

    def test_rejections(self):
        cases = {
            "int g; int f(void){return g;}": "global",
            "int f(void){int x; return x;}": "uninitialized",
            "int f(void){int x=1,y; if(x>0) y=1; return y;}": "uninitialized",
            "int f(void){int x=7; return x/2;}": "'/'",
            "int f(void){int x=7; return x&1;}": "'&'",
            "int f(void){int x=7,y; y = x<3; return y;}": "comparison",
            "int f(void){int x=7; return x?1:2;}": "conditional",
            "int f(void){int x=7; switch(x){case 1: x=2;} return x;}": "switch",
            "int f(void){unsigned x=7; return x;}": "unsigned",
            "int f(void){int x=7; int *p=&x; return *p;}": "int *",
            "int f(void){int b[4]; b[0]=1; return 0;}": "global (static storage)",
            "int f(void){return abs(-3);}": "without a body",
        }
        for code, why in cases.items():
            with self.subTest(code=code):
                with self.assertRaises(V2Error) as cm:
                    lower_text("#include <stdlib.h>\n" + code + "\nint main(){f();return 0;}")
                self.assertIn(why, str(cm.exception))

    def test_accept_unused_unsupported_decl(self):
        lower_text("int f(void){float q; int x=1; while(1){ if(x>5) return x; x++; }}"
                   "int main(){f();return 0;}")
        # GCC 처럼 int 함수의 끝에 닿는 경로는 값 없는 ret 으로 받는다
        t, lib = lower_text("int f(void){int x=7; if (x>1) return 1;} int main(){f();return 0;}")
        self.assertIn({"kind": "ret", "val": None}, [b["term"] for b in lib["f"]["blocks"]])


def batch(argv):
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="*")
    ap.add_argument("--rtpg")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--jobs", type=int, default=os.cpu_count() or 4)
    a = ap.parse_args(argv)
    files = list(a.files)
    if a.rtpg:
        rt = sorted(glob.glob(os.path.join(a.rtpg, "*.c")))
        files += rt[:a.limit] if a.limit else rt
    files = files or DEFAULT
    counts, reasons = {}, {}
    with ProcessPoolExecutor(a.jobs) as ex:
        for r in ex.map(check, files):
            counts[r["status"]] = counts.get(r["status"], 0) + 1
            if r["status"] == "rejected":
                d = r["detail"][0].split("FAIL", 1)[-1].strip()
                parts = d.split(": ")
                key = parts[1] if len(parts) > 2 else d
                reasons[key[:70]] = reasons.get(key[:70], 0) + 1
            if r["status"] not in ("match", "rejected"):
                print(f"[{r['status']}] {os.path.basename(r['src'])}: {r['detail']}")
    print("summary:", counts)
    for k, v in sorted(reasons.items(), key=lambda kv: -kv[1])[:12]:
        print(f"  {v:6d}  {k}")
    return int(bool(counts.get("mismatch") or counts.get("error")))


if __name__ == "__main__":
    if "--batch" in sys.argv:
        sys.argv.remove("--batch")
        sys.exit(batch(sys.argv[1:]))
    unittest.main()
