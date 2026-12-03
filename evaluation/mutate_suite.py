#!/usr/bin/env python3
"""mutate_suite.py — v1 수용 프로그램(시드)에 한 가지 변형만 가한 차분 시험 집합을 만든다.

시드: gcc_eoppp/eoppp_kernels.c 의 커널(각각 단독 프로그램으로 분리), 경계 PASS 프로그램,
      RTPG PASS 프로그램 중 루프가 있는 것 (기본 120개, 고정 시드로 표본).
변형: OPS (각각 C 의미상 한 군데만 바꾼다). 정답은 정하지 않는다 — 참조 판정은 v1 (GIMPLE) 실행 결과.
출력: diff_suite/<seed>__<op>.c, diff_suite/manifest.csv (filename, seed, op)

  python3 mutate_suite.py [--rtpg 120]
"""
import argparse, csv, glob, os, random, re

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OUT = os.path.join(HERE, "diff_suite")


def match_brace(s, i):
    """s[i] == '{' → 대응하는 '}' 위치."""
    d = 0
    for j in range(i, len(s)):
        if s[j] == "{":
            d += 1
        elif s[j] == "}":
            d -= 1
            if d == 0:
                return j
    raise ValueError("unbalanced")


def split_kernels(path):
    """eoppp_kernels.c → [(name, 단독 프로그램)]: 전역 선언 + 커널 하나 + main."""
    src = open(path).read()
    body_start = src.index("void fir8")
    globals_ = src[:body_start]
    out = []
    for m in re.finditer(r"^(void|int) (\w+)\(void\)\s*\{", src, re.M):
        name = m.group(2)
        if name == "main":
            continue
        end = match_brace(src, src.index("{", m.start()))
        out.append((f"k_{name}", globals_ + src[m.start():end + 1] +
                    f"\nint main(void) {{ {name}(); return 0; }}\n"))
    return out


class Prog:
    """시드 프로그램의 target 함수 위치 정보."""
    def __init__(self, text):
        self.text = text
        mm = re.search(r"int main\s*\(", text)
        calls = re.findall(r"\b(\w+)\s*\(\s*\)", text[mm.end():])
        self.target = next(c for c in calls if c not in ("printf", "main"))
        m = re.search(r"^(\w[\w ]*?)\b" + self.target + r"\s*\(([^)]*)\)\s*\{", text, re.M)
        self.ret_type = m.group(1).strip()
        self.params = m.group(2)
        self.sig_start = m.start()
        self.open = text.index("{", m.start())
        self.close = match_brace(text, self.open)
        body = text[self.open + 1:self.close]
        lm = re.search(r"\bfor\s*\(", body)
        self.loop_at = self.open + 1 + lm.start() if lm else None
        if lm:
            lb = text.index("{", self.loop_at)
            self.loop_open, self.loop_close = lb, match_brace(text, lb)
            hdr = text[self.loop_at:lb]
            cm = re.search(r"for\s*\(\s*(?:int\s+)?(\w+)\s*=", hdr)
            self.counter = cm.group(1) if cm else "i"
        # 선언부 끝 = 마지막 선언문 다음 (선언 뒤에 문장을 넣어야 C89 스타일 시드와도 맞는다)
        decl_end = self.open + 1
        for dm in re.finditer(r"^\s*(?:long long int|long long|int|unsigned|short|char)\s+[^;=()]*(?:=[^;]*)?;",
                              text[self.open + 1:self.loop_at or self.close], re.M):
            decl_end = self.open + 1 + dm.end()
        self.decl_end = decl_end

    def ins(self, pos, s):
        return self.text[:pos] + s + self.text[pos:]


def pre(p, stmt):            # 선언 뒤, 루프 앞
    return p.ins(p.loop_at if p.loop_at else p.decl_end, "\n    " + stmt + "\n    ")


def decl(p, d):             # 함수 시작에 선언
    return p.ins(p.open + 1, "\n    " + d)


def inloop(p, stmt):
    return p.ins(p.loop_open + 1, "\n        " + stmt)


