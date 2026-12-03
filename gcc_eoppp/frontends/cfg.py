"""
cfg.py — 프런트엔드 공통 CFG 정리 (2.0 IR, out-of-SSA 뒤).

GCC 는 GIMPLE 단계에서 이미 CFG 를 정리해서 넘긴다(cleanup_tree_cfg). clang -O0 의 IR 은
for.inc / if.end 처럼 명령이 없거나 한 갈래뿐인 블록을 그대로 남기므로, 백엔드에서 블록마다 행이
하나 이상 드는 비용을 같게 맞추려고 같은 정리를 한다. 의미는 바뀌지 않는다.

  1. 빈 jump 블록 우회     B: [] → jump C   이면 B 로 가는 간선을 C 로 바로 보낸다.
  2. 직선 병합             A → jump B, B 의 선행이 A 하나뿐이면 B 를 A 뒤에 붙인다.
  3. 도달 불가 블록 제거
"""

from v2.ir import successors


def _retarget(term, old, new):
    t = dict(term)
    for k in ("target", "t", "f"):
        if t.get(k) == old:
            t[k] = new
    return t


def cleanup(fn):
    blocks = {b["name"]: b for b in fn["blocks"]}
    order = [b["name"] for b in fn["blocks"]]
    entry = fn["entry"]
    changed = True
    while changed:
        changed = False
        # 1. 빈 jump 블록 우회 (자기 자신으로 가는 무한 루프는 건드리지 않는다)
        for n in order:
            b = blocks[n]
            if n == entry or b["instrs"] or b["term"]["kind"] != "jump" or b["term"]["target"] == n:
                continue
            tgt = b["term"]["target"]
            for m in order:
                if m != n and n in successors(blocks[m]["term"]):
                    blocks[m]["term"] = _retarget(blocks[m]["term"], n, tgt)
                    changed = True
        # 3. 도달 불가 제거
        seen, stack = set(), [entry]
        while stack:
            x = stack.pop()
            if x not in seen:
                seen.add(x)
                stack += successors(blocks[x]["term"])
        if len(seen) != len(order):
            order = [n for n in order if n in seen]
            changed = True
        # 2. 직선 병합
        preds = {n: [] for n in order}
        for n in order:
            for s in successors(blocks[n]["term"]):
                preds[s].append(n)
        for n in order:
            t = blocks[n]["term"]
            if t["kind"] != "jump":
                continue
            s = t["target"]
            if s == entry or s == n or preds[s] != [n]:
                continue
            blocks[n] = {"name": n, "instrs": blocks[n]["instrs"] + blocks[s]["instrs"],
                         "term": blocks[s]["term"]}
            order.remove(s)
            changed = True
            break
        # br 의 두 갈래가 같으면 jump
        for n in order:
            t = blocks[n]["term"]
            if t["kind"] == "br" and t["t"] == t["f"]:
                blocks[n]["term"] = {"kind": "jump", "target": t["t"]}
                changed = True
    fn = dict(fn)
    fn["blocks"] = [blocks[n] for n in order]
    return fn
