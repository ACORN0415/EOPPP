"""
propagate.py — 프런트엔드 무관 2.0 IR 스칼라 정리 (인라이닝 뒤, 스트림 검사 앞).

  EOPPP_V2_PROPAGATE=1 일 때만 켠다 (기본 꺼짐 → 기존 출력 그대로).

  1. 조건부 상수 전파 (SCCP, 비-SSA 데이터 흐름)   실행 가능한 간선만 따라 변수별 상수를 모은다.
     접기는 ir.Interpreter 의미 그대로: add/sub/mul 은 wrap32, shl/shr 은 0 ≤ k < 32 일 때만
     (그 밖은 백엔드가 거부하는 형태라 그대로 둔다). 두 피연산자가 상수인 br 은 jump 로,
     실행되지 않는 블록은 지운다. 배열 첨자에는 상수를 넣지 않는다 (S4: 상수 첨자는 스트림이 아님).
  2. 복사 전파 (가용 복사, 교집합)               x = y 뒤 x 를 읽는 곳을 y 로 바꾼다.
  3. 복사 합치기                                t = e; …; x = t  (t 는 정의·사용 하나, 그 사이 x 를
     읽거나 쓰지 않음) → x = e.
  4. 죽은 코드 제거 (mark–sweep)                 store/load 첨자/br/ret/call 인자에서 거슬러
     쓰이는 변수만 남기고 나머지 순수 대입(copy/add/sub/mul/shl/shr)을 지운다 — 루프를 도는 죽은
     누산기도 지운다. load·store·call 은 지우지 않는다 (A-bank 주소 증가·순서 보존).
  5. CFG 정리                                    빈 jump 블록 우회, 같은 목표 br → jump, 직선 병합,
     도달 불가 제거. 진입 블록과 recursion.py 의 trap 블록은 보존.

부수 효과(load/store/call)는 동적 실행 횟수·순서가 바뀌지 않는다: 지우는 블록은 SCCP 가
실행 불가로 증명한 블록뿐이고, 접는 분기는 모든 실행에서 같은 방향이다.
"""

import copy
import os

try:
    from .ir import wrap32, CMP, instr_reads, term_reads, successors
    from .streams import reuse_loads
    from .optimize import liveness
except ImportError:
    from optimize import liveness
    from ir import wrap32, CMP, instr_reads, term_reads, successors
    from streams import reuse_loads

PURE = {"copy", "add", "sub", "mul", "shl", "shr"}
ARITH = {"add", "sub", "mul", "shl", "shr"}


def enabled():
    return os.environ.get("EOPPP_V2_PROPAGATE", "0").lower() in ("1", "on", "yes", "true")


# ------------------------------------------------------------------ 공통
def _preds(fn):
    p = {b["name"]: [] for b in fn["blocks"]}
    for b in fn["blocks"]:
        for s in successors(b["term"]):
            p[s].append(b["name"])
    return p


def _fold(op, a, b):
    """상수 a op b → 값, 접을 수 없으면 None (Interpreter 와 같은 의미)."""
    if op == "add":
        return wrap32(a + b)
    if op == "sub":
        return wrap32(a - b)
    if op == "mul":
        return wrap32(a * b)
    if op in ("shl", "shr") and 0 <= b < 32:
        return wrap32(a << b) if op == "shl" else wrap32(a >> b)
    return None


def _simplify(ins):
    """대수 항등식: x+0, 0+x, x-0, x*1, 1*x, x<<0, x>>0 → copy x;  x*0, 0*x → 0."""
    op, a, b = ins["op"], ins.get("a"), ins.get("b")
    if op not in ARITH:
        return ins
    if op == "add" and b == ("const", 0) or op in ("sub", "shl", "shr") and b == ("const", 0) \
            or op == "mul" and b == ("const", 1):
        return {"op": "copy", "dst": ins["dst"], "a": a}
    if op in ("add", "mul") and a == (("const", 0) if op == "add" else ("const", 1)):
        return {"op": "copy", "dst": ins["dst"], "a": b}
    if op == "mul" and (a == ("const", 0) or b == ("const", 0)):
        return {"op": "copy", "dst": ins["dst"], "a": ("const", 0)}
    return ins


