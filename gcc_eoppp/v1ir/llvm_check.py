"""
llvm_check.py — v1.0 수용 판정을 LLVM IR 에서 계산한다. spec.py 형식.

  clang-14 -O0 -g -Xclang -disable-O0-optnone -fno-discard-value-names -emit-llvm -S

  체커 단계: -O0 alloca 형태 (지역 변수가 alloca 로 남아 선언 타입을 볼 수 있다).
  생성 단계: 같은 IR 에 opt-14 -passes=mem2reg 를 적용한 SSA 형태 (llvm_gen.py).
  ir   LLVM IR 명령·타입만으로 찾은 범주
  aux  IR 밖 정보: debug info (DILocalVariable 의 타입이 enum) — enum 은 IR 에서 i32 가 된다
  file_aux  GCC 경로와 같은 prechecker (goto, 선언 수 — v1 의 용량 판정은 이 텍스트 검사뿐)
"""

import os
import re
import subprocess
import sys
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from prechecker import precheck            # noqa: E402

try:
    from . import spec
    from .llvm_gen import mem2reg, generation_check
except ImportError:
    import spec
    from llvm_gen import mem2reg, generation_check

INT_OPS_BAD = {"sdiv", "udiv", "srem", "urem", "and", "or", "xor"}
FLOAT_RE = re.compile(r"\b(float|double|x86_fp80|half)\b")


