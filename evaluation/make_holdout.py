"""make_holdout.py — 이식 작업 중 숨겨 둔 검증 집합: diff_suite 와 다른 RTPG 시드 120개 + 처음 보는 변형 17종 (+ 기존 변형 10종).
참조(v1_reference.csv)는 v1_regress.run_one 으로 만든다."""
import os
import csv, os, random, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mutate_suite as M
from mutate_suite import Prog, pre, decl, inloop, postloop, glob_before

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "holdout_suite")
HERE = M.HERE

def op_ret_times2(p):
    if p.ret_type == "void":
        return None
    body = p.text[p.open:p.close]
    m = list(re.finditer(r"return\s+([^;]+);", body))
    if not m: return None
    m = m[-1]; a, b = p.open + m.start(1), p.open + m.end(1)
    return p.text[:a] + f"({p.text[a:b]}) * 2" + p.text[b:]

def op_idx_minus1(p):
    seg = p.text[p.loop_open:p.loop_close]
    m = re.search(r"=\s*[^;]*?\b(\w+)\[" + p.counter + r"\]", seg)
    if not m: return None
    j = p.text.index(f"[{p.counter}]", p.loop_open + m.start())
    return p.text[:j] + f"[{p.counter} - 1]" + p.text[j + len(p.counter) + 2:]

def op_bound_global(p):
    hdr = p.text[p.loop_at:p.loop_open]
    m = re.search(r"<\s*(\d+)", hdr)
    if not m: return None
    a = p.loop_at + m.start(1)
    t = p.text[:a] + "mgN" + p.text[a + len(m.group(1)):]
    return glob_before(Prog(t), f"int mgN = {m.group(1)};")

OPS = {
    "ret_times2": op_ret_times2,
    "idx_minus1": op_idx_minus1,
    "bound_global": op_bound_global,
    "empty_loop_pre": lambda p: pre(p, "for (int mk = 0; mk < 3; mk++) { }"),
    "if_in_loop": lambda p: inloop(Prog(decl(p, "int mq = 0;")), f"if ({p.counter} > 2) {{ mq = mq + 1; }}"),
    "pre_if_else": lambda p: pre(Prog(decl(p, "int mz = 2;")), "if (mz > 1) { mz = 3; } else { mz = 4; }"),
    "shift_pre": lambda p: pre(Prog(decl(p, "int msh = 1;")), "msh = msh << 3;"),
    "mod_in_loop": lambda p: inloop(Prog(decl(p, "int mq2 = 0;")), f"mq2 = {p.counter} % 2;"),
    "short_var": lambda p: pre(Prog(decl(p, "short mss = 3;")), "mss = mss + 1;"),
    "local_init_array": lambda p: pre(Prog(decl(p, "int lr[2] = {1, 2}; int mlr = 0;")), "mlr = lr[1];"),
    "post_local_assign": lambda p: postloop(Prog(decl(p, "int mpa = 0;")), "mpa = 5;"),
    "dowhile_real": lambda p: pre(Prog(decl(p, "int mv2 = 0;")), "do { mv2 = mv2 + 1; } while (mv2 < 3);"),
    "while0": lambda p: pre(Prog(decl(p, "int md0 = 0;")), "while (0) { md0 = 1; }"),
    "unsigned_shift": lambda p: pre(Prog(decl(p, "unsigned mu = 8;")), "mu = mu >> 1;"),
    "global_read_loop": lambda p: inloop(Prog(decl(Prog(glob_before(p, "int mgr = 3;")), "int mq3 = 0;")), "mq3 = mgr;"),
    "enum_const_use": lambda p: pre(Prog(decl(Prog(glob_before(p, "enum { ME = 3 };")), "int me = 0;")), "me = ME;"),
    "xor_pre": lambda p: pre(Prog(decl(p, "int mx = 6;")), "mx = mx ^ 3;"),
    "param_int": None,
}
del OPS["param_int"]
NEEDS_LOOP = {"idx_minus1", "bound_global", "if_in_loop", "mod_in_loop", "post_local_assign", "global_read_loop"}

def seeds():
    out = M.split_kernels(os.path.join(M.ROOT, "gcc_eoppp", "eoppp_kernels.c"))
    bd = os.path.join(HERE, "eval_programs", "boundary")
    for row in csv.DictReader(open(os.path.join(bd, "manifest.csv"))):
        if row["expected"].lower() == "pass":
            out.append(("b_" + row["filename"][:-2], open(os.path.join(bd, row["filename"])).read()))
    rd = os.path.join(HERE, "rtpg_eval", "programs")
    rows = [r for r in csv.DictReader(open(os.path.join(rd, "manifest_v1.csv"))) if r["expected"] == "pass"]
    looped = [r["filename"] for r in rows if "for (" in open(os.path.join(rd, r["filename"])).read()]
    random.Random(20261202).shuffle(looped)
    used = set(looped[:120])
    rest = [f for f in looped if f not in used]
    random.Random(7).shuffle(rest)
    out += [("r_" + f[:-2], open(os.path.join(rd, f)).read()) for f in sorted(rest[:120])]
    return out

rows = []
allops = {**OPS, **{k: M.OPS[k] for k in ("ret_plus1", "offset_idx", "break_loop", "ternary", "negate", "local_array_loop", "const_table_read", "dowhile0", "if0_switch", "static_local")}}
for sname, text in seeds():
    p = Prog(text)
    for op, fn in allops.items():
        if (op in NEEDS_LOOP or op in M.NEEDS_LOOP) and p.loop_at is None:
            continue
        try:
            t = fn(p)
        except Exception as e:
            continue
        if t and t != text:
            fn_ = f"{sname}__{op}.c"
            open(os.path.join(OUT, fn_), "w").write(t)
            rows.append({"filename": fn_, "seed": sname, "op": op})
with open(os.path.join(OUT, "manifest.csv"), "w", newline="") as f:
    w = csv.DictWriter(f, ["filename", "seed", "op"]); w.writeheader(); w.writerows(rows)
print(len(rows))