def _norm(fn):
    """피연산자를 튜플로 (JSON 에서 읽은 리스트와 비교가 같도록)."""
    for b in fn["blocks"]:
        for ins in b["instrs"]:
            for k in ("a", "b", "index"):
                if ins.get(k) is not None:
                    ins[k] = tuple(ins[k])
            if "args" in ins:
                ins["args"] = [tuple(x) for x in ins["args"]]
        t = b["term"]
        for k in ("a", "b", "val"):
            if t.get(k) is not None:
                t[k] = tuple(t[k])


# ------------------------------------------------------------------ 1. SCCP
def _transfer_const(env, ins):
    op, d = ins["op"], ins.get("dst")
    if not d:
        return
    val = None
    if op == "copy":
        o = ins["a"]
        val = wrap32(o[1]) if o[0] == "const" else env.get(o[1])
    elif op in ARITH:
        a, b = ins["a"], ins["b"]
        av = wrap32(a[1]) if a[0] == "const" else env.get(a[1])
        bv = wrap32(b[1]) if b[0] == "const" else env.get(b[1])
        if av is not None and bv is not None:
            val = _fold(op, av, bv)
        elif op == "mul" and (av == 0 or bv == 0):
            val = 0
    if val is None:
        env.pop(d, None)
    else:
        env[d] = val


def _const_of(env, o):
    if o is None:
        return None
    return wrap32(o[1]) if o[0] == "const" else env.get(o[1])


def sccp(fn):
    blocks = {b["name"]: b for b in fn["blocks"]}
    preds = _preds(fn)
    out_env = {}                                   # 블록 → 출구 상수 환경 (없으면 아직 미도달)
    live_edges = set()
    work = [fn["entry"]]
    reached = set()

    def in_env(n):
        if n == fn["entry"]:
            return {}                              # 매개변수·초기화 안 된 값은 모름
        envs = [out_env[p] for p in preds[n] if (p, n) in live_edges and p in out_env]
        if not envs:
            return None
        e = dict(envs[0])
        for o in envs[1:]:
            e = {v: c for v, c in e.items() if o.get(v) == c}
        return e

    while work:
        n = work.pop()
        env = in_env(n)
        if env is None:
            continue
        reached.add(n)
        for ins in blocks[n]["instrs"]:
            _transfer_const(env, ins)
        t = blocks[n]["term"]
        succ = successors(t)
        if t["kind"] == "br":
            a, b = _const_of(env, t["a"]), _const_of(env, t["b"])
            if a is not None and b is not None:
                succ = [t["t"] if CMP[t["cmp"]](a, b) else t["f"]]
        changed = out_env.get(n) != env
        out_env[n] = env
        for s in succ:
            if (n, s) not in live_edges or changed:
                live_edges.add((n, s))
                work.append(s)

    changed = False
    new_blocks = []
    for b in fn["blocks"]:
        n = b["name"]
        if n not in reached:
            changed = True
            continue
        env = in_env(n)
        instrs = []
        for ins in b["instrs"]:
            ins = dict(ins)
            for k in ("a", "b"):
                if k in ins and ins[k] is not None and ins[k][0] == "var":
                    c = env.get(ins[k][1])
                    if c is not None:
                        ins[k] = ("const", c)
            if "args" in ins:
                ins["args"] = [("const", env[o[1]]) if o[0] == "var" and o[1] in env else o
                               for o in ins["args"]]
            # 첨자(index)는 바꾸지 않는다
            if ins["op"] in ARITH and ins["a"][0] == ins["b"][0] == "const":
                v = _fold(ins["op"], wrap32(ins["a"][1]), wrap32(ins["b"][1]))
                if v is not None:
                    ins = {"op": "copy", "dst": ins["dst"], "a": ("const", v)}
            ins = _simplify(ins)
            if ins != b["instrs"][len(instrs)]:
                changed = True
            _transfer_const(env, ins)
            instrs.append(ins)
        t = dict(b["term"])
        for k in ("a", "b", "val"):
            if t.get(k) is not None and t[k][0] == "var" and t[k][1] in env:
                t[k] = ("const", env[t[k][1]])
                changed = True
        if t["kind"] == "br" and t["a"][0] == t["b"][0] == "const":
            t = {"kind": "jump", "target": t["t"] if CMP[t["cmp"]](t["a"][1], t["b"][1]) else t["f"]}
            changed = True
        new_blocks.append({"name": n, "instrs": instrs, "term": t})
    fn["blocks"] = new_blocks
    return changed