def emit(src, extra=()):
    r = subprocess.run(["clang-14", "-O0", "-g", "-Xclang", "-disable-O0-optnone", "-fno-discard-value-names",
                        "-w", "-emit-llvm",
                        "-S", "-o", "-", *extra, src], capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(r.stderr.strip()[:300])
    return r.stdout


class Module:
    def __init__(self, text):
        self.funcs, self.declared, self.globals, self.meta = {}, set(), {}, {}
        lines = text.splitlines()
        k = 0
        while k < len(lines):
            l = lines[k]
            if l.startswith("define "):
                name = re.search(r"@([\w.$]+)\(", l).group(1)
                body = []
                k += 1
                while lines[k] != "}":
                    body.append(lines[k])
                    k += 1
                self.funcs[name] = (l, body)
            elif l.startswith("declare "):
                self.declared.add(re.search(r"@([\w.$]+)\(", l).group(1))
            elif l.startswith("@"):
                m = re.match(r"@([\w.$]+) = .*?(?:global|constant) (\S+)", l)
                if m:
                    self.globals[m.group(1)] = m.group(2)
            elif l.startswith("!"):
                m = re.match(r"(!\d+) = (.*)$", l)
                if m:
                    self.meta[m.group(1)] = m.group(2)
            k += 1

    def is_enum_type(self, ref, depth=0):
        """debug info 타입 참조가 (typedef·const 를 거쳐) enum 인가."""
        node = self.meta.get(ref, "")
        if depth > 8 or not node:
            return False
        if "DW_TAG_enumeration_type" in node:
            return True
        m = re.search(r"baseType: (!\d+)", node)
        return bool(m) and "DIDerivedType" in node and self.is_enum_type(m.group(1), depth + 1)


def parse_blocks(body):
    blocks, order, cur = {}, [], "entry"
    blocks[cur], order = [], [cur]
    for l in body:
        if not l.strip() or l.strip().startswith(";"):
            continue
        m = re.match(r'^("?[\w.$-]+"?):', l)
        if m:
            cur = m.group(1).strip('"')
            blocks.setdefault(cur, [])
            if cur not in order:
                order.append(cur)
            continue
        blocks[cur].append(re.sub(r",\s*![\w.]+ !\d+", "", l.strip()))
    if not blocks["entry"] and len(order) > 1 and order[0] == "entry":
        pass
    return blocks, [b for b in order if blocks[b] or b != "entry"]


def successors(insts):
    """종료 명령의 목표 블록. switch 는 여러 줄에 걸친다."""
    k = max([i for i, l in enumerate(insts) if l.startswith(("br ", "switch ", "ret", "unreachable",
                                                               "indirectbr"))] or [len(insts) - 1])
    t = " ".join(insts[k:]) if insts else ""
    return [x.strip('"') for x in re.findall(r"label %(\"?[\w.$-]+\"?)", t)]


def natural_loops(blocks, order):
    succ = {b: successors(blocks[b]) for b in order}
    preds = defaultdict(list)
    for b in order:
        for s in succ[b]:
            preds[s].append(b)
    visited, stack_set, back = set(), set(), []

    def dfs(b):
        visited.add(b)
        stack_set.add(b)
        for s in succ.get(b, []):
            if s in stack_set:
                back.append((b, s))
            elif s not in visited:
                dfs(s)
        stack_set.discard(b)
    sys.setrecursionlimit(10000)
    dfs(order[0])
    loops = {}
    for src, hdr in back:
        body, work = {hdr}, [src]
        while work:
            n = work.pop()
            if n in body:
                continue
            body.add(n)
            work += [p for p in preds[n] if p not in body]
        loops.setdefault(hdr, set()).update(body)
    return [(h, b) for h, b in loops.items()], succ


class FunctionCheck:
    def __init__(self, mod, name):
        self.mod, self.name = mod, name
        self.header, body = mod.funcs[name]
        self.blocks, self.order = parse_blocks(body)
        self.ir, self.aux, self.structural, self.notes = set(), set(), [], []
        self.allocas = {}                 # %이름 → 할당 타입
        self.defs = {}                    # %이름 → 명령 문자열

    def run(self):
        params = re.search(r"\((.*)\)", self.header).group(1)
        n_params = len([p for p in params.split(",") if p.strip()])
        for b in self.order:
            for l in self.blocks[b]:
                m = re.match(r"%([\w.\"$-]+) = (.*)$", l)
                if m:
                    self.defs[m.group(1).strip('"')] = m.group(2)
                    a = re.match(r"alloca (.+?), align", m.group(2))
                    if a:
                        self.allocas[m.group(1).strip('"')] = a.group(1)
        self.check_types(params)
        self.check_insts()
        user_vars = [n for n in self.allocas if n != "retval" and not n.endswith(".addr")]
        if len(user_vars) + n_params > spec.MAX_VARS:
            # v1 의 용량 판정은 prechecker 소스 텍스트 수(file_aux)뿐이다 (VariableChecker 는 동작하지 않음)
            self.notes.append(f"declared vars {len(user_vars) + n_params} > {spec.MAX_VARS}")
        loops, succ = natural_loops(self.blocks, self.order)
        hdrs = [h for h, _ in loops]
        if any(h2 in body and h2 != h for h, body in loops for h2 in hdrs):
            self.ir.add("nested_loop")
        self.check_debug_enum()
        return self

    # 타입 -------------------------------------------------------------------
    def check_types(self, params):
        rty = re.match(r"define [^@]*?(\S+) @", self.header).group(1)
        if FLOAT_RE.search(rty):
            self.ir.add("float")
        if rty.endswith("*"):
            self.ir.add("pointer")
        if "%struct." in rty:
            self.ir.add("struct")
        if "%union." in rty:
            self.ir.add("union")
        for n, t in self.allocas.items():
            if n.endswith(".addr"):
                continue                  # 매개변수 자체 (v1 TypeChecker 는 매개변수 타입을 보지 않는다)
            if FLOAT_RE.search(t):
                self.ir.add("float")
            if t.endswith("*"):
                self.ir.add("pointer")
            if t.startswith("%struct."):
                self.ir.add("struct")
            if t.startswith("%union."):
                self.ir.add("union")

    # 명령 -------------------------------------------------------------------
    def is_register_slot(self, ptr):
        """지역 스칼라 alloca (= v1.0 의 레지스터 변수) 인가."""
        return ptr.startswith("%") and self.allocas.get(ptr[1:].strip('"'), "") in ("i32", "i64", "i16", "i8")

    def loaded_from_memory(self, val, depth=0):
        """값이 메모리(전역·배열·포인터)에서 읽혔는가 — 지역 스칼라 읽기는 레지스터 값."""
        if depth > 6 or not val.startswith("%"):
            return False
        d = self.defs.get(val[1:].strip('"'), "")
        m = re.match(r"load [^,]+, [^,]+ (.+?)(?:, align \d+)?(?:, !.*)?$", d)
        if m:
            return not self.is_register_slot(m.group(1).strip())
        m = re.match(r"(?:sext|zext|trunc) \S+ (\S+) to", d)
        if m:
            return self.loaded_from_memory(m.group(1), depth + 1)
        m = re.match(r"(?:add|sub|mul|shl|ashr|lshr)(?: \w+)* \S+ (\S+), (\S+)", d)
        if m:
            return self.loaded_from_memory(m.group(1).rstrip(","), depth + 1) or \
                self.loaded_from_memory(m.group(2), depth + 1)
        return False

    def check_insts(self):
        for b in self.order:
            for l in self.blocks[b]:
                l = re.sub(r", !dbg !\d+", "", l)
                rhs = l.split(" = ", 1)[1] if re.match(r"%[\w.\"$-]+ = ", l) else l
                op = rhs.split()[0] if rhs.split() else ""
                if op in ("tail", "call", "musttail"):
                    m = re.search(r"@([\w.$]+)\(", rhs)
                    callee = m.group(1) if m else None
                    if callee is None:
                        self.ir.add("undefined_call")
                    elif callee.startswith("llvm."):
                        if callee.startswith(("llvm.dbg.", "llvm.lifetime.", "llvm.memset", "llvm.memcpy")):
                            continue
                        self.notes.append(f"intrinsic {callee}")
                    elif callee in spec.ALLOC:
                        self.ir.add("malloc")
                    continue
                if op == "switch":
                    self.ir.add("switch")
                elif op in INT_OPS_BAD:
                    ty = rhs.split()[1]
                    if ty != "i1":
                        self.ir.add("unsafe_op")
                elif op.startswith("f") and op in ("fadd", "fsub", "fmul", "fdiv", "frem", "fneg", "fcmp",
                                                   "fptosi", "sitofp", "fpext", "fptrunc"):
                    self.ir.add("float")
                elif op == "getelementptr":
                    m = re.match(r"getelementptr inbounds \[\d+ x [^\]]+\], [^,]+, i64 0, i64 (\S+)$", rhs)
                    if m and self.loaded_from_memory(m.group(1)):
                        self.ir.add("double_idx")
                    m = re.match(r"getelementptr inbounds (%struct\.[\w.]+), \S+ (%[\w.]+),", rhs)
                    if m and not m.group(2)[1:] in self.allocas and self.loaded_from_memory(m.group(2)):
                        self.ir.add("ptr_chain")
                elif op == "store":
                    m = re.match(r"store (\S+) (.+?), (\S+) (.+?)(?:, align \d+)?$", rhs)
                    if not m:
                        continue
                    ptr = m.group(4).strip()
                    if FLOAT_RE.search(m.group(1)):
                        self.ir.add("float")
                    if ptr.startswith("@") and ptr[1:] in self.mod.globals:
                        self.ir.add("global_write")
                    elif re.match(r"getelementptr inbounds \(\[\d+ x [^\]]+\], [^@]*@[\w.$]+, i64 0, i64 \d+\)", ptr):
                        self.ir.add("global_write")
                    elif ptr.startswith("%") and ptr[1:] in self.defs and \
                            re.match(r"getelementptr inbounds \[\d+ x [^\]]+\], \S+ @[\w.$]+, i64 0, i64 -?\d+$",
                                     self.defs[ptr[1:]]):
                        self.ir.add("global_write")
                elif FLOAT_RE.search(rhs.split(",")[0]) and op in ("load", "alloca"):
                    self.ir.add("float")

    # debug info (aux) -------------------------------------------------------
    def check_debug_enum(self):
        for b in self.order:
            for l in self.blocks[b]:
                m = re.search(r"call void @llvm\.dbg\.declare\(metadata [^,]+, metadata (!\d+)", l)
                if m:
                    node = self.mod.meta.get(m.group(1), "")
                    t = re.search(r"type: (!\d+)", node)
                    if t and self.mod.is_enum_type(t.group(1)):
                        self.aux.add("enum")


def call_graph_checks(mod, target):
    """StructureChecker 와 같은 순회: 재귀, 깊이, 본문 없는 호출."""
    cats = set()

    def callees(f):
        out = []
        for l in mod.funcs[f][1]:
            m = re.search(r"call [^@]*@([\w.$]+)\(", l)
            if m and not m.group(1).startswith("llvm."):
                out.append(m.group(1))
        return out

    def visit(f, stack):
        if f in stack:
            cats.add("recursion")
            return False
        if len(stack) >= spec.MAX_CALL_DEPTH:
            cats.add("call_depth")
            return False
        stack.append(f)
        for c in callees(f):
            if c in spec.IGNORED:
                continue
            if c in mod.funcs:
                if not visit(c, stack):
                    return False
            else:
                cats.add("undefined_call")
        stack.pop()
        return True
    visit(target, [])
    return cats


def main_targets(mod):
    out = []
    for l in mod.funcs.get("main", ("", []))[1]:
        m = re.search(r"call [^@]*@([\w.$]+)\(", l)
        if m and m.group(1) in mod.funcs and m.group(1) not in spec.MAIN_IGNORED and m.group(1) not in out:
            out.append(m.group(1))
    return out


def check(src, extra=()):
    try:
        text = emit(src, extra)
        mod, ssa = Module(text), mem2reg(text)
    except RuntimeError as e:
        return {"targets": [], "functions": {}, "file_aux": [], "error": str(e)}
    _, pre = precheck(src)
    file_aux = sorted({"goto" if "goto" in e else "varcount" for e in pre})
    functions = {}
    targets = main_targets(mod)
    for t in targets:
        fc = FunctionCheck(mod, t).run()
        fc.ir |= call_graph_checks(mod, t)
        if not fc.ir:
            g = generation_check(ssa, mod, t)
            fc.structural = [g] if g else []
        functions[t] = {"ir": sorted(fc.ir), "aux": sorted(fc.aux - fc.ir),
                        "structural": [] if fc.ir else fc.structural, "notes": fc.notes}
    return {"targets": targets, "functions": functions, "file_aux": file_aux, "error": None}


if __name__ == "__main__":
    import json
    print(json.dumps(check(sys.argv[1]), indent=1))
