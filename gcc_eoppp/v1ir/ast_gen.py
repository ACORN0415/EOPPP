"""
ast_gen.py — v1 생성기(generator.py EFlowGenerator)의 거부 조건을 ast_cfg 의 간이 CFG 위에서 재현한다.

  generation_check(blocks) -> [범주] (v1 처럼 첫 실패 하나만; 없으면 [])

v1 순서: 계산 루프 수 → 루프 이전 상수 접기 → 루프 이후 효과 → (MAC 아니면) 루프 의존 검사
        → 스트림(배열 인덱스) → 반환값 위치 → 비합산 연산 형태.
CFG 는 SSA 가 아니므로 SSA 정의(def_stmt)는 '유일한 대입' / '같은 반복 안 직전 대입' 으로 근사한다.
"""
from ast_cfg import natural_loops

CMP = {">": lambda a, b: a > b, ">=": lambda a, b: a >= b, "<": lambda a, b: a < b,
       "<=": lambda a, b: a <= b, "==": lambda a, b: a == b, "!=": lambda a, b: a != b}
ARITH = {"+", "-", "*", "<<", ">>"}


class Fail(Exception):
    def __init__(self, cat, msg):
        self.cat, self.msg = cat, msg


def wrap(x):
    return ((int(x) + (1 << 31)) % (1 << 32)) - (1 << 31)