# ------------------------------------------------------------------ 2. 복사 전파
def copy_propagate(fn):
    blocks = {b["name"]: b for b in fn["blocks"]}
    preds = _preds(fn)
    order = [b["name"] for b in fn["blocks"]]

    def transfer(facts, ins):
        d = ins.get("dst")
        if d:
            facts = {f for f in facts if d not in f}
            if ins["op"] == "copy" and ins["a"][0] == "var" and ins["a"][1] != d:
                facts.add((d, ins["a"][1]))
        return facts

    out = {n: None for n in order}                 # None = ⊤ (아직 계산 안 됨)
    changed = True
    while changed:
        changed = False
        for n in order:
            if n == fn["entry"]:
                facts = set()
            else:
                ins_ = [out[p] for p in preds[n] if out[p] is not None]
                facts = set.intersection(*ins_) if ins_ else None
                if facts is None:
                    continue
            for ins in blocks[n]["instrs"]:
                facts = transfer(facts, ins)
            if facts != out[n]:
                out[n], changed = facts, True

    modified = False
    for n in order:
        if n == fn["entry"]:
            facts = set()
        else:
            ins_ = [out[p] for p in preds[n] if out[p] is not None]
            facts = set.intersection(*ins_) if ins_ else set()
        alias = None

        def sub(o):
            nonlocal modified
            if o is not None and o[0] == "var" and o[1] in alias:
                modified = True
                return ("var", alias[o[1]])
            return o

        b = blocks[n]
        new = []
        for ins in b["instrs"]:
            alias = dict(facts)
            ins = dict(ins)
            for k in ("a", "b", "index"):
                if k in ins:
                    ins[k] = sub(ins[k])
            if "args" in ins:
                ins["args"] = [sub(o) for o in ins["args"]]
            new.append(ins)
            facts = transfer(facts, ins)
        alias = dict(facts)
        t = dict(b["term"])
        for k in ("a", "b", "val"):
            if k in t:
                t[k] = sub(t[k])
        b["instrs"], b["term"] = new, t
    return modified


# ------------------------------------------------------------------ 3. 복사 합치기
def coalesce(fn):
    ndef, nuse = {}, {}
    params = set(fn.get("params", []))
    for b in fn["blocks"]:
        for ins in b["instrs"]:
            for v in instr_reads(ins):
                nuse[v] = nuse.get(v, 0) + 1
            if ins.get("dst"):
                ndef[ins["dst"]] = ndef.get(ins["dst"], 0) + 1
        for v in term_reads(b["term"]):
            nuse[v] = nuse.get(v, 0) + 1
    changed = False
    for b in fn["blocks"]:
        instrs = b["instrs"]
        k = 0
        while k < len(instrs):
            c = instrs[k]
            if c["op"] == "copy" and c["a"][0] == "var":
                t, x = c["a"][1], c["dst"]
                if t != x and t not in params and ndef.get(t) == 1 and nuse.get(t) == 1:
                    j = next((j for j in range(k - 1, -1, -1) if instrs[j].get("dst") == t), None)
                    if j is not None and all(
                            x not in instr_reads(instrs[m]) and instrs[m].get("dst") != x
                            for m in range(j + 1, k)):
                        d = dict(instrs[j])
                        d["dst"] = x
                        instrs[j] = d
                        del instrs[k]
                        changed = True
                        continue
            k += 1
    return changed


