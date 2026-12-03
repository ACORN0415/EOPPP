"""llvm_native.py — llvm_check.check 와 같은 인터페이스로 C++ 네이티브 판(native/llvm_v1)을 부른다."""
import json
import os
import subprocess

BIN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "native", "llvm_v1")


def check(src, extra=()):
    r = subprocess.run([BIN, src, *extra], capture_output=True, text=True, timeout=120)
    if r.returncode:
        return {"targets": [], "functions": {}, "file_aux": [], "error": f"llvm_v1 exit {r.returncode}: {r.stderr[-300:]}"}
    return json.loads(r.stdout)
