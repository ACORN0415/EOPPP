"""
ast_cfg.py — Clang AST(JSON) 함수 본문을 GCC -O0 GIMPLE 모양의 간이 CFG 로 낮춘다 (생성 단계 조건 이식용).

  ConstEval   GCC 프런트엔드가 접는 정수 상수식 (리터럴, sizeof, enum, const 전역 스칼라/배열 원소,
              같은 변수끼리의 비교 x>x 등). 죽은 분기(if(0), while(0)) 판정에도 쓴다.
  lower()     문장 → 기본 블록. 식은 3-주소 문장으로 펼친다: 최상위 연산은 대입 좌변에 직접,
              하위 식은 임시값(tmp)에. 조건은 GimpleCond 처럼 비교 하나씩 (&&, ||, ?: 는 분기).
              for/while = 헤더 검사(초기화; goto 헤더; 몸체; 증가; 헤더: 조건), do = 꼬리 검사.
              return 은 공유 반환 블록으로 간다 (값은 RET 임시값).

연산수(operand): ('c', 값) | ('v', id, 이름) | ('t', 번호) | ('m', 종류, 이름, 인덱스 연산수, 전역?)
  메모리 종류: array (ArrayRef) / deref (MemRef) / member (ComponentRef) / global (전역·static 스칼라)
문장: {'k':'as','lhs':L,'op':연산,'rhs':[...]} / {'k':'cond','op':비교,'a','b'} / {'k':'call','name','lhs'}
      / {'k':'ret','v':연산수|None}
대입 연산: const, copy, cast, neg, load, addr, other, 이항 연산 기호 (+ - * << >> / % & | ^ ~ 와 비교)
"""
import re

from ast_check import kids, strip, qtype, WRAPPERS

CMPS = {"<", "<=", ">", ">=", "==", "!="}
SWAP = {"<": ">", "<=": ">=", ">": "<", ">=": "<=", "==": "==", "!=": "!="}
ARITH = {"+", "-", "*", "/", "%", "<<", ">>", "&", "|", "^"}
SIZES = {"char": 1, "signed char": 1, "unsigned char": 1, "_Bool": 1, "short": 2, "unsigned short": 2,
         "int": 4, "unsigned int": 4, "long": 8, "unsigned long": 8, "long long": 8,
         "unsigned long long": 8, "float": 4, "double": 8, "long double": 16}