def postloop(p, stmt):
    return p.ins(p.loop_close + 1, "\n    " + stmt)


def op_ret_plus1(p):
    if p.ret_type == "void":
        return None
    body = p.text[p.open:p.close]
    m = list(re.finditer(r"return\s+([^;]+);", body))
    if not m:
        return None
    m = m[-1]
    a, b = p.open + m.start(1), p.open + m.end(1)
    return p.text[:a] + f"({p.text[a:b]}) + 1" + p.text[b:]


def op_offset_idx(p):
    seg = p.text[p.loop_open:p.loop_close]
    m = re.search(r"=\s*[^;]*?\b(\w+)\[" + p.counter + r"\]", seg)
    if not m:
        return None
    a = p.loop_open + m.start()
    j = p.text.index(f"[{p.counter}]", a)
    return p.text[:j] + f"[{p.counter} + 1]" + p.text[j + len(p.counter) + 2:]


def op_unsigned(p):
    body = p.text[p.open:p.close]
    m = re.search(r"\n(\s*)int (\w)", body)
    if not m:
        return None
    a = p.open + m.start() + 1 + len(m.group(1))
    return p.text[:a] + "unsigned" + p.text[a + 3:]


def op_param_ptr(p):
    if p.params.strip() not in ("void", ""):
        return None
    a = p.text.index("(", p.sig_start)
    t = p.text[:a] + "(int *mp)" + p.text[p.text.index(")", a) + 1:]
    return re.sub(r"\b" + p.target + r"\(\s*\)", p.target + "(0)", t[t.index("int main"):]).join(
        [t[:t.index("int main")], ""]) if False else \
        t[:t.index("int main")] + re.sub(r"\b" + p.target + r"\(\s*\)", p.target + "(0)", t[t.index("int main"):])


def op_uncalled_goto(p):
    a = p.text.index("int main")
    return p.text[:a] + "int unused_goto(int a) { if (a) goto L; return 0; L: return 1; }\n" + p.text[a:]


def op_while(p):
    hdr = p.text[p.loop_at:p.loop_open]
    m = re.match(r"for\s*\(\s*(int\s+)?([^;]*);\s*([^;]*);\s*([^)]*)\)\s*$", hdr)
    if not m:
        return None
    init, cond, step = m.group(2), m.group(3), m.group(4)
    t = p.text
    body = t[p.loop_open + 1:p.loop_close]
    return (t[:p.loop_at] + (f"int {init};" if m.group(1) else f"{init};") + f" while ({cond}) {{" + body +
            f"    {step};\n    }}" + t[p.loop_close + 1:])


def glob_before(p, g):
    return p.ins(p.sig_start, g + "\n")


