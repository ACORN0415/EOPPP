"""
llvm_gen.py — v1.0 생성 단계(generator.py EFlowGenerator) 거부 조건을 LLVM IR SSA 형태에서 계산한다.

  clang-14 -O0 -g -Xclang -disable-O0-optnone ... | opt-14 -S -passes=mem2reg

GIMPLE SSA 와 맞추기 위한 대응
  - 변수 이름: mem2reg 가 남기는 llvm.dbg.value(V, 변수) 로 SSA 값에 이름을 붙인다 (GIMPLE SsaName.var).
    같은 블록에서 정의된 이름 없는 값이면 그 값의 이름, 아니면 '변수 = V' 복사문으로 본다
    (현재 값과 같으면 무시 — mem2reg 가 합류점에 다시 넣는 dbg.value, GCC 가 지우는 x = x).
  - 블록: 빈 전달 블록(br 만 있음)은 건너뛰고, 단일 후속·단일 선행 블록은 이어 붙여 GIMPLE BB 처럼 본다.
  - 문장: 산술·캐스트·load·store·dbg 복사 = GimpleAssign, icmp+br = GimpleCond, ret v = '_t = v; return _t'.
    배열 인덱스용 sext·GEP 는 GIMPLE 에 없으므로 문장으로 세지 않는다.
"""

import re
import subprocess
from collections import defaultdict

BINOPS = {"add", "sub", "mul", "shl", "ashr", "lshr", "sdiv", "udiv", "srem", "urem", "and", "or", "xor"}
CASTS = {"sext", "zext", "trunc", "bitcast"}
SWAP = {"sgt": "slt", "slt": "sgt", "sge": "sle", "sle": "sge", "ugt": "ult", "ult": "ugt", "uge": "ule",
        "ule": "uge", "eq": "eq", "ne": "ne"}
CMP = {"sgt": ">", "ugt": ">", "sge": ">=", "uge": ">=", "slt": "<", "ult": "<", "sle": "<=", "ule": "<=",
       "eq": "==", "ne": "!="}
TEST = {">": lambda a, b: a > b, ">=": lambda a, b: a >= b, "<": lambda a, b: a < b, "<=": lambda a, b: a <= b,
        "==": lambda a, b: a == b, "!=": lambda a, b: a != b}
ARITH = {"add": lambda a, b: a + b, "sub": lambda a, b: a - b, "mul": lambda a, b: a * b,
         "shl": lambda a, b: a << b, "ashr": lambda a, b: a >> b, "lshr": lambda a, b: a >> b}
SYM = {"add": "+", "sub": "-", "mul": "*", "shl": "<<", "ashr": ">>", "lshr": ">>"}


