"""
pipeline.py — 프런트엔드 공통 후반부: 내린 IR → 인라이닝/재귀 → 스트림 검사 → 백엔드 → MIF.

main.py 의 _process_v2 와 같은 순서·같은 규칙을 따른다. 프런트엔드는
  frontend.lower_program(src) → (targets, library)
만 돌려주면 된다.
  targets  main() 이 부르는 함수 이름 목록 (호출 순서, 중복 없음)
  library  {이름: IR 함수} — targets 와 그 함수들이 (간접적으로) 부르는 사용자 함수 전부

프런트엔드가 거부할 때는 v2.backend.V2Error 를 던진다.
"""

import json
import os
import time

from v2.backend import V2Error
from v2.inline import inline_all
from v2.streams import check_streams, reuse_loads
from v2.propagate import maybe_propagate
from v2.program import compile_program

IGNORED_FUNCS = ['printf', '__printf_chk', 'clock', 'time', 'fprintf']


def finish_function(ir, library):
    """main.py _process_v2 와 같은 함수 단위 후처리."""
    if ir["params"]:
        raise V2Error("entry function parameters are not loaded from main; "
                      "use a parameterless entry wrapper (callee parameters are supported)")
    ir = reuse_loads(inline_all(ir, library))
    ir = maybe_propagate(ir)              # EOPPP_V2_PROPAGATE=1 (기본 꺼짐)
    check_streams(ir)
    return ir


def compile_with(frontend, src, out_dir):
    """src 를 frontend 로 내리고 MIF/symbols.json/v2.log 를 out_dir 에 쓴다.

    반환: {"ok", "functions": [IR], "fails": [str], "frontend_ms", "backend_ms", "sym"}
    v2.log 형식은 GCC 경로와 같아서 evaluation/v2_difftest.py 의 파서로 읽을 수 있다.
    """
    os.makedirs(out_dir, exist_ok=True)
    lines, functions, fails = [], [], []
    t0 = time.perf_counter()
    try:
        targets, library = frontend.lower_program(src)
    except V2Error as e:
        targets, library = [], {}
        fails.append(f"[v2] (frontend): FAIL {e}")
    fe_ms = 1000.0 * (time.perf_counter() - t0)
    for name in targets:
        try:
            ir = finish_function(library[name], library)
            functions.append(ir)
            lines.append(f"[v2] {name}: lowered ({len(ir['blocks'])} blocks)")
        except V2Error as e:
            fails.append(f"[v2] {name}: FAIL {e}")
        except RecursionError:
            fails.append(f"[v2] {name}: FAIL recursion limit in transformation")
    if not targets and not fails:
        fails.append("[v2] (frontend): FAIL main() calls no user function")
    sym, be_ms = None, 0.0
    if not fails:
        t1 = time.perf_counter()
        try:
            sym = compile_program(functions, out_dir)
            lines.append(f"[v2] program: {sym['n_rows']} GPC rows")
        except V2Error as e:
            fails.append(f"[v2] backend FAIL {e}")
        be_ms = 1000.0 * (time.perf_counter() - t1)
    if fails:
        for f in ("total_program_z.mif", "total_program_y.mif", "symbols.json"):
            p = os.path.join(out_dir, f)
            if os.path.exists(p):
                os.remove(p)
    with open(os.path.join(out_dir, "v2.log"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines + fails) + "\n")
        f.write("\n# IR (after inlining)\n")
        for ir in functions:
            f.write(json.dumps(ir) + "\n")
    return {"ok": not fails, "functions": functions, "fails": fails,
            "frontend_ms": fe_ms, "backend_ms": be_ms, "sym": sym}
