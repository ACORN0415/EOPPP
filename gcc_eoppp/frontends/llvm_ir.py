"""
llvm_ir.py — LLVM IR (clang-14) → 2.0 IR.  GCC 플러그인이 필요 없다.

  clang-14 -O0 -Xclang -disable-O0-optnone -emit-llvm  →  opt-14 -passes=mem2reg  →  .ll 텍스트

  값       mem2reg 뒤 SSA. sext i32→i64 / trunc i64→i32 / GEP 는 별칭으로 접는다(코드 없음).
  비교     icmp 는 그 블록의 br 하나에서만 쓰여야 한다 → br 종료로 합친다. xor i1 c, true 는
           분기 방향을 바꾼다. 비교 결과를 값으로 쓰면 거부 (GCC 경로와 같음).
  out-of-SSA  간섭 그래프로 PHI 결과와 인자를 같은 변수로 합친다(i.0 / inc → i). 합칠 수 없는
           인자는 선행 간선의 병렬 복사로 넣고, 임계 간선은 쪼갠다 (lower.py 와 같은 방식).
  거부 규칙  lower.py 와 맞춘다: i32 외 타입, 부호 없는 연산(ult/lshr/udiv/zext), 나눗셈·비트
           연산, 전역 스칼라, 지역 배열(남은 alloca), 본문 없는 호출, 초기화 안 된 값(undef),
           switch / select / 값으로 쓴 비교.
"""

import re
import subprocess
from collections import defaultdict

from v2.backend import V2Error

try:
    from .cfg import cleanup
except ImportError:
    from frontends.cfg import cleanup

IGNORED = {'printf', '__printf_chk', 'clock', 'time', 'fprintf'}
ARITH = {"add": "add", "sub": "sub", "mul": "mul", "shl": "shl", "ashr": "shr"}
PRED = {"sgt": ">", "sge": ">=", "slt": "<", "sle": "<=", "eq": "==", "ne": "!="}
NEG = {">": "<=", ">=": "<", "<": ">=", "<=": ">", "==": "!=", "!=": "=="}
UNSIGNED = {"ugt", "uge", "ult", "ule", "lshr", "udiv", "urem", "zext", "uitofp", "fptoui"}


def emit_ll(src):
    """C → mem2reg 뒤 LLVM IR 텍스트."""
    cc = subprocess.run(["clang-14", "-O0", "-Xclang", "-disable-O0-optnone",
                         "-fno-discard-value-names", "-w", "-emit-llvm", "-S", "-o", "-", src],
                        capture_output=True, text=True)
    if cc.returncode:
        raise V2Error(f"clang: {cc.stderr.strip()[:300]}")
    opt = subprocess.run(["opt-14", "-S", "-passes=mem2reg"], input=cc.stdout,
                         capture_output=True, text=True)
    if opt.returncode:
        raise V2Error(f"opt: {opt.stderr.strip()[:300]}")
    return opt.stdout


# --------------------------------------------------------------------- 텍스트 파싱
def split_top(s, sep=","):
    """괄호·대괄호·꺾쇠 밖의 sep 로 나눈다."""
    out, depth, cur = [], 0, []
    for ch in s:
        if ch in "([{<":
            depth += 1
        elif ch in ")]}>":
            depth -= 1
        if ch == sep and depth == 0:
            out.append("".join(cur).strip())
            cur = []
        else:
            cur.append(ch)
    if "".join(cur).strip():
        out.append("".join(cur).strip())
    return out


def _array_init(ty, init):
    """'[N x i32]' 와 초기값 → (size, [int]) . 부분 초기화 구조체 <{ i32 1, [14 x i32] zeroinitializer }> 포함."""
    m = re.fullmatch(r"\[(\d+) x i32\]", ty)
    if m:
        size = int(m.group(1))
        if init == "zeroinitializer":
            return size, [0] * size
        vals = []
        for item in split_top(init.strip()[1:-1]):
            t, v = item.split(None, 1)
            vals.append(int(v))
        return size, vals
    if ty.startswith("<{") and init.startswith("<{"):
        vals = []
        for item in split_top(init[2:-2]):
            if item.startswith("i32 "):
                vals.append(int(item[4:]))
                continue
            t = item[:item.index("]") + 1]
            sub = _array_init(t, item[len(t):].strip())
            if sub is None:
                return None
            vals += sub[1]
        return len(vals), vals
    return None


BASE = r"(?:@([\w.$]+)|bitcast \(<\{[^}]*\}>\* @([\w.$]+) to \[\d+ x i32\]\*\))"


