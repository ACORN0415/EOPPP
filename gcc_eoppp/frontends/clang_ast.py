"""
clang_ast.py — clang-14 -ast-dump=json → 2.0 IR (구조적 lowering, GCC 플러그인 없이).

  입력     clang-14 -Xclang -ast-dump=json -fsyntax-only. 진단 오류가 있으면 거부.
           메인 파일의 선언만 본다 (loc 에 includedFrom 이 있으면 헤더).
  변수     VarDecl id 마다 IR 이름 하나. 함수 안에서 이름이 유일하면 원래 이름(i), 가려진
           두 번째부터 i.v1, i.v2 … 임시값은 t.N.
  제어     if/for/while/do/break/continue/goto 를 블록으로 직접 내린다. && || ! 는 조건에서만
           단락 분기로. 두 피연산자가 상수인 비교는 접는다 (GCC cleanup_tree_cfg 와 같게).
  배열     전역(정적 저장) int 배열의 a[i] → load/store, 인덱스는 변수 그대로.
  문장     i++ / i += 1 / i = i + 1 → add i, i, 1 하나 (streams.py S4 가 요구하는 모양).
  거부     lower.py(GCC)와 같은 수용 규칙: int 32비트 부호 스칼라만, 전역 스칼라·포인터·나눗셈·
           비트 연산·값으로 쓰인 비교·switch·?:·본문 없는 함수 호출·초기화 안 된 지역 변수 읽기.
           GCC 처럼 쓰이지 않는 지원 밖 타입의 선언(초기화 없음)은 문제 삼지 않는다.
"""

import json
import re
import subprocess

from v2.backend import V2Error
from v2.ir import CMP, wrap32, instr_reads, term_reads
from .cfg import cleanup

IGNORED_FUNCS = ['printf', '__printf_chk', 'clock', 'time', 'fprintf']
CLANG = "clang-14"

ARITH = {"+": "add", "-": "sub", "*": "mul", "<<": "shl", ">>": "shr"}
CMPS = {"<", "<=", ">", ">=", "==", "!="}
TRANSPARENT = {"LValueToRValue", "NoOp", "ArrayToPointerDecay", "FunctionToPointerDecay"}
FOLD = {"add": lambda a, b: a + b, "sub": lambda a, b: a - b, "mul": lambda a, b: a * b,
        "shl": lambda a, b: a << b, "shr": lambda a, b: a >> b}


def _qt(n):
    t = n.get("type") or {}
    return t.get("desugaredQualType", t.get("qualType", "?"))


def _is_int(q):
    return q in ("int", "const int")


def _array_size(q):
    m = re.fullmatch(r"(?:const )?int\[(\d+)\]", q)
    return int(m.group(1)) if m else None


def _in_main_file(node):
    loc = node.get("loc") or {}
    return bool(loc) and "includedFrom" not in json.dumps(loc)


def _walk(n):
    if isinstance(n, dict):
        yield n
        for c in n.get("inner", []):
            yield from _walk(c)


class Program:
    def __init__(self, src):
        with open(src, "rb") as f:
            self.src = f.read()
        p = subprocess.run([CLANG, "-Xclang", "-ast-dump=json", "-fsyntax-only", src],
                           capture_output=True, text=True)
        if p.returncode:
            err = next((l for l in p.stderr.splitlines() if "error" in l), p.stderr.strip()[:200])
            raise V2Error(f"(clang): {err}")
        tu = json.loads(p.stdout)
        self.funcs, self.globals = {}, {}           # 이름 → FunctionDecl(본문) / id → VarDecl
        by_name = {}
        for n in tu.get("inner", []):
            if not _in_main_file(n):
                continue
            if n["kind"] == "FunctionDecl" and any(c.get("kind") == "CompoundStmt"
                                                   for c in n.get("inner", [])):
                self.funcs[n["name"]] = n
            elif n["kind"] == "VarDecl":
                self.globals[n["id"]] = n
                by_name.setdefault(n["name"], []).append(n)
        # 같은 전역의 여러 선언(extern / 잠정 정의) → 초기값이 있는 정의
        self.defn = {i: next((d for d in by_name[g["name"]] if d.get("init")), by_name[g["name"]][-1])
                     for i, g in self.globals.items()}

    def snippet(self, node):
        if isinstance(node, str):
            return node
        r = node.get("range") or {}
        b, e = r.get("begin", {}), r.get("end", {})
        b, e = b.get("expansionLoc", b), e.get("expansionLoc", e)
        if "offset" not in b or "offset" not in e:
            return node.get("kind", "?")
        s = self.src[b["offset"]:e["offset"] + e.get("tokLen", 0)].decode("utf-8", "replace")
        s = " ".join(s.split())
        return s if len(s) <= 80 else s[:77] + "..."

    def main_targets(self):
        """main() 이 부르는 본문 있는 사용자 함수 (평가 순서: 인자 먼저)."""
        out = []

        def visit(n):
            if not isinstance(n, dict):
                return
            for c in n.get("inner", []):
                visit(c)
            if n.get("kind") == "CallExpr":
                ref = _strip_simple(n["inner"][0])
                name = ref.get("referencedDecl", {}).get("name")
                if name in self.funcs and name not in IGNORED_FUNCS and name not in out:
                    out.append(name)
        if "main" in self.funcs:
            visit(self.funcs["main"])
        return out