# ---------------------------------------------------------------- 상수 접기
class ConstEval:
    def __init__(self, tu_decls):
        self.enums, self.cglob = {}, {}
        for d in tu_decls:
            if d.get("kind") == "EnumDecl":
                nxt = 0
                for c in kids(d):
                    if c.get("kind") == "EnumConstantDecl":
                        if kids(c):
                            nxt = self.value(kids(c)[0])
                        self.enums[c["id"]] = nxt
                        nxt = None if nxt is None else nxt + 1
            elif d.get("kind") == "VarDecl" and kids(d) and \
                    re.match(r"\s*const\b", d.get("type", {}).get("qualType", "")) and \
                    "volatile" not in d["type"]["qualType"]:
                self.cglob[d["id"]] = kids(d)[0]

    @staticmethod
    def sizeof(t):
        t = re.sub(r"\b(const|volatile|signed(?= ))\b", "", t).replace(" int", "").strip() or "int"
        t = re.sub(r"\s+", " ", t)
        m = re.match(r"(.*)\[(\d+)\]$", t)
        if m:
            s = ConstEval.sizeof(m.group(1))
            return None if s is None else s * int(m.group(2))
        return 8 if t.endswith("*") else SIZES.get(t, SIZES.get(t + " int"))

    def elem(self, init, i):
        """const 전역 배열 초기값의 i 번째 원소."""
        if init.get("kind") != "InitListExpr":
            return None
        if "array_filler" in init:
            elems, filler = init["array_filler"][1:], init["array_filler"][0]
        else:
            elems, filler = kids(init), None
        if 0 <= i < len(elems):
            return self.value(elems[i])
        return 0 if filler is not None and filler.get("kind") == "ImplicitValueInitExpr" else None

    def value(self, e):
        """정수 상수면 값, 아니면 None."""
        e = strip(e, WRAPPERS | {"CStyleCastExpr"})
        if not e:
            return None
        k = e.get("kind")
        if k == "ConstantExpr" and "value" in e:
            return int(e["value"])
        if k in ("IntegerLiteral", "CharacterLiteral"):
            return int(e["value"])
        if k == "UnaryExprOrTypeTraitExpr" and e.get("name") == "sizeof":
            t = e["argType"]["qualType"] if "argType" in e else qtype(kids(e)[0]) if kids(e) else ""
            return self.sizeof(t)
        if k == "DeclRefExpr":
            d = e["referencedDecl"]
            if d.get("kind") == "EnumConstantDecl":
                return self.enums.get(d["id"])
            if d["id"] in self.cglob and "[" not in d.get("type", {}).get("qualType", "["):
                return self.value(self.cglob[d["id"]])
            return None
        if k == "ArraySubscriptExpr":
            b = strip(kids(e)[0], WRAPPERS)
            i = self.value(kids(e)[1])
            if b.get("kind") == "DeclRefExpr" and b["referencedDecl"]["id"] in self.cglob and i is not None:
                return self.elem(self.cglob[b["referencedDecl"]["id"]], i)
            return None
        if k == "UnaryOperator" and e["opcode"] in ("-", "+", "!", "~"):
            v = self.value(kids(e)[0])
            return None if v is None else {"-": -v if v is not None else 0, "+": v, "!": int(not v), "~": ~v}[e["opcode"]]
        if k == "ConditionalOperator":
            c = self.value(kids(e)[0])
            return None if c is None else self.value(kids(e)[1] if c else kids(e)[2])
        if k == "BinaryOperator":
            op, (l, r) = e["opcode"], kids(e)[:2]
            if op in CMPS | {"-"} and same(l, r):
                return {"<": 0, ">": 0, "!=": 0, "-": 0, "<=": 1, ">=": 1, "==": 1}[op]
            a = self.value(l)
            if op == "&&" and a == 0 or op == "||" and a not in (None, 0):
                return int(op == "||")
            b = self.value(r)
            if a is None or b is None:
                return None
            if op in ("/", "%") and b == 0 or op in ("<<", ">>") and not 0 <= b < 64:
                return None
            f = {"+": a + b, "-": a - b, "*": a * b, "<": a < b, "<=": a <= b, ">": a > b, ">=": a >= b,
                 "==": a == b, "!=": a != b, "&": a & b, "|": a | b, "^": a ^ b, "&&": bool(a and b),
                 "||": bool(a or b)}
            if op in f:
                return int(f[op])
            if op in ("<<", ">>"):
                return a << b if op == "<<" else a >> b
            if op in ("/", "%"):
                q = abs(a) // abs(b) * (1 if (a >= 0) == (b >= 0) else -1)
                return q if op == "/" else a - q * b
        return None


def same(a, b):
    """부수효과 없는 같은 변수 (GCC fold 의 operand_equal_p 경우)."""
    a, b = strip(a, WRAPPERS), strip(b, WRAPPERS)
    return a.get("kind") == b.get("kind") == "DeclRefExpr" and \
        a["referencedDecl"]["id"] == b["referencedDecl"]["id"] and \
        a["referencedDecl"].get("kind") in ("VarDecl", "ParmVarDecl") and \
        "volatile" not in a.get("type", {}).get("qualType", "")


def dead_nodes(body, ce):
    """GCC 가 -O0 에서도 지우는 코드: 상수 조건의 죽은 분기, 상수 거짓 while/for 몸체,
    같은 복합문 안 return/break/continue 뒤 문장. 노드 id() 집합."""
    dead = set()

    def kill(n):
        for x in walk_all(n):
            dead.add(id(x))

    def visit(n):
        k = n.get("kind")
        if k == "IfStmt":
            c, inner = ce.value(n["inner"][0]), n["inner"]
            if c is not None:
                if c:
                    kill(inner[2]) if len(inner) > 2 else None
                else:
                    kill(inner[1])
        elif k in ("WhileStmt", "ForStmt"):
            cond = n["inner"][0] if k == "WhileStmt" else n["inner"][2]
            if cond and ce.value(cond) == 0:
                kill(n["inner"][-1])
        elif k == "CompoundStmt":
            stop = False
            for c in kids(n):
                if stop and c.get("kind") not in ("LabelStmt", "CaseStmt", "DefaultStmt"):
                    kill(c)
                stop = stop or c.get("kind") in ("ReturnStmt", "BreakStmt", "ContinueStmt", "GotoStmt")
        for c in kids(n):
            if id(c) not in dead:
                visit(c)
    visit(body)
    return dead


