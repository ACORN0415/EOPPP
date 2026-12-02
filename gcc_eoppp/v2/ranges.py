"""Signed interval analysis for selecting overflow-safe short comparisons.

Missing bounds mean the full signed 32-bit range. Joins widen after eight
updates to thresholds from program literals, so loops converge while retaining
common induction-variable bounds without assuming a bounded iteration count.
"""

from collections import deque

from .ir import successors


MIN, MAX = -(1 << 31), (1 << 31) - 1
TOP = (MIN, MAX)


def bounds(state, operand):
    return (operand[1], operand[1]) if operand[0] == "const" else state.get(operand[1], TOP)


def transfer(state, ins):
    state = dict(state)
    dst = ins.get("dst")
    if not dst:
        return state
    op = ins["op"]
    result = TOP
    if op == "copy":
        result = bounds(state, ins["a"])
    elif op in ("add", "sub", "mul", "shl", "shr"):
        a, b = bounds(state, ins["a"]), bounds(state, ins["b"])
        if op == "add":
            result = (a[0] + b[0], a[1] + b[1])
        elif op == "sub":
            result = (a[0] - b[1], a[1] - b[0])
        elif op == "mul":
            products = [x * y for x in a for y in b]
            result = (min(products), max(products))
        elif b[0] == b[1] and 0 <= b[0] < 32:
            k = b[0]
            result = (a[0] >> k, a[1] >> k) if op == "shr" else (a[0] << k, a[1] << k)
        if result[0] < MIN or result[1] > MAX:
            result = TOP
    if result == TOP:
        state.pop(dst, None)
    else:
        state[dst] = result
    return state


def refine(state, term, truth):
    state = dict(state)
    a, b = term["a"], term["b"]
    cmp = term["cmp"]
    if not truth:
        cmp = {"<": ">=", "<=": ">", ">": "<=", ">=": "<", "==": "!=", "!=": "=="}[cmp]
    if cmp in (">", ">="):
        a, b = b, a
        cmp = "<" if cmp == ">" else "<="
    x, y = bounds(state, a), bounds(state, b)
    if cmp in ("<", "<="):
        delta = int(cmp == "<")
        xnew = (x[0], min(x[1], y[1] - delta))
        ynew = (max(y[0], x[0] + delta), y[1])
    elif cmp == "==":
        xnew = ynew = (max(x[0], y[0]), min(x[1], y[1]))
    else:
        if x[0] == x[1] == y[0] == y[1]:
            return None
        return state
    if xnew[0] > xnew[1] or ynew[0] > ynew[1]:
        return None
    for o, r in ((a, xnew), (b, ynew)):
        if o[0] == "var":
            # The same variable on both sides must satisfy both bounds.
            prev = state.get(o[1], TOP)
            state[o[1]] = (max(prev[0], r[0]), min(prev[1], r[1]))
            if state[o[1]][0] > state[o[1]][1]:
                return None
    return state


def safe_comparisons(fn):
    blocks = {b["name"]: b for b in fn["blocks"]}
    thresholds = {MIN, MAX}
    for block in blocks.values():
        for node in block["instrs"] + [block["term"]]:
            for key in ("a", "b", "index", "val"):
                o = node.get(key)
                if o and o[0] == "const":
                    thresholds.update(v for v in (o[1] - 1, o[1], o[1] + 1) if MIN <= v <= MAX)
    thresholds = sorted(thresholds)
    states = {fn["entry"]: {}}
    updates = {n: 0 for n in blocks}
    work = deque([fn["entry"]])
    final = {}
    while work:
        name = work.popleft()
        state = dict(states[name])
        block = blocks[name]
        for ins in block["instrs"]:
            state = transfer(state, ins)
        final[name] = state
        term = block["term"]
        for target in sorted(set(successors(term))):
            if term["kind"] == "br" and term["t"] != term["f"]:
                outgoing = refine(state, term, target == term["t"])
            else:
                outgoing = state
            if outgoing is None:
                continue
            if target not in states:
                merged = dict(outgoing)
            else:
                old = states[target]
                merged = {}
                for var in old.keys() & outgoing.keys():
                    lo, hi = min(old[var][0], outgoing[var][0]), max(old[var][1], outgoing[var][1])
                    if updates[target] >= 8:
                        if lo < old[var][0]:
                            lo = max(t for t in thresholds if t <= lo)
                        if hi > old[var][1]:
                            hi = min(t for t in thresholds if t >= hi)
                    if (lo, hi) != TOP:
                        merged[var] = (lo, hi)
            if target not in states or merged != states[target]:
                states[target] = merged
                updates[target] += 1
                work.append(target)
    safe = set()
    for name, state in final.items():
        term = blocks[name]["term"]
        if term["kind"] == "br" and term["cmp"] not in ("==", "!="):
            a, b = bounds(state, term["a"]), bounds(state, term["b"])
            # Exclude INT_MIN as well: the complementary sum is its negation.
            if a[0] - b[1] >= -MAX and a[1] - b[0] <= MAX:
                safe.add(name)
    return safe