def _strip_simple(n):
    while n.get("kind") in ("ParenExpr", "ImplicitCastExpr", "CStyleCastExpr") and n.get("inner"):
        n = n["inner"][0]
    return n


def _const(n):
    """정수 상수식이면 값 (GCC fold 처럼), 아니면 None."""
    k = n.get("kind")
    if k in ("IntegerLiteral", "CharacterLiteral"):
        return int(n["value"])
    if k == "ConstantExpr" and "value" in n:
        return int(n["value"])
    if k in ("ParenExpr", "ImplicitCastExpr", "CStyleCastExpr", "ConstantExpr"):
        if k.endswith("CastExpr") and n.get("castKind") not in TRANSPARENT | {"IntegralCast"}:
            return None
        v = _const(n["inner"][0])
        return wrap32(v) if v is not None and _is_int(_qt(n)) else v
    if k == "UnaryOperator" and n["opcode"] in "+-":
        v = _const(n["inner"][0])
        return None if v is None else (v if n["opcode"] == "+" else -v)
    if k == "BinaryOperator" and n["opcode"] in ("+", "-", "*"):
        a, b = _const(n["inner"][0]), _const(n["inner"][1])
        return None if a is None or b is None else FOLD[ARITH[n["opcode"]]](a, b)
    return None