def mem2reg(ll_text):
    r = subprocess.run(["opt-14", "-S", "-passes=mem2reg"], input=ll_text, capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(r.stderr.strip()[:300])
    return r.stdout


def split_top(s):
    """최상위 쉼표로 나눈다 (괄호·대괄호 안은 그대로)."""
    out, depth, cur = [], 0, ""
    for ch in s:
        depth += ch in "([{<"
        depth -= ch in ")]}>"
        if ch == "," and depth == 0:
            out.append(cur.strip())
            cur = ""
        else:
            cur += ch
    return out + [cur.strip()] if cur.strip() else out


def is_lit(t):
    return t is not None and bool(re.fullmatch(r"-?\d+|true|false", t))


def lit(t):
    return 1 if t == "true" else 0 if t == "false" else int(t)


class Inst:
    def __init__(self, line):
        line = re.sub(r", !(dbg|llvm\.loop|tbaa) !\d+", "", line).strip()
        self.raw, self.dst = line, None
        m = re.match(r'(%[\w.$"-]+) = (.*)$', line)
        if m:
            self.dst, line = m.group(1), m.group(2)
        line = re.sub(r", align \d+$", "", line)
        self.op = line.split()[0] if line else ""
        self.args, self.pred, self.mem_text, self.callee = [], None, None, None
        rest = line[len(self.op):].strip()
        if self.op in BINOPS:
            rest = re.sub(r"^((nsw|nuw|exact) )+", "", rest)
            self.args = [x.split()[-1] for x in split_top(rest)]
        elif self.op in CASTS:
            self.args = [rest.rsplit(" to ", 1)[0].split(" ", 1)[-1]]
        elif self.op == "icmp":
            self.pred, rest = rest.split(" ", 1)
            self.args = [x.split()[-1] for x in split_top(rest)]
        elif self.op == "select":
            self.args = [x.split()[-1] for x in split_top(rest)]
        elif self.op == "phi":
            self.args = re.findall(r"\[ ([^,\]]+), %([\w.$\"-]+) \]", rest)
        elif self.op == "load":
            self.mem_text = split_top(rest)[1].split(" ", 1)[1]
        elif self.op == "store":
            a, p = split_top(rest)[:2]
            self.args, self.mem_text = [a.split()[-1]], p.split(" ", 1)[1]
        elif self.op == "getelementptr":
            self.mem_text = line
        elif self.op in ("call", "tail"):
            m = re.search(r"@([\w.$]+)\((.*)\)", rest)
            self.callee = m.group(1) if m else "?"
            if self.callee == "llvm.dbg.value":
                mm = re.match(r"metadata \S+ (.+?), metadata (!\d+)", m.group(2))
                self.args = [mm.group(1), mm.group(2)]
        elif self.op == "br":
            self.args = [x.strip('"') for x in re.findall(r"label %(\"?[\w.$-]+\"?)", rest)]
            m = re.match(r"i1 (\S+),", rest)
            self.cond = m.group(1) if m else None
        elif self.op == "ret":
            self.args = [rest.split()[-1]] if rest != "void" else []


class Stmt:
    """GIMPLE 문장 하나. kind: assign | cond | call | ret."""
    def __init__(self, kind, lhs=None, op=None, rhs=(), **kw):
        self.kind, self.lhs, self.op, self.rhs = kind, lhs, op, list(rhs)
        self.__dict__.update(kw)


class Fn:
    def __init__(self, body_lines, params, globals_init, meta, alloca_body, alloca_meta):
        self.globals_init, self.meta, self.alloca_body = globals_init, meta, alloca_body
        self.adefs, self.avar = {}, {}
        for l in alloca_body:
            i = Inst(l)
            if i.dst:
                self.adefs[i.dst] = i
            m = re.search(r"@llvm\.dbg\.declare\(metadata \S+ (%[\w.$-]+), metadata (!\d+)", l)
            mm = m and re.search(r'name: "([^"]+)"', alloca_meta.get(m.group(2), ""))
            if mm:
                self.avar[m.group(1)] = mm.group(1)
        self.blocks, self.order, cur = {}, [], "entry"
        for l in body_lines:
            s = l.strip()
            if not s or s.startswith(";"):
                continue
            m = re.match(r'^("?[\w.$-]+"?):', l)
            if m:
                cur = m.group(1).strip('"')
                continue
            if cur not in self.blocks:
                self.blocks[cur], _ = [], self.order.append(cur)
            self.blocks[cur].append(Inst(l))
        self.params = params
        self.defs, self.uses = {}, defaultdict(list)
        for b in self.order:
            for i in self.blocks[b]:
                if i.dst:
                    self.defs[i.dst] = (b, i)
                for a in i.args:
                    for t in (a if isinstance(a, tuple) else (a,)):
                        self.uses[t].append(i)
                if i.mem_text:
                    for t in re.findall(r"%[\w.$\"-]+", i.mem_text):
                        self.uses[t].append(i)
        self.succ = {b: self.blocks[b][-1].args if self.blocks[b][-1].op == "br" else [] for b in self.order}
        self.preds = defaultdict(list)
        for b in self.order:
            for s in self.succ[b]:
                self.preds[s].append(b)
        self.join = {b for b in self.order if len(self.preds[b]) > 1}     # 소스에 레이블이 있던 합류점
        self.name, self.stmts, self.nfresh, self.fold_br = {}, {}, 0, {}
        self.build_stmts()
        for b, t in self.fold_br.items():
            self.succ[b] = [t]
        live, work = set(), [self.order[0]]
        while work:
            b = work.pop()
            if b not in live:
                live.add(b)
                work += self.succ[b]
        self.order = [b for b in self.order if b in live]
        self.preds = defaultdict(list)
        for b in self.order:
            for x in self.succ[b]:
                self.preds[x].append(b)
        self.build_cfg()

    def origin(self, i, k):
        """mem2reg 이 상수로 바꾼 피연산자의 원래 변수: -O0 alloca 형태에서 같은 이름 명령의 k번째
        피연산자가 지역 변수 load 이면 그 변수 이름 (GIMPLE 에서는 상수가 아니라 그 변수다)."""
        a = self.adefs.get(i.dst) if i.dst and not re.fullmatch(r"%\d+", i.dst) else None
        if a is None or a.op != i.op or len(a.args) != len(i.args) or not isinstance(a.args[k], str):
            return None
        d = self.adefs.get(a.args[k])
        if d is None or d.op != "load" or d.mem_text not in self.avar:
            return None
        return self.avar[d.mem_text]

    # 값 --------------------------------------------------------------------
    def var(self, md):
        m = re.search(r'name: "([^"]+)"', self.meta.get(md, ""))
        return m.group(1) if m else md

    def inst(self, v):
        return self.defs.get(v, (None, None))[1]

    def const(self, v, depth=0):
        """리터럴 또는 리터럴의 캐스트 (mem2reg 가 상수로 바꾼 변수)."""
        if is_lit(v):
            return lit(v)
        i = self.inst(v)
        if i is not None and i.op in CASTS and depth < 8:
            return self.const(i.args[0], depth + 1)
        return None

    def mem(self, text):
        """포인터 → (기저, 인덱스 값|None). 배열 원소 / 전역 스칼라 / '*' (포인터 역참조)."""
        text = text.strip()
        if text.startswith("%") and self.inst(text) is not None and self.inst(text).op == "getelementptr":
            text = self.inst(text).mem_text
        if text.startswith("getelementptr"):
            inner = re.sub(r"^getelementptr (inbounds )?\(?", "", text).rstrip(")")
            parts = split_top(inner)
            m = re.findall(r"[@%][\w.$\"-]+", parts[1])
            base = m[-1] if m else "*"
            base = base if base.startswith("@") or not self.inst(base) or self.inst(base).op == "alloca" else "*"
            idx = [p.split()[-1] for p in parts[2:]]
            if len(idx) >= 2 and idx[0] == "0" and parts[0].startswith("["):
                return base.lstrip("@%"), idx[1]
            return (base.lstrip("@%") + ".f", None) if base != "*" else ("*", None)
        m = re.search(r"@([\w.$]+)", text)
        return (m.group(1), None) if m else ("*", None)

    def base(self, v):
        return self.name.get(v) if isinstance(v, str) else None

    def clean(self, v, depth=0):
        """generator._get_clean_name: 변수 이름 / 배열 원소 이름 / 상수 / ssa_N."""
        if isinstance(v, tuple):
            return v[0] if v[1] is None else f"{v[0]}[{self.clean(v[1])}]"
        if is_lit(v):
            return str(lit(v))
        if v in self.name:
            return self.name[v]
        d = self.sdef.get(v)
        if d is not None and depth < 30:
            if d.op == "load":
                return self.clean(d.rhs[0])
            if d.op in ("cast", "copy", "skip"):
                return d.org[0] or self.clean(d.rhs[0], depth + 1)
        return "ssa_" + v.lstrip("%")

    # 문장 ------------------------------------------------------------------
    def fresh(self):
        self.nfresh += 1
        return f"%_t{self.nfresh}"

    def var_values(self):
        """dbg.value 데이터 흐름: 블록 입구에서 각 변수의 현재 값 (모든 선행이 같을 때만)."""
        ev = {b: [(i.args[0], self.var(i.args[1])) for i in self.blocks[b] if i.callee == "llvm.dbg.value"]
              for b in self.order}
        out = {}
        for _ in range(50):
            changed = False
            for b in self.order:
                cur = self.meet(b, out)
                for v, x in ev[b]:
                    cur[x] = v
                if out.get(b) != cur:
                    out[b], changed = cur, True
            if not changed:
                break
        return out

    def meet(self, b, out):
        cur = {}
        ps = [out[p] for p in self.preds[b] if p in out]
        for x in set().union(*ps) if ps else ():
            vals = {p.get(x, "?") for p in ps}
            cur[x] = vals.pop() if len(vals) == 1 else "PHI"
        return cur

    def store_origins(self):
        """-O0 형태의 블록별·변수별 store 원천: 변수 이름 (x = y), 'lit' (x = 상수), None (계산 값)."""
        out = defaultdict(list)
        cur = "entry"
        for l in self.alloca_body:
            m = re.match(r'^("?[\w.$-]+"?):', l)
            if m:
                cur = m.group(1).strip('"')
                continue
            i = Inst(l)
            if i.op == "store" and i.mem_text in self.avar:
                d = self.adefs.get(i.args[0])
                src = "lit" if is_lit(i.args[0]) else \
                    self.avar.get(d.mem_text) if d is not None and d.op == "load" else None
                out[(cur, self.avar[i.mem_text])].append(src)
        return out

    def ret_origin(self, b):
        """-O0 형태에서 블록 b 의 ret 피연산자가 지역 변수 load 이면 그 변수."""
        cur = "entry"
        for l in self.alloca_body:
            m = re.match(r'^("?[\w.$-]+"?):', l)
            cur = m.group(1).strip('"') if m else cur
            i = Inst(l) if not m and cur == b else None
            if i is not None and i.op == "ret" and i.args:
                d = self.adefs.get(i.args[0])
                return self.avar.get(d.mem_text) if d is not None and d.op == "load" else None
        return None

    def opname(self, s, k):
        return s.org[k] if s.org[k] else self.clean(s.rhs[k])

    def obase(self, s, k):
        return s.org[k] if s.org[k] else self.base(s.rhs[k])

    def binop(self, i):
        """GCC 가 GIMPLE 을 만들며 하는 접기: x+x → x*2, x-x → 0, x-C → x+(-C), 0-x → -x, 상수는 오른쪽.
        mem2reg 가 만든 상수(원래 변수, origin)는 GIMPLE 에서 변수이므로 접지 않는다."""
        (a, b), org = i.args, [self.origin(i, 0), self.origin(i, 1)]
        same = (a == b and not is_lit(a)) or (org[0] and org[0] == org[1])
        src_lit = [is_lit(x) and not o for x, o in zip((a, b), org)]
        if i.op == "add" and same:
            return "mul", [a, "2"], [org[0], None]
        if i.op == "sub" and same:
            return "const", ["0"], [None]
        if i.op == "sub" and src_lit[0] and lit(a) == 0:
            return "neg", [b], [org[1]]
        if i.op == "sub" and src_lit[1]:
            return "add", [a, str(-lit(b))], org
        if i.op in ("add", "mul") and src_lit[0] and not is_lit(b):
            return i.op, [b, a], org[::-1]
        return i.op, i.args, org

    def build_stmts(self):
        out, sorg = self.var_values(), self.store_origins()
        self.sdef = {}
        for b in self.order:
            cur, st, mine = self.meet(b, out), [], {}
            dv = [self.var(i.args[1]) for i in self.blocks[b] if i.callee == "llvm.dbg.value"]
            left = {x: dv.count(x) for x in dv}
            for i in self.blocks[b]:
                s = None
                if i.callee == "llvm.dbg.value":
                    v, x = i.args[0], self.var(i.args[1])
                    old, cur[x] = cur.get(x), v
                    left[x] -= 1
                    stores = sorg.get((b, x), [])
                    src = stores[-1 - left[x]] if left[x] < len(stores) else "phi"   # 뒤쪽 dbg.value = store
                    if src == x or (src == "phi" and v == old) or v in ("undef", "poison"):
                        continue                    # x = x (GCC 가 지움) / mem2reg 가 합류점에 넣은 것
                    if v in mine and v not in self.name or (v in self.params and v[1:] == x):
                        self.name[v] = x
                        continue
                    o = src if src not in ("lit", "phi", None) else None
                    s = Stmt("assign", self.fresh(), "const" if is_lit(v) and not o else "copy", [v], org=[o])
                    self.name[s.lhs] = x
                elif i.op == "phi":
                    mine[i.dst] = True
                    continue
                elif i.op in BINOPS:
                    op, args, org = self.binop(i)
                    s = Stmt("assign", i.dst, op, args, org=org)
                elif i.op == "select":
                    s = Stmt("assign", i.dst, "select", i.args, org=[self.origin(i, k) for k in range(3)])
                elif i.op in CASTS:
                    us = self.uses[i.dst]
                    hidden = all(u.op == "getelementptr" for u in us) or (not us and " i1 " in i.raw)
                    s = Stmt("assign", i.dst, "skip" if hidden else "cast", i.args, org=[self.origin(i, 0)],
                             hidden=hidden)
                elif i.op == "icmp":
                    if any(u.op != "br" for u in self.uses[i.dst]):
                        s = Stmt("assign", i.dst, "cmp", i.args, org=[self.origin(i, 0), self.origin(i, 1)])
                elif i.op == "load":
                    s = Stmt("assign", i.dst, "load", [self.mem(i.mem_text)])
                elif i.op == "store":
                    s = Stmt("assign", self.mem(i.mem_text), "store", i.args)
                elif i.op in ("call", "tail"):
                    if not i.callee.startswith(("llvm.dbg.", "llvm.lifetime.")):
                        s = Stmt("call", i.dst, "call", [], callee=i.callee)
                elif i.op == "br" and i.cond:
                    s = self.cond(b, i)
                elif i.op == "ret" and i.args:
                    o = self.ret_origin(b)                    # return v0; → GIMPLE '_t = v0' (상수가 아님)
                    st.append(Stmt("assign", self.fresh(), "const" if is_lit(i.args[0]) and not o else "copy",
                                   i.args, org=[o]))
                    s = Stmt("ret", None, "ret", i.args, org=[o])
                if s is not None:
                    if not hasattr(s, "org"):
                        s.org = [None] * len(s.rhs)
                    if s.kind == "assign" and isinstance(s.lhs, str):
                        mine[s.lhs] = True
                        self.sdef[s.lhs] = s
                    st.append(s)
            self.stmts[b] = st

    def cond(self, b, i):
        d = self.inst(i.cond)
        if d is None or d.op != "icmp":
            return Stmt("cond", None, "!=", [i.cond, "0"], org=[None, None], t=i.args[0], f=i.args[1])
        (a, c), p, org = d.args, d.pred, [self.origin(d, 0), self.origin(d, 1)]
        if (a == c and not is_lit(a)) or (org[0] and org[0] == org[1]):
            # GCC 는 x op x 를 상수로 접고 죽은 분기를 지운다 (예: if (v0 > v0) { ... } 가 GIMPLE 에서 사라짐)
            self.fold_br[b] = i.args[0] if CMP[p] in ("==", ">=", "<=") else i.args[1]
            return None
        if self.const(a) is not None and not org[0] and self.const(c) is None:
            a, p, c, org = c, SWAP[p], a, org[::-1]            # GCC: 상수는 오른쪽
        return Stmt("cond", None, CMP.get(p, p), [a, c], org=org, t=i.args[0], f=i.args[1])

    def visible(self, b):
        return [s for s in self.stmts[b] if not getattr(s, "hidden", False)]

    # CFG -------------------------------------------------------------------
    def build_cfg(self):
        """전달 블록을 건너뛴 CFG (GIMPLE cleanup_tree_cfg 와 같은 모양)."""
        def is_fwd(b):
            return b != self.order[0] and not self.visible(b) and len(self.succ[b]) == 1 and \
                not any(i.op == "phi" for i in self.blocks[b])

        def eff(b, seen=()):
            return eff(self.succ[b][0], seen + (b,)) if is_fwd(b) and b not in seen else b
        self.eff = eff
        for b in self.order:
            for s in self.stmts[b]:
                if s.kind == "cond":
                    s.t, s.f = eff(s.t), eff(s.f)
        self.nodes = [b for b in self.order if not is_fwd(b)]
        self.esucc = {b: [eff(s) for s in self.succ[b]] for b in self.nodes}
        self.epreds = defaultdict(list)
        for b in self.nodes:
            for s in self.esucc[b]:
                self.epreds[s].append(b)

    def bb_content(self, b):
        """b 에서 시작하는 GIMPLE BB: 단일 후속·단일 선행 블록을 이어 붙인다. 원래 합류점(레이블)은
        GCC 가 죽은 분기를 지운 뒤에도 BB 경계로 남으므로 잇지 않는다."""
        out, seen = list(self.visible(b)), {b}
        while len(self.esucc[b]) == 1 and len(self.epreds[self.esucc[b][0]]) == 1 and \
                self.esucc[b][0] not in self.join and \
                self.esucc[b][0] not in seen and self.esucc[b][0] != self.order[0]:
            b = self.esucc[b][0]
            seen.add(b)
            out += self.visible(b)
        return out

    def natural_loops(self):
        """back-edge 마다 natural loop (checker.natural_loops 와 같다: 머리가 같아도 따로 센다)."""
        visited, stack, back = set(), set(), []

        def dfs(b):
            visited.add(b)
            stack.add(b)
            for s in self.esucc[b]:
                if s in stack:
                    back.append((b, s))
                elif s not in visited:
                    dfs(s)
            stack.discard(b)
        dfs(self.nodes[0])
        loops = []
        for src, hdr in back:
            body, work = {hdr}, [src]
            while work:
                n = work.pop()
                if n not in body:
                    body.add(n)
                    work += self.epreds[n]
            loops.append((hdr, body))
        return loops


class Reject(Exception):
    pass


class Generator:
    """EFlowGenerator.generate 의 거부 조건을 같은 순서로 검사. 결과: 첫 거부 범주 또는 None."""

    def __init__(self, fn):
        self.f = fn

    def run(self):
        try:
            self.regions()
            self.features()
            if not self.has_mac:
                self.loop_dependencies()
                self.streams()
            self.return_value()
            if not self.has_mac:
                self.generic_assign()
        except Reject as e:
            return str(e)
        return None

    # 영역 (_analyze_regions) ------------------------------------------------
    def noncompute(self, b, c):
        """generator._is_noncompute_cond: 조건 블록의 후속 BB 에 카운터 갱신 외 산술 대입이 없다."""
        f = self.f
        names = {f.opname(c, k) for k in (0, 1)} | {f.obase(c, k) for k in (0, 1)}
        names -= {None, "0", "unknown"}
        for s in f.esucc[b]:
            st = f.bb_content(s)
            has_call = any(x.kind == "call" for x in st)
            for x in st:
                if x.kind != "assign" or x.op in ("const", "cmp", "neg", "shl", "ashr", "lshr"):
                    continue
                lb = f.base(x.lhs)
                if has_call and lb is None:
                    continue
                if lb and lb in names and any(f.obase(x, k) == lb for k in range(len(x.rhs))):
                    continue
                return False
        return True

    def regions(self):
        f = self.f
        comp = []
        for hdr, body in f.natural_loops():
            if any(s.kind == "cond" and not self.noncompute(b, s) for b in body for s in f.stmts[b]):
                comp.append((hdr, body))
        if len(comp) > 1:
            raise Reject("multi_loop")
        self.header, self.loop = comp[0] if comp else (None, set())
        self.post, work = set(), [s for b in self.loop for s in f.esucc[b] if s not in self.loop]
        while work:
            b = work.pop()
            if b not in self.post and b not in self.loop:
                self.post.add(b)
                work += f.esucc[b]
        self.fold_pre_loop()
        self.check_post_loop()

    def fold_pre_loop(self):
        """generator._fold_pre_loop: 진입점부터 실행 순서대로 해석해 상수로 접는다 (원래 LLVM 블록 단위)."""
        f, vals, self.folded = self.f, {}, {}
        raw_loop = set(self.loop)

        def ev(t):
            return lit(t) if is_lit(t) else vals.get(t)

        def wrap(x):
            return ((int(x) + (1 << 31)) % (1 << 32)) - (1 << 31)
        cur, prev, steps = f.order[0], None, 0
        while cur not in raw_loop:
            steps += 1
            if steps > 100000:
                raise Reject("preloop_nonconst")
            nxt = None
            for i in f.blocks[cur]:
                v = None
                if i.op == "phi":
                    v = next((ev(a) for a, p in i.args if p == prev), None)
                elif i.callee == "llvm.dbg.value":
                    x = ev(i.args[0])
                    if x is not None:
                        self.folded[f.var(i.args[1])] = x
                    continue
                elif i.callee and i.callee.startswith(("llvm.lifetime.", "llvm.dbg.")):
                    continue
                elif i.op in ("alloca", "getelementptr"):
                    continue
                elif i.op in ARITH and not (i.op == "sub" and i.args[0] == "0" and not f.origin(i, 0)):   # 0 - x = GCC NEGATE_EXPR
                    a, b = ev(i.args[0]), ev(i.args[1])
                    if a is not None and b is not None and (i.op in ("add", "sub", "mul") or 0 <= b < 32):
                        v = wrap(ARITH[i.op](a, b))
                elif i.op in CASTS:
                    v = ev(i.args[0])
                elif i.op == "icmp":
                    a, b = ev(i.args[0]), ev(i.args[1])
                    if a is not None and b is not None:
                        if i.pred[0] == "u":
                            a, b = a % (1 << 64), b % (1 << 64)
                        v = int(TEST[CMP[i.pred]](a, b))
                elif i.op == "select":
                    c = ev(i.args[0])
                    v = None if c is None else ev(i.args[1] if c else i.args[2])
                elif i.op == "load":
                    v = self.const_load(f.mem(i.mem_text), ev)
                elif i.op == "br":
                    c = ev(i.cond) if i.cond else 1
                    if c is None:
                        raise Reject("preloop_nonconst")
                    nxt = i.args[0] if c or len(i.args) == 1 else i.args[1]
                    continue
                elif i.op == "ret":
                    return
                if v is None:
                    raise Reject("preloop_nonconst")       # 메모리 쓰기·호출·접을 수 없는 연산
                vals[i.dst] = v
            prev, cur = cur, nxt

    def const_load(self, m, ev):
        """const 전역 (초기값 있음) 의 상수 인덱스 읽기 — GCC 가 GIMPLE 만들 때 상수로 접는다."""
        base, idx = m
        init = self.f.globals_init.get(base)
        if init is None:
            return None
        if idx is None:
            return lit(init) if is_lit(init) else None
        k = ev(idx)
        items = [x.split()[-1] for x in split_top(init.strip("[]"))] if init.startswith("[") else []
        if init == "zeroinitializer":
            return 0
        return lit(items[k]) if k is not None and 0 <= k < len(items) and is_lit(items[k]) else None

    def check_post_loop(self):
        f, self.ret_bases = self.f, set()
        for b in f.order:
            for s in f.stmts[b]:
                if s.kind == "ret" and s.org[0]:
                    self.ret_bases.add(s.org[0])              # return v0; (mem2reg 가 상수로 바꿈)
                elif s.kind == "ret" and not is_lit(s.rhs[0]):
                    node = s.rhs[0]
                    for _ in range(50):
                        if f.base(node):
                            self.ret_bases.add(f.base(node))
                        d = f.sdef.get(node)
                        if d is None or len(d.rhs) != 1 or d.op not in ("copy", "cast", "skip") or \
                                not isinstance(d.rhs[0], str):
                            break
                        node = d.rhs[0]
        for b in self.post:
            for s in f.stmts[b]:
                if s.kind != "assign":
                    continue
                if isinstance(s.lhs, tuple) or f.base(s.lhs) in self.ret_bases:
                    raise Reject("post_loop_effect")

    # 특징 (_analyze_ir) ------------------------------------------------------
    def loop_assigns(self):
        return [s for b in self.f.order if b in self.loop for s in self.f.stmts[b]
                if s.kind == "assign" and s.op != "skip"]

    def features(self):
        """generator._analyze_ir: 상수 변수(true_consts), 초기값, MAC(FIR) 경로 여부."""
        f, la = self.f, self.loop_assigns()
        const_assigns, reassigned = {}, set()
        for s in la:
            lb = f.base(s.lhs)
            if s.op == "const" and lb:
                const_assigns[lb] = lit(s.rhs[0])
            elif lb and not (len(s.rhs) == 1 and f.obase(s, 0) == lb):
                reassigned.add(lb)
        self.init_vals = dict(const_assigns, **self.folded)
        tc = self.true_consts = {k: v for k, v in self.init_vals.items() if k not in reassigned}
        add_used = {f.opname(s, k) for s in la if s.op in ("add", "sub") for k in (0, 1)}
        add_used |= {f.opname(s, k) for b in self.loop for s in f.stmts[b] if s.kind == "cond" for k in (0, 1)}
        coeff, mults = {}, [s for s in la if s.op == "mul"]
        for s in mults:
            for k in (1, 0):
                nm, c = f.opname(s, k), f.const(s.rhs[k])
                if nm in tc:
                    coeff[nm] = tc[nm]
                    break
                if is_lit(s.rhs[k]):
                    coeff[next((n for n, v in tc.items() if v == c and n not in coeff), f"imm={c}")] = c
                    break
        coeff = {k: v for k, v in coeff.items() if k not in add_used}
        coeff.update({k: v for k, v in tc.items() if k not in add_used})
        taps = [s for s in mults if f.opname(s, 0) in coeff or f.opname(s, 1) in coeff]
        outs = [s for s in la if isinstance(s.lhs, tuple) and s.lhs[1] is not None]
        ins = [s for s in la if s.op == "load" and s.rhs[0][1] is not None]
        self.has_mac = bool(taps and outs and ins)
        # 한 반복에 여러 번 대입되는 변수: 마지막 정의(헤더 PHI 의 latch 인자 / 마지막 대입)만 코어 값
        final = {}
        for s in la:
            if f.base(s.lhs):
                final[f.base(s.lhs)] = s
        for i in f.blocks.get(self.header, []):
            if i.op == "phi" and f.base(i.dst):
                v = next((a for a, p in i.args if self.in_loop(p)), None)
                final[f.base(i.dst)] = f.sdef.get(v, final.get(f.base(i.dst)))
        self.nonfinal = {id(s) for s in la if f.base(s.lhs) and final.get(f.base(s.lhs)) is not s and
                         not (s.op == "copy" and final.get(f.base(s.lhs)) is f.sdef.get(s.rhs[0]))}
        self.assigned = set(final)

    def in_loop(self, raw):
        """원래 LLVM 블록이 루프 안인가 (전달 블록은 선행으로 판단)."""
        return raw in self.loop or (raw not in self.f.nodes and all(p in self.loop for p in self.f.preds[raw]))

    # 반복 내 의존 (_check_loop_dependencies) ----------------------------------
    def value_def(self, v, depth=0):
        """이번 반복에 계산된 산술 결과면 그 정의문 (복사는 따라감)."""
        f = self.f
        while isinstance(v, str) and depth < 30:
            s = f.sdef.get(v)
            if s is None or f.defs.get(v, (None,))[0] not in self.loop or s.op == "load":
                return None
            if s.op in ("copy", "cast", "skip", "const"):
                v, depth = s.rhs[0], depth + 1
                continue
            return s
        return None

    def sum_leaves(self, v, name, depth=0):
        """'+' 로만 이어진 이번 반복 값을 잎 이름 목록으로 펼친다 (generator._sum_leaves). 불가하면 None."""
        d = self.value_def(v)
        if d is None:
            return [name]
        if depth > 30 or len(d.rhs) != 2 or d.op != "add":
            return None
        out = []
        for k in (0, 1):
            sub = self.sum_leaves(d.rhs[k], self.f.opname(d, k), depth + 1)
            if sub is None:
                return None
            out += sub
        return out

    def leaves_ok(self, leaves):
        if leaves is None:
            return False
        if len(set(leaves)) != len(leaves):
            raise Reject("dup_source")
        return True

    def loop_dependencies(self):
        """generator._check_loop_dependencies: 모든 코어는 이전 사이클 값을 읽으므로, 이번 반복에 계산한
        값은 '+' 펼치기(다입력 ADD)나 '-' 한 단계 복사로 같은 사이클에 다시 계산할 수 있을 때만 허용."""
        f = self.f
        for b in f.order:
            for s in f.stmts[b]:
                if s.kind == "cond" and b in self.loop and not self.noncompute(b, s):
                    self.loop_cond(b, s)
        for s in self.loop_assigns():
            if id(s) in self.nonfinal or not isinstance(s.lhs, tuple) and f.base(s.lhs) is None:
                continue                                  # 중간 정의 / 임시값: 사용하는 문장에서 검사
            if s.op == "const":
                raise Reject("const_assign_in_loop")
            if len(s.rhs) == 2 and s.op == "add":
                leaves = [self.sum_leaves(s.rhs[k], f.opname(s, k)) for k in (0, 1)]
                if None in leaves or not self.leaves_ok(leaves[0] + leaves[1]):
                    raise Reject("same_iter_value")
                continue
            if len(s.rhs) == 1 and isinstance(s.rhs[0], str):
                d = self.value_def(s.rhs[0])
                if d is not None:
                    if d.op == "add":
                        ok = self.leaves_ok(self.sum_leaves(s.rhs[0], f.opname(s, 0)))
                    elif d.op == "sub" and len(d.rhs) == 2:
                        ok = all(self.value_def(o) is None for o in d.rhs) and \
                            self.leaves_ok([f.opname(d, 0), f.opname(d, 1)])
                    else:
                        ok = False
                    if not ok:
                        raise Reject("same_iter_value")
                    continue
            if any(isinstance(o, str) and self.value_def(o) is not None for o in s.rhs):
                raise Reject("same_iter_value")

    def loop_cond(self, b, s):
        """generator._check_loop_cond: 루프 안 조건은 종료 분기여야 하고, 헤더 검사가 아니면
        조건 뒤 몸체가 관찰 가능한 결과를 바꾸면 안 된다 (종료 사이클에도 몸체 전체가 실행된다)."""
        f = self.f
        exit_t, exit_f = s.t not in self.loop, s.f not in self.loop
        if not exit_t and not exit_f:
            raise Reject("loop_if_no_exit")
        if exit_t and exit_f:
            raise Reject("loop_if_both_exit")
        lhs, rhs = s.rhs
        if f.const(rhs) is None or s.org[1]:                  # 우변이 (GIMPLE 에서) 변수
            nm = f.opname(s, 1)
            if self.value_def(rhs) is not None or nm in self.assigned:
                raise Reject("bound_changes")
            if nm in {f.opname(x, k) for x in self.loop_assigns() if isinstance(x.lhs, str)
                      for k in range(len(x.rhs))}:
                raise Reject("bound_in_arith")              # 우변 코어는 음수로 저장된다
        if not self.leaves_ok(self.sum_leaves(lhs, f.opname(s, 0))):
            raise Reject("cond_not_one_cycle")
        phi = f.inst(lhs)
        latch = [a for a, p in phi.args if self.in_loop(p)] if phi is not None and phi.op == "phi" and \
            f.defs[lhs][0] == b else []
        if b == self.header and f.base(lhs) and latch and not is_lit(latch[0]):
            init = self.folded.get(f.base(lhs))
            bound = f.const(rhs) if f.const(rhs) is not None else self.folded.get(f.opname(s, 1))
            if init is None or bound is None:
                raise Reject("first_test_unknown")
            if TEST[s.op](init, bound) == exit_t:
                raise Reject("zero_trip_loop")
            return
        seen, work = set(), [x for x in f.esucc[b] if x in self.loop]
        while work:
            n = work.pop()
            if n in seen or n == self.header:
                continue
            seen.add(n)
            for st in f.stmts[n]:
                if st.kind == "assign" and (isinstance(st.lhs, tuple) and st.lhs[1] is not None or
                                            f.base(st.lhs) in self.ret_bases):
                    raise Reject("observable_after_exit")
            work += [x for x in f.esucc[n] if x in self.loop]

    # A-bank 스트림 (_plan_generic_streams) ------------------------------------
    def streams(self):
        f = self.f
        counters = {f.base(s.lhs) for s in self.loop_assigns() if s.op == "add" and f.base(s.lhs) and any(
            f.const(s.rhs[1 - k]) == 1 and f.obase(s, k) == f.base(s.lhs) for k in (0, 1))}
        reads, writes = set(), set()
        for b in f.order:
            if b not in self.loop or any(s.kind == "call" for s in f.stmts[b]):
                continue
            for s in f.stmts[b]:
                if s.kind != "assign":
                    continue
                for node, w in [(s.lhs, True)] + [(o, False) for o in s.rhs]:
                    if not isinstance(node, tuple) or node[1] is None:
                        continue
                    idx = f.clean(node[1])
                    if idx not in counters:
                        raise Reject("index_not_counter")
                    if int(self.init_vals.get(idx, 0)) != 0:
                        raise Reject("counter_not_zero")
                    (writes if w else reads).add(node[0])
        if reads & writes:
            raise Reject("inplace_array")

    # 반환값 위치 (_locate_return_value) ---------------------------------------
    def reg_names(self):
        """generator._augment_regs_from_gimple 의 add_mode_vars (루프 문장의 이름들)."""
        f, out = self.f, set()
        for s in self.loop_assigns():
            out.add(f.clean(s.lhs))
            if len(s.rhs) == 1 or s.op in ("add", "sub"):
                out |= {f.opname(s, k) for k in range(len(s.rhs))}
        for b in self.loop:
            for s in f.stmts[b]:
                if s.kind == "cond" and not self.noncompute(b, s):
                    out |= {f.opname(s, k) for k in (0, 1)}
        return {n for n in out if not n.startswith("ssa_") and not n.lstrip("-").isdigit()}

    def return_value(self):
        f, regs, found = self.f, self.reg_names(), set()
        for b in f.order:
            for s in f.stmts[b]:
                if s.kind != "ret":
                    continue
                v = s.rhs[0]
                name = f.clean(v)
                if f.const(v) is not None or name.lstrip("-").isdigit():
                    found.add(f"c{f.const(v)}")
                elif name in regs or name in self.true_consts:
                    found.add(name)
                else:
                    raise Reject("ret_not_in_core")
        if len(found) > 1:
            raise Reject("multi_return")

    # 일반 경로 연산 (_pass_generic_assign) ------------------------------------
    def generic_assign(self):
        """generator._pass_generic_assign: 비합산 연산(*, <<, >>)은 자기 코어를 상수 피연산자로 갱신해야 한다."""
        f, regs = self.f, self.reg_names()
        for s in self.loop_assigns():
            lhs = f.clean(s.lhs)
            if lhs not in regs or s.op == "const" or id(s) in self.nonfinal:
                continue
            op, a, b = s.op, None, None
            if len(s.rhs) == 2:
                a, b = f.opname(s, 0), f.opname(s, 1)
            elif len(s.rhs) == 1 and isinstance(s.rhs[0], str):
                d = self.value_def(s.rhs[0])
                if d is not None and len(d.rhs) == 2:
                    op, a, b = d.op, f.opname(d, 0), f.opname(d, 1)
            if op in ("mul", "shl", "ashr", "lshr"):
                if a != lhs or not (b.lstrip("-").isdigit() or b in self.true_consts):
                    raise Reject("nonsum_not_self")


def parse_globals(text):
    """const 전역의 초기값 (상수 접기용)."""
    out = {}
    for l in text.splitlines():
        l = re.sub(r", !dbg !\d+$", "", l)
        m = re.match(r"@([\w.$]+) = [^=]*?\bconstant (\[[^\]]*\]|\S+) (.+?)(?:, align \d+)?$", l)
        if m:
            out[m.group(1)] = m.group(3).strip()
    return out


def generation_check(ssa_text, alloca_mod, target):
    """target 함수의 생성 단계 거부 범주 (없으면 None). alloca_mod = -O0 형태 (llvm_check.Module)."""
    lines = ssa_text.splitlines()
    meta = dict(re.findall(r"^(!\d+) = (.*)$", ssa_text, re.M))
    k = next(i for i, l in enumerate(lines) if l.startswith("define ") and f"@{target}(" in l)
    end = lines.index("}", k)
    params = set(re.findall(r"(%[\w.$-]+)(?=[,)])", lines[k].split("(", 1)[1].split(")")[0] + ")"))
    fn = Fn(lines[k + 1:end], params, parse_globals(ssa_text), meta, alloca_mod.funcs[target][1], alloca_mod.meta)
    return Generator(fn).run()
