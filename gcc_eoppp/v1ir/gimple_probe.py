"""
gimple_probe.py — GCC 플러그인 스크립트. v1.0 체커·생성기를 그대로 돌려 결과를 spec.py 형식(JSON)으로 쓴다.

  gcc -fplugin=python.so -fplugin-arg-python-script=gimple_probe.py -O0 src.c -c -o /dev/null
  출력: $EOPPP_PROBE_OUT (JSON)

  ir         EOPPPChecker 7개 모듈의 위반을 범주로 분류 (모듈 코드는 수정하지 않는다)
  file_aux   prechecker.py (소스 텍스트: goto, 선언 수) — GIMPLE 에 남지 않아 v1.0 이 텍스트로 보완하는 것
  structural EFlowGenerator.generate 의 GenerationError (multi_loop / post_loop_effect / generator_other)
"""

import json
import os
import re
import sys
import tempfile
import time

import gcc

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))           # gcc_eoppp
from checker import EOPPPChecker                     # noqa: E402
from generator import EFlowGenerator, GenerationError  # noqa: E402
from prechecker import precheck                      # noqa: E402

MAIN_IGNORED = {'printf', '__printf_chk', 'clock', 'time', 'fprintf'}


def type_msg_category(msg):
    """TypeChecker 메시지 → 범주 (반환형 메시지는 타입 문자열로 구분)."""
    m = msg.lower()
    if m.startswith("unsupported type: pointer"):
        return "pointer"
    for key, cat in (("union", "union"), ("struct", "struct"), ("enum", "enum"),
                     ("pointer", "pointer"), ("*", "pointer"), ("float", "float"),
                     ("double", "float"), ("floating", "float")):
        if key in m:
            return cat
    return None


def classify(msg):
    rules = [
        (r"^Unsupported operation", "unsafe_op"),
        (r"^Core capacity exceeded", "varcount"),
        (r"switch-case", "switch"),
        (r"Unsupported control flow: goto", "goto"),
        (r"nested loop", "nested_loop"),
        (r"indirect array indexing", "double_idx"),
        (r"pointer chaining", "ptr_chain"),
        (r"dynamic allocation", "malloc"),
        (r"^Recursion detected", "recursion"),
        (r"^Call depth exceeded", "call_depth"),
        (r"^Undefined function call", "undefined_call"),
        (r"^Write conflict", "global_write"),
    ]
    if msg.startswith("Unsupported type"):
        return type_msg_category(msg) or "other"
    for pat, cat in rules:
        if re.search(pat, msg):
            return cat
    return "other"     # 분류하지 못한 위반도 판정에서 빠지지 않게 한다


def structural_category(msg):
    if re.search(r"computational loops", msg):
        return "multi_loop"
    if re.search(r"Memory write after the loop|modified after the loop", msg):
        return "post_loop_effect"
    if re.search(r"Code before the loop is not compile-time constant", msg):
        return "preloop_nonconst"
    return "generator_other"


class Probe(gcc.GimplePass):
    def __init__(self):
        super().__init__(name="eoppp-v1ir-probe")
        self.out = os.environ["EOPPP_PROBE_OUT"]

    def execute(self, fun):
        if fun.decl.name != "main" or not getattr(fun, "cfg", None):
            return
        t0 = time.perf_counter()
        _, pre_errors = precheck(os.environ["EOPPP_PROBE_SRC"])
        file_aux = sorted({"goto" if "goto" in e else "varcount" for e in pre_errors})
        targets = []
        for bb in fun.cfg.basic_blocks:
            for s in (bb.gimple or []):
                if isinstance(s, gcc.GimpleCall) and s.fndecl:
                    n = s.fndecl.name
                    if n not in MAIN_IGNORED and getattr(s.fndecl, "function", None) and \
                            n not in [t.decl.name for t in targets]:
                        targets.append(s.fndecl.function)
        functions = {}
        tmp = tempfile.TemporaryDirectory(prefix="v1ir_")
        gen = EFlowGenerator(output_dir=tmp.name)
        base = 0
        for tf in targets:
            errs = EOPPPChecker().run(tf)
            cats = {classify(e) for e in errs}
            notes = []
            structural = []
            if not errs:
                try:
                    base += gen.generate(tf, base)
                except GenerationError as e:
                    structural.append(structural_category(str(e)))
                    notes.append(f"generator: {e}")
            functions[tf.decl.name] = {"ir": sorted(cats), "aux": [], "structural": structural,
                                       "notes": notes + [f"checker: {e}" for e in errs]}
        res = {"targets": [t.decl.name for t in targets], "functions": functions,
               "file_aux": file_aux, "error": None,
               "probe_ms": 1000.0 * (time.perf_counter() - t0)}
        with open(self.out, "w") as f:
            json.dump(res, f)
        tmp.cleanup()


Probe().register_after("ssa")