class FuncLowerer:
    def __init__(self, prog, fdecl):
        self.prog, self.fd = prog, fdecl
        self.fname = fdecl["name"]
        self.blocks, self.cur, self.nblk, self.ntmp = {}, None, 0, 0
        self.names, self.locals, self.bad = {}, set(), {}   # decl id → IR 이름 / 지원 밖 지역 선언
        self.static_arrays = {}                              # 정적 지역 배열 (GCC 처럼 전역 취급)
        self.loops, self.labels = [], {}
        self.arrays, self.calls = {}, set()

    def fail(self, node, why):
        raise V2Error(f"{self.fname}: {why}: '{self.prog.snippet(node)}'")

    def fail_type(self, node, q):
        self.fail(node, f"type '{q}' is not supported in the 2.0 general path (32-bit signed int only)")

    # ------------------------------------------------------------ 블록
    def new_block(self):
        self.nblk += 1
        return f"B{self.nblk}"

    def start(self, name):
        if self.cur is not None:
            self.jump(name)
        self.cur = {"name": name, "instrs": [], "term": None}
        self.blocks[name] = self.cur

    def ensure(self):
        if self.cur is None:                                # 도달 불가 코드: 버릴 새 블록
            self.start(self.new_block())

    def emit(self, ins):
        self.ensure()
        self.cur["instrs"].append(ins)

    def end(self, term):
        if self.cur is not None:
            self.cur["term"] = term
            self.cur = None

    def jump(self, target):
        self.end({"kind": "jump", "target": target})

    def tmp(self):
        self.ntmp += 1
        return f"t.{self.ntmp}"

    # ------------------------------------------------------------ 이름
    def _assign_names(self):
        decls = [n for n in _walk(self.fd) if n.get("kind") in ("ParmVarDecl", "VarDecl")
                 and n.get("storageClass") not in ("static", "extern")]
        seen = {}
        for d in decls:
            k = seen.get(d["name"], 0)
            seen[d["name"]] = k + 1
            self.names[d["id"]] = d["name"] if k == 0 else f"{d['name']}.v{k}"

    # ------------------------------------------------------------ 식
    def strip(self, n):
        while True:
            k = n.get("kind")
            if k == "ParenExpr":
                n = n["inner"][0]
            elif k in ("ImplicitCastExpr", "CStyleCastExpr"):
                ck, sub = n.get("castKind"), n["inner"][0]
                if ck in TRANSPARENT:
                    n = sub
                elif ck == "IntegralCast" and _is_int(_qt(n)) and _is_int(_qt(sub)):
                    n = sub
                elif ck == "IntegralCast" and _is_int(_qt(n)) and _const(sub) is not None:
                    return {"kind": "IntegerLiteral", "value": str(wrap32(_const(sub))),
                            "type": {"qualType": "int"}, "range": n.get("range")}
                elif ck == "IntegralCast":
                    self.fail_type(n, _qt(sub) if _is_int(_qt(n)) else _qt(n))
                else:
                    self.fail(n, f"cast {ck} is not supported")
            else:
                return n

    def var_of(self, ref):
        """DeclRefExpr → 지역 변수 IR 이름 (아니면 거부)."""
        d = ref["referencedDecl"]
        if d["id"] in self.names:
            return self.names[d["id"]]
        if d["id"] in self.bad:
            self.fail(ref, self.bad[d["id"]])
        if d["kind"] == "EnumConstantDecl":
            self.fail(ref, "enum constants are not supported")
        if d["kind"] == "VarDecl":
            self.fail(ref, "global scalars / static variables are not supported")
        self.fail(ref, f"reference to {d['kind']} is not supported")

    def array_ref(self, n):
        """ArraySubscriptExpr → (배열 이름, 인덱스 피연산자)."""
        base = self.strip(n["inner"][0])
        if base.get("kind") != "DeclRefExpr":
            self.fail(n, "only global (static storage) arrays can be streamed")
        rid = base["referencedDecl"]["id"]
        decl = self.static_arrays.get(rid) or self.prog.defn.get(rid)
        if decl is None:
            self.fail(n, self.bad.get(rid, "only global (static storage) arrays can be streamed"))
        size = _array_size(_qt(decl))
        if size is None:
            self.fail(n, f"array type '{_qt(decl)}' is not a 1-D 32-bit signed int array")
        name = decl["name"]
        if name not in self.arrays:
            init = [0] * size
            il = next((c for c in decl.get("inner", []) if c.get("kind") == "InitListExpr"), None)
            if decl.get("init") and il is None:
                self.fail(n, "array initializer is not an integer constant")
            if il is not None:
                elems = il.get("inner") or il.get("array_filler", [])[1:]
                for k, e in enumerate(elems):
                    if e.get("kind") == "ImplicitValueInitExpr":
                        continue
                    v = _const(e)
                    if v is None or k >= size:
                        self.fail(n, "array initializer is not an integer constant")
                    init[k] = wrap32(v)
            self.arrays[name] = {"size": size, "init": init}
        return name, self.value(n["inner"][1])

    def check_int(self, n):
        if not _is_int(_qt(n)):
            self.fail_type(n, _qt(n))

    def value(self, n, dst=None):
        """식의 값 → 피연산자. dst 가 있으면 마지막 명령을 dst 에 바로 쓸 수 있다."""
        n = self.strip(n)
        k = n.get("kind")
        if k in ("IntegerLiteral", "CharacterLiteral"):
            if k == "IntegerLiteral":
                self.check_int(n)
            return ("const", wrap32(int(n["value"])))
        self.check_int(n)
        if k == "DeclRefExpr":
            return ("var", self.var_of(n))
        if k == "ArraySubscriptExpr":
            arr, idx = self.array_ref(n)
            d = dst or self.tmp()
            self.emit({"op": "load", "dst": d, "array": arr, "index": idx})
            return ("var", d)
        if k == "CallExpr":
            return self.call(n, dst or self.tmp())
        if k == "UnaryOperator":
            return self.unary(n, dst, True)
        if k == "CompoundAssignOperator":
            return self.compound(n)
        if k == "BinaryOperator":
            op = n["opcode"]
            a, b = n["inner"]
            if op == "=":
                return self.assign(a, b)
            if op == ",":
                self.effect(a)
                return self.value(b, dst)
            if op in CMPS or op in ("&&", "||"):
                self.fail(n, "comparison used as a value")
            if op not in ARITH:
                self.fail(n, f"operation '{op}' has no 2.0 lowering")
            return self.arith(ARITH[op], self.value(a), self.value(b), dst)
        if k == "ConditionalOperator":
            self.fail(n, "conditional expression used as a value")
        self.fail(n, f"expression {k} is not supported")

    def arith(self, op, a, b, dst=None):
        if a[0] == b[0] == "const" and (op not in ("shl", "shr") or 0 <= b[1] < 32):
            return ("const", wrap32(FOLD[op](a[1], b[1])))
        d = dst or self.tmp()
        self.emit({"op": op, "dst": d, "a": a, "b": b})
        return ("var", d)

    def lvalue(self, n):
        """→ ("var", 이름) | ("arr", 배열, 인덱스)"""
        n = self.strip(n)
        self.check_int(n)
        if n.get("kind") == "DeclRefExpr":
            return ("var", self.var_of(n))
        if n.get("kind") == "ArraySubscriptExpr":
            return ("arr",) + self.array_ref(n)
        self.fail(n, f"assignment target {n.get('kind')} is not supported")

    def assign(self, lhs, rhs):
        lv = self.lvalue(lhs)
        if lv[0] == "var":
            v = self.value(rhs, lv[1])
            if v != ("var", lv[1]):
                self.emit({"op": "copy", "dst": lv[1], "a": v})
            return ("var", lv[1])
        v = self.value(rhs)
        self.emit({"op": "store", "array": lv[1], "index": lv[2], "a": v})
        return v

    def update(self, lv, op, b):
        """lv = lv op b → (이전 값, 새 값)"""
        if lv[0] == "var":
            old = ("var", lv[1])
            self.emit({"op": op, "dst": lv[1], "a": old, "b": b})
            return old, old
        t = self.tmp()
        self.emit({"op": "load", "dst": t, "array": lv[1], "index": lv[2]})
        new = self.arith(op, ("var", t), b)
        self.emit({"op": "store", "array": lv[1], "index": lv[2], "a": new})
        return ("var", t), new

    def compound(self, n):
        op = ARITH.get(n["opcode"][:-1])
        if op is None:
            self.fail(n, f"operation '{n['opcode']}' has no 2.0 lowering")
        for key in ("computeLHSType", "computeResultType"):
            q = n[key].get("desugaredQualType", n[key]["qualType"])
            if not _is_int(q):
                self.fail_type(n, q)
        lv = self.lvalue(n["inner"][0])
        return self.update(lv, op, self.value(n["inner"][1]))[1]

    def unary(self, n, dst, want):
        op = n["opcode"]
        if op == "-":
            return self.arith("sub", ("const", 0), self.value(n["inner"][0]), dst)
        if op == "+":
            return self.value(n["inner"][0], dst)
        if op in ("++", "--"):
            lv = self.lvalue(n["inner"][0])
            step = "add" if op == "++" else "sub"
            if want and n.get("isPostfix") and lv[0] == "var":
                t = self.tmp()                              # 값으로 쓰인 후위: 이전 값 보존
                self.emit({"op": "copy", "dst": t, "a": ("var", lv[1])})
                self.update(lv, step, ("const", 1))
                return ("var", t)
            old, new = self.update(lv, step, ("const", 1))
            return old if n.get("isPostfix") else new
        if op == "!":
            self.fail(n, "comparison used as a value")
        if op == "~":
            self.fail(n, "operation '~' has no 2.0 lowering")
        self.fail(n, f"unary '{op}' (pointer) is not supported")

    def call(self, n, dst):
        ref = self.strip(n["inner"][0])
        name = ref.get("referencedDecl", {}).get("name") if ref.get("kind") == "DeclRefExpr" else None
        args = n["inner"][1:]
        if name in IGNORED_FUNCS:
            if dst is not None:
                self.fail(n, "return value of an ignored external call is not supported")
            for a in args:                                  # 인자의 부수 효과·읽기는 남긴다
                if _strip_simple(a).get("kind") != "StringLiteral":
                    self.value(a)
            return None
        if name not in self.prog.funcs:
            self.fail(n, "call to a function without a body")
        vals = [self.value(a) for a in args]
        self.calls.add(name)
        self.emit({"op": "call", "dst": dst, "func": name, "args": vals})
        return ("var", dst) if dst else None

    def effect(self, n):
        """문장으로 쓰인 식 (값은 버린다)."""
        while n.get("kind") in ("ParenExpr",) or n.get("castKind") == "ToVoid":
            n = n["inner"][0]
        k = n.get("kind")
        if k == "CallExpr":
            self.call(n, None)
        elif k == "BinaryOperator" and n["opcode"] == "=":
            self.assign(*n["inner"])
        elif k == "BinaryOperator" and n["opcode"] == ",":
            self.effect(n["inner"][0])
            self.effect(n["inner"][1])
        elif k == "UnaryOperator" and n["opcode"] in ("++", "--"):
            self.check_int(n)
            self.unary(n, None, False)
        else:
            self.value(n)

    # ------------------------------------------------------------ 조건
    def cond(self, n, t, f):
        n = self.strip(n)
        k, op = n.get("kind"), n.get("opcode")
        if k == "BinaryOperator" and op in ("&&", "||"):
            m = self.new_block()
            self.cond(n["inner"][0], m, f) if op == "&&" else self.cond(n["inner"][0], t, m)
            self.start(m)
            return self.cond(n["inner"][1], t, f)
        if k == "UnaryOperator" and op == "!":
            return self.cond(n["inner"][0], f, t)
        if k == "BinaryOperator" and op in CMPS:
            a, b = self.value(n["inner"][0]), self.value(n["inner"][1])
            return self.branch(op, a, b, t, f)
        if k == "ConditionalOperator":
            self.fail(n, "conditional expression is not supported")
        return self.branch("!=", self.value(n), ("const", 0), t, f)

    def branch(self, cmp, a, b, t, f):
        self.ensure()
        if a[0] == b[0] == "const":                         # 상수 조건은 접는다
            return self.jump(t if CMP[cmp](a[1], b[1]) else f)
        self.end({"kind": "br", "cmp": cmp, "a": a, "b": b, "t": t, "f": f})

    # ------------------------------------------------------------ 문장
    def decl(self, d):
        q, did = _qt(d), d["id"]
        init = next((c for c in d.get("inner", []) if "kind" in c), None) if d.get("init") else None
        if d.get("storageClass") == "static":
            if _array_size(q) is not None:
                self.static_arrays[did] = d
            else:
                self.bad[did] = "global scalars / static variables are not supported"
            return
        if d.get("storageClass") == "extern":
            self.bad[did] = "extern local declarations are not supported"
            return
        if not _is_int(q):
            why = ("only global (static storage) arrays can be streamed" if "[" in q else
                   f"type '{q}' is not supported in the 2.0 general path (32-bit signed int only)")
            if init is not None:
                self.fail(d, why)
            self.bad[did] = why
            self.names.pop(did, None)
            return
        self.locals.add(self.names[did])
        if init is not None:
            self.assign({"kind": "DeclRefExpr", "type": d["type"], "range": d.get("range"),
                         "referencedDecl": {"id": did, "kind": "VarDecl", "name": d["name"]}}, init)

    def stmt(self, n):
        k = n.get("kind")
        inner = n.get("inner", [])
        if k is None or k == "NullStmt":
            return
        if k == "CompoundStmt":
            for c in inner:
                self.stmt(c)
        elif k == "DeclStmt":
            for d in inner:
                if d.get("kind") == "VarDecl":
                    self.decl(d)
        elif k == "IfStmt":
            if n.get("hasInit") or n.get("hasVar"):
                self.fail(n, "if with declaration")
            t, x = self.new_block(), self.new_block()
            f = self.new_block() if n.get("hasElse") else x
            self.cond(inner[0], t, f)
            self.start(t)
            self.stmt(inner[1])
            self.jump(x)
            if n.get("hasElse"):
                self.start(f)
                self.stmt(inner[2])
                self.jump(x)
            self.start(x)
        elif k == "WhileStmt":
            h, b, x = self.new_block(), self.new_block(), self.new_block()
            self.start(h)
            self.cond(inner[-2], b, x)
            self.loop(b, inner[-1], x, h)
            self.jump(h)
            self.start(x)
        elif k == "DoStmt":
            b, c, x = self.new_block(), self.new_block(), self.new_block()
            self.loop(b, inner[0], x, c)
            self.start(c)
            self.cond(inner[1], b, x)
            self.start(x)
        elif k == "ForStmt":
            init, _, cnd, inc, body = inner
            self.stmt(init)
            h, b, c, x = (self.new_block() for _ in range(4))
            self.start(h)
            if cnd.get("kind"):
                self.cond(cnd, b, x)
            else:
                self.jump(b)
            self.loop(b, body, x, c)
            self.start(c)
            if inc.get("kind"):
                self.effect(inc)
            self.jump(h)
            self.start(x)
        elif k in ("BreakStmt", "ContinueStmt"):
            self.ensure()
            self.jump(self.loops[-1][0 if k == "BreakStmt" else 1])
        elif k == "ReturnStmt":
            v = self.value(inner[0]) if inner else None
            self.ensure()
            self.end({"kind": "ret", "val": v})
        elif k == "LabelStmt":
            self.start(self.label(n["declId"]))
            self.stmt(inner[0])
        elif k == "GotoStmt":
            self.ensure()
            self.jump(self.label(n["targetLabelDeclId"]))
        elif k == "SwitchStmt":
            self.fail(n, "switch statement")
        elif k.endswith("Stmt") and k not in ("StmtExpr",):
            self.fail(n, f"statement {k} is not supported")
        else:
            self.effect(n)

    def loop(self, b, body, brk, cont):
        self.start(b)
        self.loops.append((brk, cont))
        self.stmt(body)
        self.loops.pop()

    def label(self, decl_id):
        if decl_id not in self.labels:
            self.labels[decl_id] = self.new_block()
        return self.labels[decl_id]

    # ------------------------------------------------------------ 함수
    def lower(self):
        fd = self.fd
        ret = fd["type"].get("desugaredQualType", fd["type"]["qualType"]).split("(")[0].strip()
        if ret != "void" and not _is_int(ret):
            self.fail(fd, f"return type '{ret}' is not int")
        self._assign_names()
        params = []
        for p in fd.get("inner", []):
            if p.get("kind") == "ParmVarDecl":
                if not _is_int(_qt(p)):
                    self.fail(p, f"parameter type '{_qt(p)}' is not int")
                params.append(self.names[p["id"]])
        entry = self.new_block()
        self.start(entry)
        self.stmt(next(c for c in fd["inner"] if c.get("kind") == "CompoundStmt"))
        # 함수 끝에 닿으면 ret None — int 함수도 GCC GIMPLE 처럼 값 없는 return 으로 받는다
        self.end({"kind": "ret", "val": None})
        fn = cleanup({"name": self.fname, "params": params, "entry": entry,
                      "blocks": list(self.blocks.values()), "arrays": self.arrays,
                      "calls": sorted(self.calls)})
        self.check_uninit(fn)
        return fn

    def check_uninit(self, fn):
        """지역 변수 읽기에 정의 없이 닿는 경로가 있으면 거부 (GCC: 비매개변수 SSA 기본 정의)."""
        blocks = {b["name"]: b for b in fn["blocks"]}
        preds = {n: [] for n in blocks}
        for b in fn["blocks"]:
            t = b["term"]
            for s in ([t["target"]] if t["kind"] == "jump" else
                      [t["t"], t["f"]] if t["kind"] == "br" else []):
                preds[s].append(b["name"])
        defs = {n: {i["dst"] for i in b["instrs"] if i.get("dst")} for n, b in blocks.items()}
        out = {n: set(self.locals) for n in blocks}
        changed = True
        while changed:
            changed = False
            for n in blocks:
                inn = set() if n == fn["entry"] else set.intersection(*[out[p] for p in preds[n]]) \
                    if preds[n] else set()
                o = inn | defs[n]
                if o != out[n]:
                    out[n], changed = o, True
        for n, b in blocks.items():
            have = set() if n == fn["entry"] or not preds[n] else \
                set.intersection(*[out[p] for p in preds[n]])
            for ins in b["instrs"]:
                for v in instr_reads(ins):
                    if v in self.locals and v not in have:
                        self.fail(v, "reads an uninitialized variable")
                if ins.get("dst"):
                    have.add(ins["dst"])
            for v in term_reads(b["term"]):
                if v in self.locals and v not in have:
                    self.fail(v, "reads an uninitialized variable")


def lower_program(src_path):
    """→ (targets, library). 거부 시 V2Error."""
    prog = Program(src_path)
    targets = prog.main_targets()
    library, todo = {}, list(targets)
    while todo:
        name = todo.pop(0)
        if name not in library:
            library[name] = FuncLowerer(prog, prog.funcs[name]).lower()
            todo += library[name]["calls"]
    return targets, library