def walk_all(n):
    stack = [n]
    while stack:
        x = stack.pop()
        yield x
        stack.extend(kids(x))


# ---------------------------------------------------------------- CFG
class Block:
    def __init__(self, i, keep=False):
        self.id, self.stmts, self.succs, self.preds, self.keep = i, [], [], [], keep

    def __repr__(self):
        return "B%d%s->%s" % (self.id, self.stmts, [(s.id, f) for s, f in self.succs])


class Lowerer:
    def __init__(self, ce, globals_, fn_params):
        self.ce, self.globals_ = ce, globals_
        self.blocks, self.ntmp, self.niftmp = [], 0, 0
        self.params = fn_params
        self.addr_taken = set()
        self.jumps, self.labels = [], {}

    # -- 블록
    def new(self, keep=False):
        b = Block(len(self.blocks), keep)
        self.blocks.append(b)
        return b

    def goto(self, dst, flag=None):
        if self.cur is not None:
            self.cur.succs.append((dst, flag))
        self.cur = None

    def at(self, b):
        if self.cur is not None and self.cur is not b:
            self.goto(b)
        self.cur = b

    def label(self):
        """새 레이블 = 블록 경계. 연속한 레이블은 한 블록 (현재 블록이 비었으면 그대로 쓴다)."""
        if self.cur is None or self.cur.stmts:
            self.at(self.new(keep=True))
        else:
            self.cur.keep = True

    def emit(self, s):
        if self.cur is None:
            self.cur = self.new()                    # 도달 불가 코드: 나중에 지워진다
        self.cur.stmts.append(s)
        return s

    def tmp(self):
        self.ntmp += 1
        return ("t", self.ntmp)

    def assign(self, lhs, op, rhs):
        lhs = lhs or self.tmp()
        self.emit({"k": "as", "lhs": lhs, "op": op, "rhs": rhs})
        return lhs

    # -- 식: rv() 는 ('o', 연산수) 또는 ('e', 연산, [연산수]) — 최상위 연산은 좌변에 직접 대입
    def put(self, r, target=None):
        if r[0] == "o":
            if target is None:
                return r[1]
            return self.assign(target, "const" if r[1][0] == "c" else "copy", [r[1]])
        return self.assign(target, r[1], r[2])

    def val(self, e):
        return self.put(self.rv(e))

    def rv(self, e):
        c = self.ce.value(e)
        if c is not None:
            return ("o", ("c", c))
        e = strip(e, {"ParenExpr"})
        k = e.get("kind")
        if k == "ImplicitCastExpr" and e.get("castKind") == "LValueToRValue":
            return ("o", self.read(self.lvalue(kids(e)[0])))
        if k in ("ImplicitCastExpr", "CStyleCastExpr"):
            ck, inner = e.get("castKind"), kids(e)[0]
            if ck in ("ArrayToPointerDecay", "FunctionToPointerDecay"):
                return ("e", "addr", [])
            o = self.val(inner)
            norm = lambda t: re.sub(r"\b(const|volatile)\b|\s", "", t)
            if norm(qtype(e)) == norm(qtype(inner)) or ck in ("NoOp", "LValueToRValue"):
                return ("o", o)
            return ("e", "cast", [o])
        if k == "BinaryOperator":
            op, (l, r) = e["opcode"], kids(e)[:2]
            if op == "=":
                return ("o", self.store_expr(l, r))
            if op == ",":
                self.val(l)
                return self.rv(r)
            if op in ("&&", "||"):
                return ("o", self.branch_value(e, None, None))
            if op == "+" and same(l, r):                 # GCC fold: x + x → x * 2
                return ("e", "*", [self.val(l), ("c", 2)])
            a, b = self.val(l), self.val(r)
            return ("e", op, [a, b])
        if k == "CompoundAssignOperator":
            lv = self.lvalue(kids(e)[0])
            cur, r = self.read(lv), self.val(kids(e)[1])
            return ("o", self.write(lv, ("e", e["opcode"][:-1], [cur, r])))
        if k == "UnaryOperator":
            op, x = e["opcode"], kids(e)[0]
            if op in ("++", "--"):
                lv = self.lvalue(x)
                cur = self.read(lv)
                old = self.assign(None, "copy", [cur]) if e.get("isPostfix") and lv[0] != "v" else cur
                self.write(lv, ("e", "+" if op == "++" else "-", [cur, ("c", 1)]))
                return ("o", old if e.get("isPostfix") else lv if lv[0] == "v" else self.read(lv))
            if op == "-":
                return ("e", "neg", [self.val(x)])
            if op == "+":
                return self.rv(x)
            if op == "!":
                return ("e", "cast", [self.assign(None, "==", [self.val(x), ("c", 0)])])
            if op == "~":
                return ("e", "~", [self.val(x)])
            if op == "&":
                lv = self.lvalue(x, addr=True)
                return ("e", "addr", [])
        if k == "ConditionalOperator":
            return ("o", self.branch_value(kids(e)[0], kids(e)[1], kids(e)[2]))
        if k == "CallExpr":
            from ast_check import callee
            args = [self.val(a) for a in kids(e)[1:]]
            t = self.tmp()
            self.emit({"k": "call", "name": callee(e), "lhs": t, "args": args})
            return ("o", t)
        if k == "StmtExpr":
            self.stmt(kids(e)[0])
        return ("e", "other", [])

    def branch_value(self, cond, a, b):
        """c ? a : b  /  a && b (a, b 가 None) → iftmp 와 분기 (GIMPLE 과 같음)."""
        self.niftmp += 1
        it = ("v", "iftmp.%d" % self.niftmp, "iftmp.%d" % self.niftmp)
        t, f, j = self.new(), self.new(), self.new()
        self.cond(cond, t, f)
        for blk, x, dflt in ((t, a, 1), (f, b, 0)):
            self.cur = blk
            self.put(self.rv(x) if x is not None else ("o", ("c", dflt)), it)
            self.goto(j)
        self.cur = j
        return it

    # -- 좌변
    def lvalue(self, e, addr=False):
        e = strip(e, {"ParenExpr"})
        k = e.get("kind")
        if k == "DeclRefExpr":
            d = e["referencedDecl"]
            t = d.get("type", {}).get("qualType", "")
            if addr:
                self.addr_taken.add(d["id"])
            if d["id"] in self.globals_ or d["id"] in self.addr_taken or "[" in t or \
                    re.match(r"\s*(const\s+)?(struct|union)\b", t):
                return ("m", "global" if d["id"] in self.globals_ else "local", d.get("name"), None,
                        d["id"] in self.globals_)
            return ("v", d["id"], d.get("name"))
        if k == "ArraySubscriptExpr":
            base, idx = strip(kids(e)[0], {"ParenExpr"}), kids(e)[1]
            if base.get("kind") == "ImplicitCastExpr" and base.get("castKind") == "ArrayToPointerDecay":
                arr = strip(kids(base)[0], {"ParenExpr"})
                i = self.val(idx)
                if arr.get("kind") == "DeclRefExpr":
                    d = arr["referencedDecl"]
                    return ("m", "array", d.get("name"), i, d["id"] in self.globals_)
                inner = self.lvalue(arr)
                return ("m", "array", inner[2] if inner[0] == "m" else None, i, inner[0] == "m" and inner[4])
            p, i = self.val(base), self.val(idx)
            if i != ("c", 0):                       # p[i] → p + i*size (포인터 임시값)
                p = self.assign(None, "+", [p, self.assign(None, "*", [self.assign(None, "cast", [i]),
                                                                       ("c", 4)])])
            return ("m", "deref", p[2] if p[0] == "v" else None, None, False)
        if k == "MemberExpr":
            base = kids(e)[0]
            b = self.val(base) if e.get("isArrow") else self.lvalue(base)
            return ("m", "member", b[2] if b[0] in ("v", "m") else None, None, b[0] == "m" and b[4])
        if k == "UnaryOperator" and e["opcode"] == "*":
            p = self.val(kids(e)[0])
            return ("m", "deref", p[2] if p[0] == "v" else None, None, False)
        return ("m", "other", None, None, False)

    def read(self, lv):
        return lv if lv[0] == "v" else self.assign(None, "load", [lv])

    def write(self, lv, r):
        if lv[0] == "v":
            return self.put(r, lv)
        return self.put(("o", self.put(r)), lv)

    def store_expr(self, l, r):
        lv = self.lvalue(l)
        return self.write(lv, self.rv(r))

    # -- 조건
    def cond(self, e, t, f):
        c = self.ce.value(e)
        if c is not None:
            self.goto(t if c else f)
            return
        e = strip(e, {"ParenExpr"})
        while e.get("kind") == "ImplicitCastExpr" and e.get("castKind") not in ("LValueToRValue",):
            e = strip(kids(e)[0], {"ParenExpr"})
        k, op = e.get("kind"), e.get("opcode")
        if k == "UnaryOperator" and op == "!":
            return self.cond(kids(e)[0], f, t)
        if k == "BinaryOperator" and op in ("&&", "||"):
            m = self.new()
            self.cond(kids(e)[0], m, f) if op == "&&" else self.cond(kids(e)[0], t, m)
            self.cur = m
            return self.cond(kids(e)[1], t, f)
        if k == "BinaryOperator" and op in CMPS:
            a, b = self.val(kids(e)[0]), self.val(kids(e)[1])
        else:
            a, b, op = self.val(e), ("c", 0), "!="
        if a[0] == "c" and b[0] != "c":
            a, b, op = b, a, SWAP[op]
        self.emit({"k": "cond", "op": op, "a": a, "b": b})
        self.goto_two(t, f)

    def goto_two(self, t, f):
        self.cur.succs += [(t, True), (f, False)]
        self.cur = None

    # -- 문장
    def stmt(self, s):
        if not s:
            return
        k = s.get("kind")
        if id(s) in self.dead:
            return
        if k == "CompoundStmt":
            for c in kids(s):
                self.stmt(c)
        elif k == "DeclStmt":
            for d in kids(s):
                if d.get("kind") == "VarDecl" and kids(d) and d.get("storageClass") not in ("static", "extern"):
                    t = d.get("type", {}).get("qualType", "")
                    if "[" in t or re.match(r"\s*(const\s+)?(struct|union)\b", t) or \
                            kids(d)[0].get("kind") == "InitListExpr":
                        self.assign(("m", "local", d.get("name"), None, False), "other", [])
                    else:
                        self.write(("v", d["id"], d.get("name")), self.rv(kids(d)[0]))
        elif k == "IfStmt":
            inner = s["inner"]
            c = self.ce.value(inner[0])
            if c is not None:                        # GCC 가 접는다: 산 분기만 남는다
                self.stmt(inner[1] if c else (inner[2] if len(inner) > 2 else None))
                if not c:
                    self.label()                         # 지워진 분기의 합류 레이블은 블록 경계로 남는다
                return
            t, j = self.new(), self.new()
            f = self.new() if len(inner) > 2 else j
            self.cond(inner[0], t, f)
            self.cur = t
            self.stmt(inner[1])
            self.goto(j)
            if f is not j:
                self.cur = f
                self.stmt(inner[2])
                self.goto(j)
            self.cur = j
        elif k in ("ForStmt", "WhileStmt", "DoStmt"):
            self.loop(s, k)
        elif k == "BreakStmt":
            self.goto(self.brk[-1])
        elif k == "ContinueStmt":
            self.goto(self.cont[-1])
        elif k == "ReturnStmt":
            if kids(s):
                self.put(self.rv(kids(s)[0]), ("t", 0))
            self.goto(self.ret)
        elif k == "LabelStmt":
            b = self.labels.setdefault(s.get("declId", s.get("name")), self.new(keep=True))
            self.at(b)
            for c in kids(s):
                self.stmt(c)
        elif k == "GotoStmt":
            self.jumps.append((self.cur, s.get("targetLabelDeclId")))
            self.cur = None
        elif k == "SwitchStmt":
            v = self.val(s["inner"][0])
            body, x = self.new(), self.new()
            self.emit({"k": "cond", "op": "==", "a": v, "b": ("c", 0)})
            self.goto_two(body, x)
            self.brk.append(x)
            self.cur = body
            self.stmt(s["inner"][-1])
            self.brk.pop()
            self.at(x)
        elif k in ("CaseStmt", "DefaultStmt"):
            self.stmt(kids(s)[-1])
        elif k == "NullStmt":
            pass
        else:
            self.val(s)

    def loop(self, s, k):
        inner = s["inner"]
        if k == "ForStmt":
            init, cond, inc, body = inner[0], inner[2], inner[3], inner[4]
        elif k == "WhileStmt":
            init, cond, inc, body = None, inner[0], None, inner[-1]
        else:
            init, cond, inc, body = None, inner[-1], None, inner[0]
        if init:
            self.stmt(init)
        c = self.ce.value(cond) if cond else 1
        if k != "DoStmt" and c == 0:                 # while(0)/for(;0;): 몸체는 죽은 코드
            self.label()
            return
        x = self.new()
        if k == "DoStmt":
            b, cb = self.new(), self.new()
            self.at(b)
            self.brk.append(x); self.cont.append(cb)
            self.stmt(body)
            self.brk.pop(); self.cont.pop()
            self.at(cb)
            if c is None:
                self.cond(cond, b, x)
            else:
                self.goto(b if c else x)             # do { } while (0): 루프가 아니다
        else:
            h, b, lt = self.new(), self.new(), self.new()
            self.at(h)
            if c is None:
                self.cond(cond, b, x)
            else:
                self.goto(b)
            self.cur = b
            self.brk.append(x); self.cont.append(lt)
            self.stmt(body)
            self.brk.pop(); self.cont.pop()
            self.at(lt)
            if inc:
                self.val(inc)
            self.goto(h)
        self.cur = x

    def build(self, body):
        self.dead = dead_nodes(body, self.ce)
        self.brk, self.cont = [], []
        entry = self.new()
        self.ret = Block(-1, keep=True)
        self.cur = entry
        self.stmt(body)
        self.goto(self.ret)
        for blk, lab in self.jumps:
            if blk is not None and lab in self.labels:
                blk.succs.append((self.labels[lab], None))
        self.ret.id = len(self.blocks)
        self.ret.stmts.append({"k": "ret", "v": ("t", 0) if self.has_ret_value(body) else None})
        self.blocks.append(self.ret)
        return cleanup(entry, self.blocks)

    @staticmethod
    def has_ret_value(body):
        return any(n.get("kind") == "ReturnStmt" and kids(n) for n in walk_all(body))


