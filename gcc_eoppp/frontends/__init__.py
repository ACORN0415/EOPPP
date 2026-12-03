"""대체 프런트엔드: GCC 플러그인 없이 C → 2.0 IR.

  llvm   clang -emit-llvm → mem2reg → LLVM IR 텍스트 → 2.0 IR   (llvm_ir.py)
  ast    clang -ast-dump=json → 구조적 lowering → 2.0 IR       (clang_ast.py)
"""


def get(name):
    if name == "llvm":
        from . import llvm_ir
        return llvm_ir
    if name == "ast":
        from . import clang_ast
        return clang_ast
    raise ValueError(f"unknown frontend '{name}'")
