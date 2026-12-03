"""
ast_check.py — v1.0 수용 검사를 Clang AST(JSON) 위에서 구현 (IR 비교 실험, spec.py 계약).

  check(src_path, extra=()) -> dict   (형식은 spec.py 참고)

AST 는 goto·enum·선언·루프 구조를 그대로 가지므로 모든 범주를 "ir" 에 넣는다 (aux/file_aux 는 비움).
"""
import json
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(1, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))   # gcc_eoppp/prechecker.py
from spec import IGNORED, MAIN_IGNORED, ALLOC, MAX_VARS, MAX_CALL_DEPTH  # noqa: E402

CLANG = "/usr/bin/clang-14"
LOOPS = {"ForStmt", "WhileStmt", "DoStmt"}
SAFE_BINOPS = {"+", "-", "*", "<<", ">>", "<", ">", "<=", ">=", "==", "!=", "=", "&&", "||", ","}
WRAPPERS = {"ImplicitCastExpr", "ParenExpr"}


# ---------------------------------------------------------------- AST 유틸
def kids(n):
    return [c for c in n.get("inner", ()) if c]          # 빈 자식은 {} 로 나온다


def walk(n):
    """전위 순회 (소스 순서)."""
    stack = [n]
    while stack:
        x = stack.pop()
        yield x
        stack.extend(reversed(kids(x)))


def strip(e, casts=WRAPPERS):
    while e and e.get("kind") in casts and kids(e):
        e = kids(e)[0]
    return e


def callee(call):
    e = strip(kids(call)[0]) if kids(call) else None
    d = e.get("referencedDecl", {}) if e and e.get("kind") == "DeclRefExpr" else {}
    return d.get("name") if d.get("kind") == "FunctionDecl" else None


def ref_id(e):
    e = strip(e, WRAPPERS | {"CStyleCastExpr"})
    return e["referencedDecl"]["id"] if e and e.get("kind") == "DeclRefExpr" else None


def is_load(e):
    """메모리에서 읽은 rvalue 인가 (배열 원소·역참조·멤버 읽기)."""
    if e.get("kind") == "ImplicitCastExpr" and e.get("castKind") == "LValueToRValue":
        inner = strip(kids(e)[0])
        return inner.get("kind") in ("ArraySubscriptExpr", "MemberExpr") or \
            (inner.get("kind") == "UnaryOperator" and inner.get("opcode") == "*")
    return False


def type_cat(t):
    """qualType 문자열 → 범주 (없으면 None)."""
    t = re.sub(r"\b(const|volatile|restrict|__restrict)\b", "", t).strip()
    t = re.sub(r"\((unnamed|anonymous) .*?\)", "X", t)          # struct (unnamed at f.c:3:5)
    if "(" in t:                                         # 함수 타입은 무시, 함수 포인터는 포인터
        return "pointer" if "(*" in t else None
    if "*" in t:
        return "pointer"
    t = re.sub(r"\[.*\]", "", t).strip()
    for p in ("struct", "union", "enum"):
        if t.startswith(p + " ") or t == p:
            return p
    if re.search(r"\b(float|double|_Complex)\b", t):
        return "float"
    return None


def qtype(n):
    t = n.get("type", {})
    return t.get("desugaredQualType", t.get("qualType", ""))


def writes(root):
    """(lhs 식, 대입문) — =, 복합 대입, ++/--. 초기화가 있는 VarDecl 은 (VarDecl, VarDecl)."""
    for n in walk(root):
        k = n.get("kind")
        if (k == "BinaryOperator" and n["opcode"] == "=") or k == "CompoundAssignOperator" or \
                (k == "UnaryOperator" and n["opcode"] in ("++", "--")):
            yield kids(n)[0], n
        elif k == "VarDecl" and kids(n):
            yield n, n


# ---------------------------------------------------------------- 파일·선언 수집
def main_file_decls(tu, main_path):
    """최상위 선언마다 그 위치의 파일을 구한다. JSON 은 직전과 다른 경우에만 'file' 을 적으므로
    문서 순서대로 마지막으로 본 file 을 따라간다."""
    cur, out = None, []

    def scan(o):
        nonlocal cur
        if isinstance(o, dict):
            if "file" in o and "offset" in o:
                cur = o["file"]
            for v in o.values():
                scan(v)
        elif isinstance(o, list):
            for v in o:
                scan(v)

    main_real = os.path.realpath(main_path)
    for d in tu.get("inner", ()):
        scan(d.get("loc", {}))
        in_main = cur is not None and os.path.realpath(cur) == main_real
        out.append((d, in_main))
        scan({k: v for k, v in d.items() if k != "loc"})
    return out