# ------------------------------------------------------------------ 4. 죽은 코드
def dce(fn):
    useful = set()
    defs = {}
    for b in fn["blocks"]:
        useful.update(term_reads(b["term"]))
        for ins in b["instrs"]:
            if ins["op"] not in PURE:                       # load/store/call: 부수 효과
                useful.update(instr_reads(ins))
            elif ins.get("dst"):
                defs.setdefault(ins["dst"], []).append(ins)
    work = list(useful)
    while work:
        v = work.pop()
        for ins in defs.get(v, []):
            for r in instr_reads(ins):
                if r not in useful:
                    useful.add(r)
                    work.append(r)
    changed = False
    _, outgoing = liveness(fn)                              # 흐름 민감: 덮어써지기 전에 안 읽히는 대입
    for b in fn["blocks"]:
        live, kept = outgoing[b["name"]] | set(term_reads(b["term"])), []
        for ins in reversed(b["instrs"]):
            d = ins.get("dst")
            if ins["op"] in PURE and d not in live:
                changed = True
                continue
            kept.append(ins)
            live = (live - {d}) | set(instr_reads(ins))
        b["instrs"] = kept[::-1]
    for b in fn["blocks"]:
        kept = [i for i in b["instrs"] if i["op"] not in PURE or i["dst"] in useful]
        kept = [i for i in kept if not (i["op"] == "copy" and i["a"] == ("var", i["dst"]))]
        if len(kept) != len(b["instrs"]):
            b["instrs"] = kept
            changed = True
    return changed


# ------------------------------------------------------------------ 5. CFG
def cfg_cleanup(fn):
    blocks = {b["name"]: b for b in fn["blocks"]}
    order = [b["name"] for b in fn["blocks"]]
    entry = fn["entry"]
    keep = set(fn.get("traps", {})) | {entry}
    any_change = False

    def retarget(t, old, new):
        t = dict(t)
        for k in ("target", "t", "f"):
            if t.get(k) == old:
                t[k] = new
        return t

    changed = True
    while changed:
        changed = False
        for n in order:                                   # br 두 갈래가 같으면 jump
            t = blocks[n]["term"]
            if t["kind"] == "br" and t["t"] == t["f"]:
                blocks[n]["term"] = {"kind": "jump", "target": t["t"]}
                changed = True
        for n in order:                                   # 빈 jump 블록 우회
            b = blocks[n]
            if n in keep or b["instrs"] or b["term"]["kind"] != "jump" or b["term"]["target"] == n:
                continue
            tgt = b["term"]["target"]
            for m in order:
                if m != n and n in successors(blocks[m]["term"]):
                    blocks[m]["term"] = retarget(blocks[m]["term"], n, tgt)
                    changed = True
        seen, stack = set(), [entry]                      # 도달 불가 제거
        while stack:
            x = stack.pop()
            if x not in seen:
                seen.add(x)
                stack += successors(blocks[x]["term"])
        if len(seen) != len(order):
            order = [n for n in order if n in seen]
            changed = True
        preds = {n: [] for n in order}                    # 직선 병합
        for n in order:
            for s in successors(blocks[n]["term"]):
                preds[s].append(n)
        for n in order:
            t = blocks[n]["term"]
            if t["kind"] != "jump":
                continue
            s = t["target"]
            if s in keep or s == n or preds[s] != [n]:
                continue
            blocks[n] = {"name": n, "instrs": blocks[n]["instrs"] + blocks[s]["instrs"],
                         "term": blocks[s]["term"]}
            order.remove(s)
            changed = True
            break
        any_change |= changed
    fn["blocks"] = [blocks[n] for n in order]
    if fn.get("traps"):
        fn["traps"] = {k: v for k, v in fn["traps"].items() if k in blocks and k in order}
    return any_change


# ------------------------------------------------------------------ 진입점
def _rounds(fn, limit=20):
    for _ in range(limit):
        ch = sccp(fn)
        ch |= copy_propagate(fn)
        ch |= coalesce(fn)
        ch |= dce(fn)
        ch |= cfg_cleanup(fn)
        if not ch:
            break
    return fn


def propagate(fn):
    """새 IR 함수를 돌려준다 (입력은 바꾸지 않는다)."""
    fn = copy.deepcopy(fn)
    _norm(fn)
    _rounds(fn)
    fn = reuse_loads(fn)                 # 첨자 복사가 합쳐져 같은 a[i] 읽기가 드러날 수 있다
    _rounds(fn)
    return fn


def maybe_propagate(fn):
    """EOPPP_V2_PROPAGATE=1 일 때만 propagate (main.py / frontends/pipeline.py 공통 연결점)."""
    return propagate(fn) if enabled() else fn