class Module:
    def __init__(self, text):
        self.globals = {}          # 이름 → {"kind": "array"|"scalar"|"other", "size", "init"}
        self.funcs = {}            # 이름 → (헤더 줄, 본문 줄들)
        self.declared = set()
        lines = text.splitlines()
        k = 0
        while k < len(lines):
            l = lines[k]
            if l.startswith("@"):
                self._global(l)
            elif l.startswith("define "):
                body = []
                k += 1
                while lines[k] != "}":
                    body.append(lines[k])
                    k += 1
                name = re.search(r"@([\w.$]+)\(", l).group(1)
                self.funcs[name] = (l, body)
            elif l.startswith("declare "):
                self.declared.add(re.search(r"@([\w.$]+)\(", l).group(1))
            k += 1

    def _global(self, l):
        m = re.match(r"@([\w.$]+) = (.*)$", l)
        name, rest = m.group(1), m.group(2)
        rest = re.sub(r",\s*align \d+$", "", rest)
        m2 = re.match(r"(?:[\w()]+ )*?(global|constant) (.*)$", rest)
        if not m2:
            self.globals[name] = {"kind": "other"}
            return
        body = m2.group(2)
        if body.startswith("["):
            ty = body[:body.index("]") + 1]
            init = body[len(ty):].strip()
        elif body.startswith("<{"):
            depth, end = 0, 0
            for j, ch in enumerate(body):
                depth += ch == "{"
                depth -= ch == "}"
                if depth == 0 and ch == "}":
                    end = j + 2
                    break
            ty, init = body[:end], body[end:].strip()
        else:
            ty, init = body.split(None, 1)[0], body.split(None, 1)[1] if " " in body else ""
        arr = _array_init(ty, init)
        if arr is not None:
            self.globals[name] = {"kind": "array", "size": arr[0], "init": arr[1]}
        elif ty == "i32":
            self.globals[name] = {"kind": "scalar"}
        else:
            self.globals[name] = {"kind": "other", "type": ty}