# ---------------------------------------------------------------- 함수 단위 검사
def call_graph(name, funcs, stack, cats, notes, live):
    """StructureChecker.check 와 같다. 재귀/깊이 초과면 False (전체 중단)."""
    if name in stack:
        cats.add("recursion"); notes.append("recursion: " + " -> ".join(stack + [name]))
        return False
    if len(stack) >= MAX_CALL_DEPTH:
        cats.add("call_depth"); notes.append("call depth: " + " -> ".join(stack + [name]))
        return False
    stack.append(name)
    for c in live(funcs[name]):
        if c.get("kind") != "CallExpr":
            continue
        cn = callee(c)
        if cn is None or cn in IGNORED:
            continue
        if cn in funcs:
            if not call_graph(cn, funcs, stack, cats, notes, live):
                return False
        else:
            cats.add("undefined_call"); notes.append("undefined call: " + cn)
    stack.pop()
    return True


def check_function(fn, funcs, globals_, ce):
    import ast_cfg
    cats, notes = set(), []
    body = funcs[fn["name"]]
    params = {p["id"] for p in kids(fn) if p.get("kind") == "ParmVarDecl"}
    deads = {}

    def live(b):                                         # GCC 가 지우는 죽은 코드(if(0) 등) 제외
        if id(b) not in deads:
            deads[id(b)] = ast_cfg.dead_nodes(b, ce)
        return [n for n in walk(b) if id(n) not in deads[id(b)]]

    # 반환 타입
    rt = qtype(fn).split("(")[0]
    if type_cat(rt):
        cats.add(type_cat(rt))

    call_graph(fn["name"], funcs, [], cats, notes, live)

    # 무시 함수(printf 등) 호출의 인자는 검사하지 않는다 (v1 TypeChecker 는 대입 좌변만 본다)
    skip = {id(x) for c in walk(body) if c.get("kind") == "CallExpr" and callee(c) in IGNORED
            for x in walk(c) if x is not c}
    alive = {id(n) for n in live(body)}
    # 죽은 코드의 선언은 남는다 (GIMPLE local_decls)
    nodes = [n for n in walk(body) if id(n) not in skip and (id(n) in alive or n.get("kind") == "VarDecl")]
    is_param = lambda e: e.get("kind") == "DeclRefExpr" and e["referencedDecl"]["id"] in params
    for n in nodes:
        k = n.get("kind")
        # 타입: 지역 변수·식 값 (배열→포인터, 함수→포인터 변환과 함수 참조는 제외).
        # 매개변수 자체와 그 값 읽기는 제외 (v1 TypeChecker 는 매개변수 선언을 보지 않는다)
        if "type" in n and not (k == "ImplicitCastExpr" and n.get("castKind") in
                                ("ArrayToPointerDecay", "FunctionToPointerDecay")) \
                and not (k == "DeclRefExpr" and n["referencedDecl"].get("kind") == "FunctionDecl") \
                and not is_param(n) and not (k == "ImplicitCastExpr" and is_param(strip(kids(n)[0]))) \
                and k not in ("RecordDecl", "EnumDecl", "FieldDecl", "EnumConstantDecl", "TypedefDecl"):
            c = type_cat(qtype(n))
            if c:
                cats.add(c)
        if k == "ArraySubscriptExpr" and type_cat(qtype(kids(n)[0])) == "pointer" and \
                strip(kids(n)[0]).get("kind") != "ArrayToPointerDecay" and ce.value(kids(n)[1]) != 0 and \
                not (strip(kids(n)[0], WRAPPERS).get("kind") == "DeclRefExpr" and
                     "[" in qtype(strip(kids(n)[0], WRAPPERS))):
            cats.add("pointer")                           # p[i] → p + i*size 포인터 임시값
        if k == "CallExpr" and callee(n) in ALLOC:
            cats.add("malloc")
        elif k in ("GotoStmt", "IndirectGotoStmt"):
            cats.add("goto")
        elif k == "SwitchStmt":
            cats.add("switch")
        elif k == "ArraySubscriptExpr":
            if any(is_load(x) for x in walk(kids(n)[1])):
                cats.add("double_idx")
        elif k == "MemberExpr" and n.get("isArrow"):
            if any(is_load(x) for x in walk(kids(n)[0])):
                cats.add("ptr_chain")
        elif k == "UnaryOperator" and n["opcode"] == "*" and is_load(strip(kids(n)[0], {"ParenExpr"})):
            cats.add("ptr_chain")                         # **pp
        elif k in ("BinaryOperator", "CompoundAssignOperator"):
            op = n["opcode"] if k == "BinaryOperator" else n["opcode"][:-1]
            if op not in SAFE_BINOPS and ce.value(n) is None:
                cats.add("unsafe_op"); notes.append("op " + n["opcode"])
        if k == "UnaryOperator" and n["opcode"] == "~" and ce.value(n) is None:
            cats.add("unsafe_op"); notes.append("op ~")
        if k in LOOPS and id(n) in alive:
            if any(x.get("kind") in LOOPS for x in live(n) if x is not n):
                cats.add("nested_loop")

    # 전역 쓰기 (지역 static 도 전역처럼 메모리에 산다)
    for lhs, w in writes(body):
        e = strip(lhs, {"ParenExpr"})
        if id(w) not in alive:
            continue
        if e.get("kind") == "DeclRefExpr" and e["referencedDecl"]["id"] in globals_:
            cats.add("global_write"); notes.append("global write: " + e["referencedDecl"]["name"])
        elif e.get("kind") == "ArraySubscriptExpr":
            base, idx = strip(kids(e)[0]), kids(e)[1]
            if base.get("kind") == "DeclRefExpr" and base["referencedDecl"]["id"] in globals_ \
                    and ce.value(idx) is not None:
                cats.add("global_write"); notes.append("global write: %s[%s]" % (
                    base["referencedDecl"]["name"], ce.value(idx)))

    st, msg = structural(body, globals_, ce, params)
    if msg:
        notes.append("generation: " + msg)
    return sorted(cats), st, notes