def cleanup(entry, blocks):
    """도달 불가 블록 제거 + 단일 선행·단일 후속 블록 병합 (GCC CFG 정리와 같은 효과). 블록 목록 (entry 가 첫째)."""
    seen, order, stack = set(), [], [entry]
    while stack:
        b = stack.pop()
        if b.id in seen:
            continue
        seen.add(b.id)
        order.append(b)
        stack.extend(s for s, _ in reversed(b.succs))
    live = sorted(order, key=lambda b: b.id)
    for b in live:
        b.preds = []
    for b in live:
        for s, _ in b.succs:
            s.preds.append(b)
    changed = True
    while changed:
        changed = False
        for b in live:
            if len(b.succs) == 1 and b.succs[0][1] is None:
                s = b.succs[0][0]
                if s is not b and s is not entry and len(s.preds) == 1 and not s.keep:
                    b.stmts += s.stmts
                    b.succs = s.succs
                    for d, _ in s.succs:
                        d.preds = [b if p is s else p for p in d.preds]
                    live.remove(s)
                    changed = True
                    break
    return live


def natural_loops(blocks):
    """checker.natural_loops 와 같다: DFS back-edge → (header, body 블록 id 집합). back-edge 마다 하나."""
    visited, in_stack, back = set(), set(), []

    def dfs(b):
        visited.add(b.id); in_stack.add(b.id)
        for s, _ in b.succs:
            if s.id in in_stack:
                back.append((b, s))
            elif s.id not in visited:
                dfs(s)
        in_stack.discard(b.id)
    dfs(blocks[0])
    loops = []
    for src, hdr in back:
        body, work = {hdr.id}, [src]
        while work:
            n = work.pop()
            if n.id in body:
                continue
            body.add(n.id)
            work.extend(p for p in n.preds if p.id not in body)
        loops.append((hdr.id, body))
    return loops