# --------------------------------------------------------------------- 함수 내리기
class Lowerer:
    def __init__(self, mod, name):
        self.mod, self.fname = mod, name
        self.header, self.lines = mod.funcs[name]
        self.types = {}            # SSA 이름 → 타입
        self.alias = {}            # SSA 이름 → 피연산자 (sext/trunc)
        self.addr = {}             # SSA 이름 → (배열, 인덱스 피연산자)
        self.cmps = {}             # SSA 이름 → (cmp, a, b)
        self.nots = {}             # SSA 이름 → 원래 i1 이름 (xor i1 x, true)
        self.arrays, self.calls = {}, set()
        self.uses = defaultdict(int)
        self.br_conds, self.def_block, self.cur = {}, {}, None

    def fail(self, what, why):
        raise V2Error(f"{self.fname}: {why}: '{what.strip()[:80]}'")

    # 피연산자 ---------------------------------------------------------------
    def value(self, tok, what, ty="i32"):
        tok = tok.strip()
        if tok in ("undef", "poison"):
            self.fail(what, "reads an uninitialized variable")
        if re.fullmatch(r"-?\d+", tok):
            return ("const", int(tok))
        if tok.startswith("%"):
            n = tok[1:].strip('"')
            self.uses[n] += 1
            if n in self.alias:
                return self.alias[n]
            return ("var", n)
        if tok.startswith("@"):
            self.fail(what, "operand is not a register value (global scalars / pointers are not supported)")
        self.fail(what, f"operand '{tok}' is not supported")

    def array_ref(self, name, what):
        g = self.mod.globals.get(name)
        if g is None or g["kind"] != "array":
            if g is not None and g["kind"] == "scalar":
                self.fail(what, "store to a global scalar / memory is not supported")
            self.fail(what, "only global (static storage) int arrays can be streamed")
        self.arrays[name] = {"size": g["size"], "init": list(g["init"]) + [0] * (g["size"] - len(g["init"]))}
        return name

    def pointer(self, tok, what):
        """load/store 의 포인터 피연산자 → (배열, 인덱스)."""
        tok = tok.strip()
        m = re.fullmatch(r"getelementptr inbounds \(\[\d+ x i32\], \[\d+ x i32\]\* " + BASE +
                         r", i64 0, i64 (-?\d+)\)", tok)
        if m:
            return self.array_ref(m.group(1) or m.group(2), what), ("const", int(m.group(3)))
        m = re.fullmatch(r"getelementptr inbounds \(<\{.*\}>, <\{.*\}>\* @([\w.$]+), i32 0, i32 0\)", tok)
        if m:                                               # 부분 초기화 배열의 [0]
            return self.array_ref(m.group(1), what), ("const", 0)
        m = re.fullmatch(r"bitcast \(<\{.*\}>\* @([\w.$]+) to \[\d+ x i32\]\*\)", tok)
        if m:
            self.fail(what, "partially initialized array accessed through a cast")
        if tok.startswith("%"):
            n = tok[1:]
            if n in self.addr:
                return self.addr[n]
            self.fail(what, "memory access through a non-array pointer (local variable / pointer)")
        if tok.startswith("@"):
            g = self.mod.globals.get(tok[1:], {})
            if g.get("kind") == "array":
                return self.array_ref(tok[1:], what), ("const", 0)
            self.fail(what, "store to a global scalar / memory is not supported")
        self.fail(what, f"unsupported address '{tok[:60]}'")

    # 한 줄 -----------------------------------------------------------------
    def instr(self, l, out):
        """SSA 명령 하나 → out 에 IR 명령(SSA 이름) 추가. 종료면 dict 반환."""
        s = re.sub(r",\s*![\w.]+ !\d+", "", l.strip())          # 메타데이터
        m = re.match(r"%([\w.\"$-]+) = (.*)$", s)
        dst, rhs = (m.group(1).strip('"'), m.group(2)) if m else (None, s)
        op = rhs.split(None, 1)[0]
        if op in UNSIGNED or (op == "icmp" and rhs.split()[1] in UNSIGNED):
            self.fail(l, "unsigned operation is not supported in the 2.0 general path "
                         "(32-bit signed int only)")
        if op in ARITH or op in ("sdiv", "srem", "and", "or", "xor"):
            mm = re.match(r"\w+(?: (?:nsw|nuw|exact))* (\w+) (.+), (.+)$", rhs)
            ty, a, b = mm.group(1), mm.group(2), mm.group(3)
            if op == "xor" and ty == "i1" and b.strip() == "true":
                self.nots[dst] = a.strip()[1:]
                self.def_block[dst] = self.cur
                self.uses[a.strip()[1:]] += 1
                return None
            if ty != "i32":
                self.fail(l, f"type '{ty}' is not supported in the 2.0 general path (32-bit signed int only)")
            if op not in ARITH:
                self.fail(l, f"operation {op} has no 2.0 lowering")
            self.types[dst] = ty
            out.append({"op": ARITH[op], "dst": dst, "a": self.value(a, l), "b": self.value(b, l)})
        elif op == "icmp":
            mm = re.match(r"icmp (\w+) (\w+) (.+), (.+)$", rhs)
            if mm.group(2) != "i32":
                self.fail(l, f"comparison of type '{mm.group(2)}'")
            self.def_block[dst] = self.cur
            self.cmps[dst] = (PRED[mm.group(1)], self.value(mm.group(3), l), self.value(mm.group(4), l))
        elif op in ("sext", "trunc"):
            mm = re.match(r"\w+ (\w+) (.+) to (\w+)$", rhs)
            src_t, v, dst_t = mm.groups()
            if {src_t, dst_t} != {"i32", "i64"}:
                self.fail(l, f"conversion {src_t} -> {dst_t} is not supported (32-bit signed int only)")
            self.alias[dst] = self.value(v, l)
        elif op == "getelementptr":
            mm = re.match(r"getelementptr inbounds \[\d+ x i32\], \[\d+ x i32\]\* " + BASE +
                          r", i64 0, i64 (.+)$", rhs)
            if not mm:
                self.fail(l, "address arithmetic other than global int array indexing")
            self.addr[dst] = (self.array_ref(mm.group(1) or mm.group(2), l), self.value(mm.group(3), l))
        elif op == "load":
            mm = re.match(r"load (\w+), \w+\* (.+?)(?:, align \d+)?$", rhs)
            if mm.group(1) != "i32":
                self.fail(l, f"type '{mm.group(1)}' is not supported in the 2.0 general path")
            arr, idx = self.pointer(mm.group(2), l)
            self.types[dst] = "i32"
            out.append({"op": "load", "dst": dst, "array": arr, "index": idx})
        elif op == "store":
            mm = re.match(r"store (\w+) (.+?), \w+\* (.+?)(?:, align \d+)?$", rhs)
            if not mm or mm.group(1) != "i32":
                self.fail(l, "store of a non-int value")
            arr, idx = self.pointer(mm.group(3), l)
            out.append({"op": "store", "array": arr, "index": idx, "a": self.value(mm.group(2), l)})
        elif op in ("call", "tail"):
            mm = re.match(r"(?:tail )?call (?:\w+ )*?([\w.%]+\**)(?: \([^)]*\))? @([\w.$]+)\((.*)\)(?: #\d+)?$", rhs)
            if not mm:
                self.fail(l, "indirect call or unsupported call form")
            rty, callee, args = mm.groups()
            if callee.startswith("llvm.dbg.") or callee.startswith("llvm.lifetime."):
                return None
            if callee in IGNORED:
                if dst is not None:
                    self.types[dst] = "ignored-result"
                return None
            if callee not in self.mod.funcs:
                self.fail(l, "call to a function without a body")
            if rty not in ("i32", "void"):
                self.fail(l, f"return type '{rty}' is not int")
            vals = []
            for a in split_top(args):
                parts = a.split()
                if parts[0] != "i32":
                    self.fail(l, f"argument type '{parts[0]}' is not int")
                vals.append(self.value(parts[-1], l))
            self.calls.add(callee)
            out.append({"op": "call", "dst": dst, "func": callee, "args": vals})
        elif op == "br":
            mm = re.match(r"br i1 %([\w.\"$-]+), label %([\w.\"$-]+), label %([\w.\"$-]+)$", rhs)
            if mm:
                c, t, f = (x.strip('"') for x in mm.groups())
                self.uses[c] += 1
                self.br_conds[c] = self.cur
                while c in self.nots:
                    c, t, f = self.nots[c], f, t
                if c not in self.cmps:
                    self.fail(l, "branch on a value that is not a direct comparison")
                cmp, a, b = self.cmps[c]
                return {"kind": "br", "cmp": cmp, "a": a, "b": b, "t": t, "f": f, "cond": c}
            mm = re.match(r"br label %([\w.\"$-]+)$", rhs)
            if mm:
                return {"kind": "jump", "target": mm.group(1).strip('"')}
            self.fail(l, "unsupported branch")
        elif op == "ret":
            if rhs.strip() == "ret void":
                return {"kind": "ret", "val": None}
            mm = re.match(r"ret i32 (.+)$", rhs)
            if not mm:
                self.fail(l, "return type is not int")
            return {"kind": "ret", "val": self.value(mm.group(1), l)}
        elif op == "phi":
            self.fail(l, "phi in the middle of a block")
        elif op == "switch":
            self.fail(l, "switch statement")
        elif op == "alloca":
            self.fail(l, "local array or address-taken variable (memory is not supported)")
        else:
            self.fail(l, f"instruction '{op}' has no 2.0 lowering")
        return None

    # 함수 ------------------------------------------------------------------
    def parse(self):
        m = re.search(r"define [^@]*?(\w+) @[\w.$]+\((.*)\)", self.header)
        rty, plist = m.group(1), m.group(2)
        if rty not in ("i32", "void"):
            self.fail(self.fname, f"return type '{rty}' is not int")
        self.params = []
        for p in split_top(plist):
            parts = p.split()
            if parts[0] != "i32":
                self.fail(p, f"parameter type '{parts[0]}' is not int")
            self.params.append(parts[-1][1:])
        blocks, order, cur = {}, [], None
        for l in self.lines:
            if not l.strip() or l.strip().startswith(";"):
                continue
            lm = re.match(r'^("?[\w.$-]+"?):', l)
            if lm:
                cur = lm.group(1).strip('"')
                blocks[cur] = {"phis": [], "instrs": [], "term": None}
                order.append(cur)
                continue
            if cur is None:                                   # 이름 없는 진입 블록
                cur = "entry"
                blocks[cur] = {"phis": [], "instrs": [], "term": None}
                order.append(cur)
            b = blocks[cur]
            self.cur = cur
            pm = re.match(r"\s*%([\w.\"$-]+) = phi (\w+) (.*)$", l)
            if pm:
                dst, ty, rest = pm.group(1).strip('"'), pm.group(2), re.sub(r",\s*![\w.]+ !\d+", "", pm.group(3))
                if ty != "i32":
                    self.fail(l, f"value of type '{ty}' (comparison used as a value / non-int)")
                args = []
                for item in re.findall(r"\[\s*([^,\]]+),\s*%([\w.\"$-]+)\s*\]", rest):
                    args.append((item[0], item[1].strip('"')))
                b["phis"].append((dst, args, l))
                continue
            t = self.instr(l, b["instrs"])
            if t is not None:
                b["term"] = t
        # phi 인자는 별칭 정의가 끝난 뒤에 푼다 (뒤 블록 정의를 앞에서 참조할 수 있다)
        for n in order:
            b = blocks[n]
            b["phis"] = [(d, [(self.value(v, l), p) for v, p in args], l) for d, args, l in b["phis"]]
        # icmp(와 그 부정)는 같은 블록의 br 하나에서만 쓰여야 한다
        def branch_only(x, blk):
            if self.uses[x] != 1:
                return False
            if self.br_conds.get(x) == blk:
                return True
            return any(v == x and self.def_block.get(k) == blk and branch_only(k, blk)
                       for k, v in self.nots.items())
        for c in self.cmps:
            if not branch_only(c, self.def_block[c]):
                self.fail(c, "comparison used as a value")
        for n, t in self.types.items():
            if t == "ignored-result" and self.uses[n]:
                self.fail(n, "return value of an ignored external call is not supported")
        for n in order:
            if blocks[n]["term"] is None:
                self.fail(n, "block without terminator")
            blocks[n]["term"].pop("cond", None)
        return blocks, order

    # out-of-SSA -------------------------------------------------------------
    def out_of_ssa(self, blocks, order):
        succ = {n: [s for s in ([blocks[n]["term"]["t"], blocks[n]["term"]["f"]]
                                if blocks[n]["term"]["kind"] == "br" else
                                [blocks[n]["term"]["target"]] if blocks[n]["term"]["kind"] == "jump"
                                else [])] for n in order}

        def reads(ins):
            out = []
            for k in ("a", "b", "index"):
                o = ins.get(k)
                if o and o[0] == "var":
                    out.append(o[1])
            for o in ins.get("args", []):
                if o[0] == "var":
                    out.append(o[1])
            return out

        def term_reads(t):
            return [o[1] for o in (t.get("a"), t.get("b"), t.get("val")) if o and o[0] == "var"]

        phi_def = {n: {d for d, _, _ in blocks[n]["phis"]} for n in order}
        phi_use = defaultdict(set)                     # (pred, succ) → 쓰이는 값
        for n in order:
            for d, args, _ in blocks[n]["phis"]:
                for v, p in args:
                    if v[0] == "var":
                        phi_use[(p, n)].add(v[1])
        use_b, def_b = {}, {}
        for n in order:
            u, d = set(), set()
            for ins in blocks[n]["instrs"]:
                u |= {r for r in reads(ins) if r not in d}
                if ins.get("dst"):
                    d.add(ins["dst"])
            u |= {r for r in term_reads(blocks[n]["term"]) if r not in d}
            use_b[n], def_b[n] = u, d
        live_in = {n: set() for n in order}
        live_out = {n: set() for n in order}
        changed = True
        while changed:
            changed = False
            for n in reversed(order):
                out = set()
                for s in succ[n]:
                    out |= live_in[s] - phi_def[s]
                    out |= phi_use[(n, s)]
                inn = use_b[n] | (out - def_b[n]) | phi_def[n]
                if out != live_out[n] or inn != live_in[n]:
                    live_out[n], live_in[n], changed = out, inn, True

        interf = set()

        def add(a, b):
            if a != b:
                interf.add((min(a, b), max(a, b)))
        for n in order:
            live = set(live_out[n])
            for r in term_reads(blocks[n]["term"]):
                live.add(r)
            for ins in reversed(blocks[n]["instrs"]):
                d = ins.get("dst")
                if d:
                    for w in live:
                        add(d, w)
                    live.discard(d)
                live |= set(reads(ins))
            for a in phi_def[n]:
                for w in live | phi_def[n]:
                    add(a, w)
            if n == order[0]:
                for p in self.params:
                    for w in live | set(self.params):
                        add(p, w)

        # PHI 웹 병합 (union-find, 클래스 사이 간섭이 없을 때만)
        parent = {}

        def find(x):
            parent.setdefault(x, x)
            while parent[x] != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x
        members = defaultdict(set)

        def mem(x):
            r = find(x)
            if not members[r]:
                members[r].add(x)
            return members[r]
        for n in order:
            for d, args, _ in blocks[n]["phis"]:
                for v, _ in args:
                    if v[0] != "var":
                        continue
                    ra, rb = find(d), find(v[1])
                    if ra == rb:
                        continue
                    A, B = mem(d), mem(v[1])
                    if any((min(x, y), max(x, y)) in interf for x in A for y in B):
                        continue
                    parent[rb] = ra
                    members[ra] = A | B
                    members[rb] = set()

        # 클래스 이름: PHI 결과의 원래 이름(.숫자 제거)을 우선, 겹치면 .k
        all_vals = set(self.params)
        for n in order:
            all_vals |= phi_def[n] | def_b[n]
        phis_all = {d for n in order for d in phi_def[n]}
        cls = defaultdict(list)
        for v in all_vals:
            cls[find(v)].append(v)
        names, used = {}, set()

        def base(v):
            b = re.sub(r"(\.\d+)+$", "", v)
            return f"t{b}" if re.fullmatch(r"\d+", b) else b
        for root in sorted(cls, key=lambda r: min(cls[r])):
            ms = cls[root]
            pref = sorted(ms, key=lambda v: (v not in self.params, v not in phis_all,
                                             bool(re.fullmatch(r"\d+", v)), v))
            b = base(pref[0])
            nm, k = b, 0
            while nm in used:
                k += 1
                nm = f"{b}.{k}"
            used.add(nm)
            for v in ms:
                names[v] = nm

        def rn(o):
            return ("var", names[o[1]]) if o and o[0] == "var" else o

        def rn_ins(ins):
            ins = dict(ins)
            for k in ("a", "b", "index"):
                if k in ins:
                    ins[k] = rn(ins[k])
            if ins.get("dst"):
                ins["dst"] = names[ins["dst"]]
            if "args" in ins:
                ins["args"] = [rn(a) for a in ins["args"]]
            return ins

        n_pc = [0]
        extra = []

        def copies(src, dst):
            pairs = []
            for d, args, l in blocks[dst]["phis"]:
                for v, p in args:
                    if p == src:
                        o = rn(v)
                        if o != ("var", names[d]):
                            pairs.append((names[d], o))
            if any(("var", d) in [o for _, o in pairs] for d, _ in pairs):
                tmps = []
                for d, o in pairs:
                    n_pc[0] += 1
                    tmps.append((d, f"pc.{n_pc[0]}", o))
                return ([{"op": "copy", "dst": t, "a": o} for d, t, o in tmps] +
                        [{"op": "copy", "dst": d, "a": ("var", t)} for d, t, o in tmps])
            return [{"op": "copy", "dst": d, "a": o} for d, o in pairs]

        out_blocks = []
        for n in order:
            b = blocks[n]
            instrs = [rn_ins(i) for i in b["instrs"]]
            t = dict(b["term"])
            if t["kind"] == "br":
                t["a"], t["b"] = rn(t["a"]), rn(t["b"])
                for side in ("t", "f"):
                    cps = copies(n, t[side])
                    if cps:
                        e = f"E.{n}.{t[side]}.{side}"
                        extra.append({"name": e, "instrs": cps, "term": {"kind": "jump", "target": t[side]}})
                        t[side] = e
            elif t["kind"] == "jump":
                instrs += copies(n, t["target"])
            elif t["kind"] == "ret" and t.get("val"):
                t["val"] = rn(t["val"])
            out_blocks.append({"name": n, "instrs": instrs, "term": t})
        if blocks[order[0]]["phis"]:
            self.fail(order[0], "PHI on the function entry edge")
        return out_blocks + extra, [names.get(p, p) for p in self.params]

    def lower(self):
        blocks, order = self.parse()
        ir_blocks, params = self.out_of_ssa(blocks, order)
        return cleanup({"name": self.fname, "params": params, "entry": order[0], "blocks": ir_blocks,
                        "arrays": self.arrays, "calls": sorted(self.calls)})


# --------------------------------------------------------------------- 프로그램
def main_targets(mod):
    if "main" not in mod.funcs:
        raise V2Error("no main()")
    targets = []
    for l in mod.funcs["main"][1]:
        m = re.search(r"call (?:\w+ )*?[\w.%]+\**(?: \([^)]*\))? @([\w.$]+)\(", l)
        if m and m.group(1) in mod.funcs and m.group(1) not in IGNORED and m.group(1) not in targets:
            targets.append(m.group(1))
    return targets


def lower_program(src):
    mod = Module(emit_ll(src))
    targets = main_targets(mod)
    library, todo = {}, list(targets)
    while todo:
        name = todo.pop()
        if name in library:
            continue
        ir = Lowerer(mod, name).lower()
        library[name] = ir
        todo += [c for c in ir["calls"] if c not in library]
    return targets, library