OPS = {
    "ret_plus1": op_ret_plus1,
    "offset_idx": op_offset_idx,
    "unsigned_var": op_unsigned,
    "param_ptr": op_param_ptr,
    "uncalled_goto": op_uncalled_goto,
    "while_loop": op_while,
    "local_array": lambda p: pre(Prog(decl(p, "int la[4];")), "la[0] = 1;"),
    "local_array_loop": lambda p: inloop(Prog(decl(p, "int la[4];")), f"la[0] = {p.counter};"),
    "local_struct": lambda p: pre(Prog(decl(p, "struct { int a; int b; } ls;")), "ls.a = 1;"),
    "dowhile0": lambda p: pre(Prog(decl(p, "int mv = 0;")), "do { mv = 1; } while (0);"),
    "sizeof_cond": lambda p: pre(Prog(decl(p, "int ms = 0;")), "ms = sizeof(int); if (ms == 4) { ms = 1; }"),
    "if0_switch": lambda p: pre(Prog(decl(p, "int msw = 1;")),
                                "if (0) { switch (msw) { case 1: msw = 2; break; default: break; } }"),
    "bitnot": lambda p: pre(Prog(decl(p, "int mb = 5;")), "mb = ~mb;"),
    "negate": lambda p: pre(Prog(decl(p, "int mn = 5;")), "mn = -mn;"),
    "ternary": lambda p: pre(Prog(decl(p, "int mt = 5;")), "mt = mt > 3 ? 1 : 2;"),
    "compound": lambda p: pre(Prog(decl(p, "int mc = 5;")), "mc += 3; mc <<= 1;"),
    "logical_and": lambda p: pre(Prog(decl(p, "int ma = 1; int mb2 = 2;")), "if (ma && mb2) { ma = 3; }"),
    "div_const": lambda p: pre(Prog(decl(p, "int md = 8;")), "md = md / 2;"),
    "char_var": lambda p: pre(Prog(decl(p, "char mch = 3;")), "mch = mch + 1;"),
    "longlong_var": lambda p: pre(Prog(decl(p, "long long ml = 3;")), "ml = ml + 1;"),
    "static_local": lambda p: pre(Prog(decl(p, "static int mst = 0;")), "mst = 1;"),
    "float_unused": lambda p: pre(Prog(decl(p, "float mf = 1.5f;")), "mf = mf + 1;"),
    "global_read_pre": lambda p: pre(Prog(decl(Prog(glob_before(p, "int mg = 3;")), "int mgv = 0;")), "mgv = mg;"),
    "global_write_pre": lambda p: pre(Prog(glob_before(p, "int mgw;")), "mgw = 1;"),
    "global_write_post": lambda p: postloop(Prog(glob_before(p, "int mgw;")), "mgw = 1;"),
    "break_loop": lambda p: inloop(p, f"if ({p.counter} > 1000) break;"),
    "continue_loop": lambda p: inloop(p, f"if ({p.counter} > 1000) continue;"),
    "empty_loop_post": lambda p: postloop(p, "for (int mj = 0; mj < 2; mj++) { }"),
    "const_table_read": lambda p: pre(Prog(decl(Prog(glob_before(p, "const int mtab[2] = {1, 2};")),
                                                "int mr = 0;")), "mr = mtab[1];"),
}
NEEDS_LOOP = {"offset_idx", "local_array_loop", "while_loop", "global_write_post", "break_loop",
              "continue_loop", "empty_loop_post"}


def seeds(n_rtpg):
    out = split_kernels(os.path.join(ROOT, "gcc_eoppp", "eoppp_kernels.c"))
    bd = os.path.join(HERE, "eval_programs", "boundary")
    for row in csv.DictReader(open(os.path.join(bd, "manifest.csv"))):
        if row["expected"].lower() == "pass":
            out.append(("b_" + row["filename"][:-2], open(os.path.join(bd, row["filename"])).read()))
    rd = os.path.join(HERE, "rtpg_eval", "programs")
    rows = [r for r in csv.DictReader(open(os.path.join(rd, "manifest_v1.csv"))) if r["expected"] == "pass"]
    looped = [r["filename"] for r in rows if "for (" in open(os.path.join(rd, r["filename"])).read()]
    random.Random(20261202).shuffle(looped)
    out += [("r_" + f[:-2], open(os.path.join(rd, f)).read()) for f in sorted(looped[:n_rtpg])]
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rtpg", type=int, default=120)
    a = ap.parse_args()
    os.makedirs(OUT, exist_ok=True)
    for f in glob.glob(os.path.join(OUT, "*.c")):
        os.remove(f)
    rows = []
    for sname, text in seeds(a.rtpg):
        try:
            p = Prog(text)
        except Exception as e:
            print("skip seed", sname, e)
            continue
        variants = [("seed", text)]
        for op, fn in OPS.items():
            if op in NEEDS_LOOP and p.loop_at is None:
                continue
            try:
                t = fn(p)
            except Exception as e:
                print("skip", sname, op, type(e).__name__, e)
                continue
            if t and t != text:
                variants.append((op, t))
        for op, t in variants:
            fn = f"{sname}__{op}.c"
            open(os.path.join(OUT, fn), "w").write(t)
            rows.append({"filename": fn, "seed": sname, "op": op})
    with open(os.path.join(OUT, "manifest.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, ["filename", "seed", "op"])
        w.writeheader()
        w.writerows(rows)
    print(len(rows), "programs")


if __name__ == "__main__":
    main()
