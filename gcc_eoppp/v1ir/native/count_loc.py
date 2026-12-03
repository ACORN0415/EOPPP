#!/usr/bin/env python3
"""count_loc.py — 비빈·비주석 줄 수를 범주별로 센다.

C++: // 와 /* */ 주석, 빈 줄 제외. "//@cat X" 표시 이후 줄은 범주 X.
Python: 빈 줄, # 주석 줄, 독스트링 제외. 최상위 함수/클래스 단위로 범주를 붙인다 (아래 PY_CATS).
범주: a IR 접근·파싱·이름 복원 / b GCC -O0 산물 흉내 (b-gap-cfg = clang::CFG 생성·GCC 접기 가지치기·도달성, b-gap-shape = clang CFG 블록을 GIMPLE 모양으로) / c v1 규칙 / d 기타
"""
import ast
import io
import os
import re
import sys
import tokenize
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
V1IR = os.path.dirname(HERE)


def cpp_lines(path):
    text = open(path).read()
    out, cat, i, line, in_block = Counter(), "d", 0, "", False
    for raw in text.split("\n"):
        m = re.search(r"//@cat\s+(\S+)", raw)
        if m:
            cat = m.group(1)
            continue
        s, code, j, in_str = raw, "", 0, None
        while j < len(s):
            if in_block:
                k = s.find("*/", j)
                if k < 0:
                    j = len(s)
                    break
                in_block, j = False, k + 2
                continue
            c = s[j]
            if in_str:
                code += c
                if c == "\\":
                    code += s[j + 1:j + 2]
                    j += 2
                    continue
                if c == in_str:
                    in_str = None
            elif s.startswith("//", j):
                break
            elif s.startswith("/*", j):
                in_block, j = True, j + 2
                continue
            elif c in "\"'":
                in_str = c
                code += c
            else:
                code += c
            j += 1
        if code.strip():
            out[cat] += 1
    return out


PY_CATS = {
    "ast_check.py": {"kids": "a", "walk": "a", "strip": "a", "callee": "a", "ref_id": "a", "is_load": "a",
                     "type_cat": "a", "qtype": "a", "writes": "a", "main_file_decls": "a",
                     "call_graph": "c", "check_function": "c", "structural": "b", "check": "a/c"},
    "ast_cfg.py": {"ConstEval": "b", "same": "b", "dead_nodes": "b", "walk_all": "b", "Block": "b",
                   "Lowerer": "b", "cleanup": "b", "natural_loops": "c"},
    "ast_gen.py": {"*": "c"},
}


def py_code_lines(path):
    src = open(path).read()
    doc = set()
    for node in ast.walk(ast.parse(src)):
        if isinstance(node, (ast.Module, ast.FunctionDef, ast.ClassDef)) and node.body and \
                isinstance(node.body[0], ast.Expr) and isinstance(getattr(node.body[0], "value", None), ast.Constant) \
                and isinstance(node.body[0].value.value, str):
            doc |= set(range(node.body[0].lineno, node.body[0].end_lineno + 1))
    code = set()
    for tok in tokenize.generate_tokens(io.StringIO(src).readline):
        if tok.type not in (tokenize.COMMENT, tokenize.NL, tokenize.NEWLINE, tokenize.INDENT, tokenize.DEDENT,
                            tokenize.ENDMARKER):
            code |= set(range(tok.start[0], tok.end[0] + 1))
    return code - doc, ast.parse(src)


def py_lines(path):
    name = os.path.basename(path)
    code, tree = py_code_lines(path)
    cats = PY_CATS[name]
    out = Counter()
    owner = {}
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.ClassDef)):
            c = cats.get(node.name, cats.get("*", "d"))
            for ln in range(node.lineno, node.end_lineno + 1):
                owner[ln] = c
    if name == "ast_check.py":                     # check(): 프런트엔드·선언 수집(a) / prechecker·target(c)
        fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "check")
        lines = open(path).read().split("\n")
        start = next(i for i in range(fn.lineno, fn.end_lineno + 1) if "prechecker" in lines[i - 1])
        for ln in range(fn.lineno, fn.end_lineno + 1):
            owner[ln] = "c" if ln >= start else "a"
    for ln in code:
        out[owner.get(ln, cats.get("*", "d") if "*" in cats else "d")] += 1
    return out


if __name__ == "__main__":
    tot = Counter()
    print("C++ (ast_v1.cpp):")
    c = cpp_lines(os.path.join(HERE, "ast_v1.cpp"))
    for k in sorted(c):
        print(f"  {k:6s} {c[k]:5d}")
    print(f"  total  {sum(c.values()):5d}")
    print("Python (ast_check + ast_cfg + ast_gen):")
    for f in ("ast_check.py", "ast_cfg.py", "ast_gen.py"):
        p = py_lines(os.path.join(V1IR, f))
        tot += p
        print(f"  {f:14s} " + "  ".join(f"{k}={p[k]}" for k in sorted(p)) + f"  total={sum(p.values())}")
    for k in sorted(tot):
        print(f"  {k:6s} {tot[k]:5d}")
    print(f"  total  {sum(tot.values()):5d}")