def structural(body, globals_, ce, params):
    """생성 단계 조건: GIMPLE 모양 간이 CFG(ast_cfg) 위에서 generator.py 의 거부 규칙(ast_gen)."""
    import ast_cfg
    import ast_gen
    low = ast_cfg.Lowerer(ce, globals_, params)
    low.addr_taken = {ref_id(kids(n)[0]) for n in walk(body)
                      if n.get("kind") == "UnaryOperator" and n["opcode"] == "&"} - {None}
    return ast_gen.generation_check(low.build(body))


# ---------------------------------------------------------------- 진입점
def check(src_path, extra=()):
    """extra: clang 에 그대로 넘길 추가 인자 (예: Csmith 의 -I/usr/include/csmith)."""
    res = {"targets": [], "functions": {}, "file_aux": [], "error": None}
    p = subprocess.run([CLANG, "-Xclang", "-ast-dump=json", "-fsyntax-only", "-w", *extra, src_path],
                       capture_output=True, text=True)
    if p.returncode != 0:
        res["error"] = (p.stderr.strip().splitlines() or ["clang failed"])[0]
        return res
    import ast_cfg
    tu = json.loads(p.stdout)
    decls = main_file_decls(tu, src_path)
    ce = ast_cfg.ConstEval(tu.get("inner", ()))
    funcs, main_funcs, globals_ = {}, {}, set()
    for d, in_main in decls:
        if d.get("kind") == "VarDecl":
            globals_.add(d["id"])
        elif d.get("kind") == "FunctionDecl":
            body = next((c for c in kids(d) if c.get("kind") == "CompoundStmt"), None)
            if body is not None:
                funcs[d["name"]] = body
                if in_main or d["name"] not in main_funcs:   # 헤더에 정의된 함수도 target 이 될 수 있다 (v1 과 같음)
                    main_funcs[d["name"]] = d
                globals_ |= {n["id"] for n in walk(body) if n.get("kind") == "VarDecl"
                             and n.get("storageClass") in ("static", "extern")}
                if in_main and any(n.get("kind") == "GotoStmt" for n in walk(body)):
                    res["file_aux"] = ["goto"]               # prechecker: 파일 전체에서 goto (호출 안 되는 함수 포함)
    # prechecker 의 선언 수 검사 (소스 텍스트 정규식; v1 prechecker 함수를 그대로 쓴다)
    import prechecker
    with open(src_path, errors="replace") as f:
        text = prechecker.remove_strings(prechecker.remove_comments(f.read()))
    if prechecker.count_variable_declarations(text) > MAX_VARS:
        res["file_aux"].append("varcount")
    if "main" not in funcs:
        return res
    for c in walk(funcs["main"]):
        cn = callee(c) if c.get("kind") == "CallExpr" else None
        if cn and cn not in MAIN_IGNORED and cn in main_funcs and cn != "main" and cn not in res["targets"]:
            res["targets"].append(cn)
    for name in res["targets"]:
        ir, st, notes = check_function(main_funcs[name], funcs, globals_, ce)
        res["functions"][name] = {"ir": ir, "aux": [], "structural": st, "notes": notes}
    return res


if __name__ == "__main__":
    from spec import verdict
    for f in sys.argv[1:]:
        r = check(f)
        print(f, verdict(r), json.dumps(r, ensure_ascii=False))
