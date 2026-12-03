"""
ast_native.py — Clang AST 네이티브 판(native/ast_v1, C++ clang::tooling) 어댑터. spec.py 계약.

  check(src_path, extra=()) -> dict   (실행 파일 호출 → JSON 로드; 빌드: native/build_ast.sh)
"""
import json
import os
import subprocess

BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "native", "ast_v1")


def check(src_path, extra=()):
    p = subprocess.run([BIN, src_path, *extra], capture_output=True, text=True)
    try:
        return json.loads(p.stdout)
    except ValueError:
        err = (p.stderr.strip().splitlines() or ["ast_v1 failed (rc %d)" % p.returncode])[-1]
        return {"targets": [], "functions": {}, "file_aux": [], "error": err[:300]}