class Gen:
    def __init__(self, blocks):
        self.blocks = blocks
        self.by = {b.id: b for b in blocks}
        self.defs, self.vdefs = {}, {}               # tmp → [대입], 변수 이름 → [대입]
        for b in blocks:
            for s in b.stmts:
                if s["k"] == "as" and s["lhs"][0] in ("t", "v"):
                    d = self.defs if s["lhs"][0] == "t" else self.vdefs
                    d.setdefault(s["lhs"][1], []).append(s)

    # ---------------------------------------------------- generator._get_clean_name / _get_base_var_name
    def clean(self, o, depth=0):
        if o[0] == "c":
            return str(o[1])
        if o[0] == "v":
            return o[2]
        if o[0] == "m":
            if o[1] == "array":
                return "%s[%s]" % (o[2], self.clean(o[3]) if o[3] else "0")
            return o[2] if o[1] == "global" else "unknown"
        ds = self.defs.get(o[1], [])
        if len(ds) == 1 and len(ds[0]["rhs"]) == 1 and depth < 30:
            return self.clean(ds[0]["rhs"][0], depth + 1)
        return "ssa_%d" % o[1]

    @staticmethod
    def base(o):
        if o[0] == "v" or (o[0] == "m" and o[1] in ("global", "deref")):
            return o[2]
        return None

    @staticmethod
    def sym(s):
        """generator._get_op_symbol(exprcode): 클래스 이름 부분 문자열로 고른다. IntegerCst → '>=',
        NegateExpr·ComponentRef → '!=', 그 밖의 단항(복사·변환·적재)과 / % & | ^ ~ → '+' (기본값)."""
        op = s["op"]
        if op == "const":
            return ">="
        if op == "neg" or (op == "load" and s["rhs"][0][1] == "member"):
            return "!="
        return op if op in ARITH or op in CMP else "+"

    def is_load(self, s):
        return s["op"] == "load" and s["rhs"][0][1] == "array"

    # ---------------------------------------------------- 영역 (generator._analyze_regions)
    def noncompute(self, b):
        s = b.stmts[-1]
        names = set()
        for side in (s["a"], s["b"]):
            nm = self.clean(side)
            if nm not in ("0", "unknown"):
                names.add(nm)
            if self.base(side):
                names.add(self.base(side))
        for d, _ in b.succs:
            has_call = any(x["k"] == "call" for x in d.stmts)
            for x in d.stmts:
                if x["k"] != "as" or self.sym(x) not in ("+", "-", "*"):
                    continue
                lb = self.base(x["lhs"])
                if has_call and lb is None:
                    continue
                if lb and lb in names and any(self.base(r) == lb for r in x["rhs"]):
                    continue
                return False
        return True

    def conds(self, ids):
        return [self.by[i] for i in sorted(ids) if self.by[i].stmts and self.by[i].stmts[-1]["k"] == "cond"]

    def regions(self):
        comp = [(h, body) for h, body in natural_loops(self.blocks)
                if any(not self.noncompute(b) for b in self.conds(body))]
        if len(comp) > 1:
            raise Fail("multi_loop", "%d computational loops" % len(comp))
        self.header, self.loop = comp[0] if comp else (None, set())
        self.post, work = set(), [s.id for i in self.loop for s, _ in self.by[i].succs if s.id not in self.loop]
        while work:
            i = work.pop()
            if i in self.post or i in self.loop:
                continue
            self.post.add(i)
            work.extend(s.id for s, _ in self.by[i].succs)
        self.fold()
        self.check_post()

    def fold(self):
        """generator._fold_pre_loop: 진입점부터 실행 순서대로 상수 접기."""
        vals, self.folded = {}, {}

        def val(o):
            return o[1] if o[0] == "c" else vals.get(o[:2]) if o[0] in ("t", "v") else None

        b, steps = self.blocks[0], 0
        while b is not None and b.id not in self.loop:
            steps += 1
            if steps > 100000:
                raise Fail("preloop_nonconst", "control flow before the loop does not terminate")
            nxt = None
            for s in b.stmts:
                if s["k"] == "as":
                    if s["lhs"][0] == "m":
                        raise Fail("preloop_nonconst", "memory write before the loop")
                    v = None
                    if len(s["rhs"]) == 1 and s["op"] in ("const", "copy", "cast"):
                        v = val(s["rhs"][0])
                    elif len(s["rhs"]) == 2 and s["op"] in ARITH:
                        a, c = val(s["rhs"][0]), val(s["rhs"][1])
                        if a is not None and c is not None and not (s["op"] in ("<<", ">>") and not 0 <= c < 32):
                            v = wrap({"+": a + c, "-": a - c, "*": a * c}[s["op"]] if s["op"] in "+-*"
                                     else a << c if s["op"] == "<<" else a >> c)
                    if v is None:
                        raise Fail("preloop_nonconst", "not constant before the loop (%s)" % s["op"])
                    vals[s["lhs"][:2]] = v
                    if s["lhs"][0] == "v":
                        self.folded[s["lhs"][2]] = v
                elif s["k"] == "cond":
                    a, c = val(s["a"]), val(s["b"])
                    if a is None or c is None:
                        raise Fail("preloop_nonconst", "non-constant condition before the loop")
                    taken = CMP[s["op"]](a, c)
                    nxt = next(d for d, f in b.succs if f == taken)
                elif s["k"] == "ret":
                    return
                elif s["k"] == "call":
                    raise Fail("preloop_nonconst", "call before the loop: %s" % s["name"])
            if nxt is None:
                if len(b.succs) != 1:
                    if not b.succs:
                        return
                    raise Fail("preloop_nonconst", "branch before the loop")
                nxt = b.succs[0][0]
            b = nxt

    def ret_stmts(self):
        return [s for b in self.blocks for s in b.stmts if s["k"] == "ret"]

    def check_post(self):
        """generator._check_post_loop: 반환 변수(복사 사슬 포함)와 메모리 쓰기."""
        self.ret_bases = set()
        for r in self.ret_stmts():
            node, guard = r["v"], 0
            while node and node[0] in ("t", "v") and guard < 50:
                guard += 1
                if node[0] == "v":
                    self.ret_bases.add(node[2])
                ds = (self.defs if node[0] == "t" else self.vdefs).get(node[1], [])
                if len(ds) == 1 and len(ds[0]["rhs"]) == 1:
                    node = ds[0]["rhs"][0]
                else:
                    break
        for i in self.post:
            for s in self.by[i].stmts:
                if s["k"] != "as":
                    continue
                if s["lhs"][0] == "m":
                    raise Fail("post_loop_effect", "memory write after the loop")
                if self.base(s["lhs"]) in self.ret_bases:
                    raise Fail("post_loop_effect", "return value %s modified after the loop" % s["lhs"][2])

    # ---------------------------------------------------- 특징 (generator._analyze_ir)
    def loop_assigns(self):
        return [(b, s) for b in self.blocks if b.id in self.loop for s in b.stmts if s["k"] == "as"]

    def features(self):
        const, reassigned, outs, ins = {}, set(), set(), set()
        for _, s in self.loop_assigns():
            lb = self.base(s["lhs"])
            if len(s["rhs"]) == 1 and s["rhs"][0][0] == "c":
                if lb:
                    const[lb] = s["rhs"][0][1]
            elif lb and not (len(s["rhs"]) == 1 and self.base(s["rhs"][0]) == lb):
                reassigned.add(lb)
            if s["lhs"][0] == "m" and s["lhs"][1] == "array":
                outs.add(s["lhs"][2])
            ins |= {r[2] for r in s["rhs"] if r[0] == "m" and r[1] == "array"}
        const.update(self.folded)
        self.init_vals = dict(const)
        tc = self.true_consts = {k: v for k, v in const.items() if k not in reassigned}
        coeff, add_used, mults = {}, set(), []
        for _, s in self.loop_assigns():
            sy = self.sym(s)
            if sy == "*" and len(s["rhs"]) == 2:
                mults.append(s)
                for node in (s["rhs"][1], s["rhs"][0]):
                    nm = self.clean(node)
                    if nm in tc:
                        coeff[nm] = tc[nm]
                        break
                    if node[0] == "c":
                        k = next((k for k, v in tc.items() if v == node[1] and k not in coeff), "imm=%d" % node[1])
                        coeff[k] = node[1]
                        break
            elif sy in ("+", "-") and len(s["rhs"]) == 2:
                add_used |= {self.clean(r) for r in s["rhs"]} & set(tc)
        for b in self.conds(self.loop):
            add_used |= {self.clean(b.stmts[-1][x]) for x in "ab"} & set(tc)
        for k in add_used:
            coeff.pop(k, None)
        for k, v in tc.items():
            if k not in add_used:
                coeff.setdefault(k, v)
        taps = [s for s in mults if coeff and any(self.clean(r) in coeff for r in s["rhs"])]
        self.has_mac = bool(mults and coeff and taps and outs and ins)
        self.out_base = sorted(outs)[0] if outs else None   # MAC 환원 트리의 뿌리 = 이름순 첫 출력 배열
        self.skip = {b.id for b in self.conds(self.loop) if self.noncompute(b)}
        # 레지스터 맵 이름 (generator._augment_regs_from_gimple 의 add_mode_vars)
        ign, reg = set(coeff), set()
        ok = lambda n: n not in ("0", "unknown") and not n.startswith("ssa_") and not n.lstrip("-").isdigit()
        for _, s in self.loop_assigns():
            reg.add(self.clean(s["lhs"]))
            if len(s["rhs"]) == 2 and self.sym(s) in ("+", "-") or len(s["rhs"]) == 1:
                reg |= {self.clean(r) for r in s["rhs"]}
        reg = {n for n in reg if ok(n) and n not in ign}
        for b in self.conds(self.loop):
            if b.id not in self.skip:
                reg |= {n for n in (self.clean(b.stmts[-1]["a"]), self.clean(b.stmts[-1]["b"])) if ok(n)}
        self.reg = reg

    # ---------------------------------------------------- 같은 반복 안 정의 (SSA def 근사)
    def reaching(self, blk, idx, name):
        """blk 의 idx 번째 문장 직전에 같은 반복 안에서 name 에 마지막으로 대입한 문장 (헤더·합류점 = PHI → None)."""
        b, i = blk, idx
        while True:
            for s in reversed(b.stmts[:i]):
                if s["k"] == "as" and s["lhs"][0] == "v" and s["lhs"][2] == name:
                    return s
            if b.id == self.header or len(b.preds) != 1 or b.preds[0].id not in self.loop:
                return None
            b = b.preds[0]
            i = len(b.stmts)

    def value_def(self, node, where, depth=0):
        """generator._value_def: 이번 반복에 계산된 산술 결과의 정의문 (복사는 따라감)."""
        while depth < 30:
            if node[0] == "t":
                ds = self.defs.get(node[1], [])
                s = ds[0] if len(ds) == 1 and id(ds[0]) in self.loop_stmts else None
            elif node[0] == "v":
                s = self.reaching(where[0], where[1], node[2])
            else:
                return None
            if s is None or self.is_load(s):
                return None
            if len(s["rhs"]) == 1 and s["op"] in ("const", "copy", "cast"):
                node, depth = s["rhs"][0], depth + 1
                where = self.where[id(s)]
                continue
            return s
        return None

    def sum_leaves(self, node, where, depth=0):
        d = self.value_def(node, where)
        if d is None:
            return [node]
        if depth > 30 or len(d["rhs"]) != 2 or self.sym(d) != "+":
            return None
        out = []
        for o in d["rhs"]:
            sub = self.sum_leaves(o, self.where[id(d)], depth + 1)
            if sub is None:
                return None
            out += sub
        return out

    # ---------------------------------------------------- generator._check_loop_dependencies
    def has_core(self, o):
        if o[0] not in ("t", "v"):
            return True
        nm = self.clean(o)
        return nm in self.reg or nm in self.true_consts or nm.lstrip("-").isdigit()

    def leaves_ok(self, leaves):
        if leaves is None:
            return False
        for lf in leaves:
            if not self.has_core(lf):
                raise Fail("no_core", "operand %s has no core" % self.clean(lf))
        names = [self.clean(lf) for lf in leaves]
        if len(set(names)) != len(names):
            raise Fail("same_iter_dep", "sums the same core twice")
        return True

    def dependencies(self):
        assigned = {s["lhs"][2] for _, s in self.loop_assigns() if s["lhs"][0] == "v"}
        read_names = {self.clean(r) for _, s in self.loop_assigns() if s["lhs"][0] in ("t", "v") for r in s["rhs"]}
        for b in self.conds(self.loop):
            if b.id in self.skip:
                continue
            s = b.stmts[-1]
            ex_t = any(f is True and d.id not in self.loop for d, f in b.succs)
            ex_f = any(f is False and d.id not in self.loop for d, f in b.succs)
            if not ex_t and not ex_f:
                raise Fail("cond_without_exit", "'if' inside the loop body without exit")
            if ex_t and ex_f:
                raise Fail("both_exit", "both branches leave the loop")
            rb = s["b"]
            if rb[0] in ("t", "v"):
                nm = self.clean(rb)
                if self.value_def(rb, (b, len(b.stmts) - 1)) is not None or nm in assigned:
                    raise Fail("bound_changes", "loop bound %s changes inside the loop" % nm)
                if nm in read_names:
                    raise Fail("bound_in_arith", "loop bound %s is also used in arithmetic" % nm)
            elif rb[0] != "c":
                raise Fail("bound_unsupported", "unsupported loop bound")
            if b.id == self.header and s["a"][0] == "v" and s["a"][2] in assigned:
                init = self.folded.get(s["a"][2])
                bound = rb[1] if rb[0] == "c" else self.folded.get(self.clean(rb))
                if init is None or bound is None:
                    raise Fail("first_test_unknown", "cannot verify the first loop test")
                if CMP[s["op"]](init, bound) == ex_t:
                    raise Fail("zero_trip", "loop executes zero times")
                continue
            seen, work = set(), [d.id for d, _ in b.succs if d.id in self.loop]
            while work:
                i = work.pop()
                if i in seen or i == self.header:
                    continue
                seen.add(i)
                for st in self.by[i].stmts:
                    if st["k"] == "as" and (st["lhs"][0] == "m" and st["lhs"][1] == "array" or
                                            self.base(st["lhs"]) in self.ret_bases):
                        raise Fail("observable_after_exit", "%s after exit condition changes an observable "
                                   "result" % self.clean(st["lhs"]))
                work.extend(d.id for d, _ in self.by[i].succs if d.id in self.loop)
        for b, s in self.loop_assigns():
            if id(s) in self.nonfinal:
                continue
            name, lhs = self.clean(s["lhs"]), s["lhs"]
            if not (lhs[0] == "m" and lhs[1] == "array" or name in self.reg):
                if lhs[0] == "t" or self.base(lhs) is None:
                    continue
                raise Fail("no_core", "assignment to %s in the loop has no core" % name)
            if len(s["rhs"]) == 1 and s["rhs"][0][0] == "c":
                raise Fail("const_assign_in_loop", "constant assignment %s inside the loop" % name)
            w = self.where[id(s)]
            if len(s["rhs"]) == 2 and self.sym(s) == "+":
                l0, l1 = self.sum_leaves(s["rhs"][0], w), self.sum_leaves(s["rhs"][1], w)
                if l0 is None or l1 is None or not self.leaves_ok(l0 + l1):
                    raise Fail("same_iter_dep", "%s reads a value computed earlier in the same iteration" % name)
                continue
            if len(s["rhs"]) == 1 and s["rhs"][0][0] in ("t", "v"):
                d = self.value_def(s["rhs"][0], w)
                if d is not None:
                    ds = self.sym(d)
                    dw = self.where[id(d)]
                    if ds == "+":
                        ok = self.leaves_ok(self.sum_leaves(s["rhs"][0], w))
                    elif ds == "-" and len(d["rhs"]) == 2:
                        ok = all(self.value_def(o, dw) is None for o in d["rhs"]) and self.leaves_ok(list(d["rhs"]))
                    else:
                        ok = False
                    if not ok:
                        raise Fail("same_iter_dep", "%s copies a value computed earlier in the same iteration" % name)
                    continue
            for o in s["rhs"]:
                if self.value_def(o, w) is not None:
                    raise Fail("same_iter_dep", "%s reads %s computed earlier in the same iteration"
                               % (name, self.clean(o)))
                if not self.has_core(o):
                    raise Fail("no_core", "operand %s of %s has no core" % (self.clean(o), name))

    # ---------------------------------------------------- generator._plan_generic_streams
    def streams(self):
        counters = set()
        for _, s in self.loop_assigns():
            if len(s["rhs"]) == 2 and self.sym(s) == "+":
                a, b = s["rhs"]
                lb = self.base(s["lhs"])
                for x, y in ((a, b), (b, a)):
                    if y == ("c", 1) and lb and self.base(x) == lb:
                        counters.add(lb)
        reads, writes = set(), set()
        for b, s in self.loop_assigns():
            if any(x["k"] == "call" for x in b.stmts):
                continue
            for node, w in [(s["lhs"], True)] + [(r, False) for r in s["rhs"]]:
                if node[0] != "m" or node[1] != "array":
                    continue
                idx = self.clean(node[3]) if node[3] else "0"
                if idx not in counters:
                    raise Fail("index_not_counter", "array index %s[%s] is not the loop counter" % (node[2], idx))
                if int(self.init_vals.get(idx, 0)) != 0:
                    raise Fail("counter_start_nonzero", "loop counter %s does not start at 0" % idx)
                (writes if w else reads).add(node[2])
        if reads & writes:
            raise Fail("inplace_array", "array %s is both read and written" % sorted(reads & writes)[0])

    # ---------------------------------------------------- generator._locate_return_value
    def return_value(self):
        for r in self.ret_stmts():
            if r["v"] is None or r["v"][0] == "c":
                continue
            nm = self.clean(r["v"])
            if not nm.lstrip("-").isdigit() and nm not in self.reg and nm not in self.true_consts:
                raise Fail("ret_not_in_core", "return value %s is not held in any core" % nm)

    # ---------------------------------------------------- generator._pass_generic_assign (비합산 연산)
    def nonsum(self):
        for b, s in self.loop_assigns():
            lhs = self.clean(s["lhs"])
            if lhs not in self.reg and not (s["lhs"][0] == "m" and s["lhs"][1] == "array"):
                continue
            if id(s) in self.nonfinal or (len(s["rhs"]) == 1 and s["rhs"][0][0] == "c"):
                continue
            if self.has_mac and (s["lhs"][0] != "m" or s["lhs"][2] == self.out_base):
                continue                                  # MAC 경로가 관리하는 코어 (skip_indices)
            op2, sy = None, ""
            if len(s["rhs"]) == 2:
                op1, op2, sy = self.clean(s["rhs"][0]), self.clean(s["rhs"][1]), self.sym(s)
            else:
                r0 = s["rhs"][0]
                op1 = self.clean(r0)
                d = self.value_def(r0, self.where[id(s)]) if r0[0] in ("t", "v") else None
                if d is not None and len(d["rhs"]) == 2:
                    sy, op1, op2 = self.sym(d), self.clean(d["rhs"][0]), self.clean(d["rhs"][1])
            if sy in ("*", "<<", ">>"):
                imm = op2 is not None and (op2.lstrip("-").isdigit() or op2 in self.true_consts)
                if op1 != lhs or not imm:
                    raise Fail("nonsum_op", "%s = %s %s %s: non-summation op must update its own core with "
                               "a constant operand" % (lhs, op1, sy, op2))

    def run(self):
        self.regions()
        self.loop_stmts = {id(s) for b in self.blocks if b.id in self.loop for s in b.stmts}
        self.where = {id(s): (b, i) for b in self.blocks for i, s in enumerate(b.stmts)}
        last = {}
        for b, s in self.loop_assigns():
            if s["lhs"][0] == "v":
                last[s["lhs"][2]] = s
        self.nonfinal = {id(s) for _, s in self.loop_assigns()
                         if s["lhs"][0] == "v" and last[s["lhs"][2]] is not s}
        self.features()
        if not self.has_mac:
            self.dependencies()
            self.streams()
        self.return_value()
        self.nonsum()


def generation_check(blocks):
    try:
        Gen(blocks).run()
    except Fail as f:
        return [f.cat], f.msg
    return [], None
