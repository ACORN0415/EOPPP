// ast_v1.cpp — v1.0 수용 판정(spec.py 계약)을 Clang C++ API 로 구현 (IR 비교 실험: AST 네이티브 판).
//
//   ast_v1 <file.c> [추가 clang 인자...]   → spec.py 형식 JSON 을 stdout 으로
//
// Python 판(ast_check.py + ast_cfg.py + ast_gen.py)과 같은 규칙. 차이:
//   - clang -ast-dump=json 텍스트 대신 clang::tooling 으로 프로세스 안에서 파싱, AST 노드·QualType 질의.
//   - 죽은 코드: 직접 만든 구문 규칙 대신 clang::CFG 도달성 (+ GCC 접기 규칙으로 가지치기).
//   - 생성 단계 CFG: 직접 만든 문장→블록 낮추기 대신 clang::CFG 의 블록·간선 위에서 원소마다 3-주소 문장으로 펼친다.
//     clang CFG 와 GIMPLE -O0 블록 모양의 차이는 [b-gap] 구역에서 메운다.
//   - 상수 접기: 잎(리터럴·sizeof·enum·const 전역)은 Expr::EvaluateAsInt, 연산 구조는 GCC fold 규칙대로.
//
// 줄 수 범주 표시: "//@cat X" 이후의 줄은 범주 X (a 파싱·IR 접근 / b GCC -O0 흉내 / b-gap-cfg clang::CFG 생성·GCC 접기 가지치기·도달성 / b-gap-shape clang CFG 블록→GIMPLE 모양 /
//                  c v1 규칙 / d 기타). 세기: native/count_loc.py
//@cat d
#include "clang/AST/ASTContext.h"
#include "clang/AST/Expr.h"
#include "clang/AST/Stmt.h"
#include "clang/Analysis/CFG.h"
#include "clang/Basic/SourceManager.h"
#include "clang/Frontend/ASTUnit.h"
#include "clang/Tooling/CompilationDatabase.h"
#include "clang/Tooling/Tooling.h"
#include "llvm/Support/raw_ostream.h"
#include <algorithm>
#include <chrono>
#include <cstring>
#include <unistd.h>
#include <cstdio>
#include <deque>
#include <fstream>
#include <functional>
#include <map>
#include <memory>
#include <optional>
#include <set>
#include <sstream>
#include <string>
#include <vector>

using namespace clang;
using std::optional;
using std::string;
using std::vector;
typedef optional<string> OStr;
typedef optional<int64_t> OInt;

static const std::set<string> IGNORED{"printf", "__printf_chk", "fprintf", "clock", "time", "memset", "memcpy"};
static const std::set<string> MAIN_IGNORED{"printf", "__printf_chk", "clock", "time", "fprintf"};
static const std::set<string> ALLOC{"malloc", "calloc", "realloc", "free", "aligned_alloc", "posix_memalign"};
static const std::set<string> SAFE_BINOPS{"+", "-", "*", "<<", ">>", "<", ">", "<=", ">=", "==", "!=", "=", "&&", "||", ","};
static const std::set<string> CMPS{"<", "<=", ">", ">=", "==", "!="};
static const int MAX_VARS = 127, MAX_CALL_DEPTH = 2;
static ASTContext *Ctx;

//@cat a
// ---------------------------------------------------------------- AST 유틸
static const Expr *stripW(const Expr *e) {               // ImplicitCastExpr / ParenExpr
  while (true) {
    if (auto *c = dyn_cast<ImplicitCastExpr>(e)) e = c->getSubExpr();
    else if (auto *p = dyn_cast<ParenExpr>(e)) e = p->getSubExpr();
    else return e;
  }
}
static const Expr *stripWC(const Expr *e) {              // + CStyleCastExpr
  while (true) {
    e = stripW(e);
    if (auto *c = dyn_cast<CStyleCastExpr>(e)) e = c->getSubExpr();
    else return e;
  }
}
static string opStr(const BinaryOperator *b) {
  string s = BinaryOperator::getOpcodeStr(b->getOpcode()).str();
  return isa<CompoundAssignOperator>(b) ? s.substr(0, s.size() - 1) : s;
}
static string callee(const CallExpr *c) {
  if (auto *d = dyn_cast<DeclRefExpr>(stripW(c->getCallee())))
    if (auto *f = dyn_cast<FunctionDecl>(d->getDecl())) return f->getNameAsString();
  return "";
}
static const VarDecl *refVar(const Expr *e) {
  if (auto *d = dyn_cast<DeclRefExpr>(e)) return dyn_cast<VarDecl>(d->getDecl());
  return nullptr;
}
static bool isUn(const Stmt *s, UnaryOperatorKind k) {
  auto *u = dyn_cast_or_null<UnaryOperator>(s);
  return u && u->getOpcode() == k;
}
static bool isLoop(const Stmt *s) { return isa<ForStmt>(s) || isa<WhileStmt>(s) || isa<DoStmt>(s); }

// 노드 = 문장/식 또는 (DeclStmt 안의) VarDecl. JSON 덤프의 inner 와 같은 전위 순서로 돈다.
struct Node {
  const Stmt *s;
  const VarDecl *v;
};
static void walk(const Stmt *s, const std::function<void(Node)> &f) {
  if (!s) return;
  f({s, nullptr});
  if (auto *ds = dyn_cast<DeclStmt>(s)) {
    for (auto *d : ds->decls())
      if (auto *vd = dyn_cast<VarDecl>(d)) {
        f({nullptr, vd});
        walk(vd->getInit(), f);
      }
    return;
  }
  for (auto *c : s->children()) walk(c, f);
}

//@cat b
// ---------------------------------------------------------------- 상수 접기 (GCC 프런트엔드 fold 와 같은 범위)
static bool same(const Expr *a, const Expr *b) {     // operand_equal_p: 부수효과 없는 같은 변수
  auto *x = dyn_cast<DeclRefExpr>(stripW(a)), *y = dyn_cast<DeclRefExpr>(stripW(b));
  return x && y && x->getDecl() == y->getDecl() && isa<VarDecl>(x->getDecl()) &&
         !x->getType().isVolatileQualified();
}
static bool isCGlob(const VarDecl *vd) {               // 초기값 있는 const (non-volatile) 전역
  QualType t = vd->getType();
  if (t->isArrayType()) t = Ctx->getBaseElementType(t);
  return vd->isFileVarDecl() && vd->getInit() && t.isConstQualified() && !t.isVolatileQualified();
}
static bool sizeofOK(QualType t, bool written) {       // GCC 흉내 표(SIZES)에 있는 타입만
  if (written && isa<TypedefType>(t.getTypePtr())) return false;
  t = t.getCanonicalType();
  while (auto *a = dyn_cast_or_null<ConstantArrayType>(Ctx->getAsArrayType(t))) t = a->getElementType().getCanonicalType();
  if (t->isPointerType()) return true;
  auto *b = dyn_cast<BuiltinType>(t);
  return b && b->getKind() != BuiltinType::Void && b->getKind() != BuiltinType::Int128 &&
         b->getKind() != BuiltinType::UInt128 && (b->isInteger() || b->isFloatingPoint());
}
static OInt evalInt(const Expr *e) {                   // 잎 값: clang 상수 평가기
  Expr::EvalResult r;
  if (!e->EvaluateAsInt(r, *Ctx)) return {};
  return r.Val.getInt().getExtValue();
}
static OInt value(const Expr *e);
static OInt elem(const Expr *init, int64_t i) {        // const 전역 배열 초기값의 i 번째 원소
  auto *il = dyn_cast_or_null<InitListExpr>(init);
  if (!il) return {};
  if (i >= 0 && i < (int64_t)il->getNumInits()) return value(il->getInit(i));
  if (il->hasArrayFiller() && isa<ImplicitValueInitExpr>(il->getArrayFiller())) return 0;
  return {};
}
static OInt value(const Expr *e) {
  if (!e) return {};
  e = stripWC(e);
  if (isa<IntegerLiteral>(e) || isa<CharacterLiteral>(e) || isa<ConstantExpr>(e)) return evalInt(e);
  if (auto *u = dyn_cast<UnaryExprOrTypeTraitExpr>(e)) {
    if (u->getKind() != UETT_SizeOf) return {};
    bool ok = u->isArgumentType() ? sizeofOK(u->getArgumentType(), true) : sizeofOK(u->getArgumentExpr()->getType(), false);
    return ok ? evalInt(e) : OInt();
  }
  if (auto *d = dyn_cast<DeclRefExpr>(e)) {
    if (isa<EnumConstantDecl>(d->getDecl())) return evalInt(e);
    auto *vd = dyn_cast<VarDecl>(d->getDecl());
    if (vd && isCGlob(vd) && !vd->getType()->isArrayType()) return value(vd->getInit());
    return {};
  }
  if (auto *a = dyn_cast<ArraySubscriptExpr>(e)) {
    auto *vd = refVar(stripW(a->getLHS()));
    OInt i = value(a->getRHS());
    if (vd && isCGlob(vd) && i) return elem(vd->getInit(), *i);
    return {};
  }
  if (auto *u = dyn_cast<UnaryOperator>(e)) {
    auto k = u->getOpcode();
    if (k != UO_Minus && k != UO_Plus && k != UO_LNot && k != UO_Not) return {};
    OInt v = value(u->getSubExpr());
    if (!v) return {};
    return k == UO_Minus ? -*v : k == UO_Plus ? *v : k == UO_LNot ? (int64_t)!*v : ~*v;
  }
  if (auto *c = dyn_cast<ConditionalOperator>(e)) {
    OInt v = value(c->getCond());
    if (!v) return {};
    return value(*v ? c->getTrueExpr() : c->getFalseExpr());
  }
  auto *b = dyn_cast<BinaryOperator>(e);
  if (!b || isa<CompoundAssignOperator>(b)) return {};
  string op = opStr(b);
  if ((CMPS.count(op) || op == "-") && same(b->getLHS(), b->getRHS()))
    return (op == "<=" || op == ">=" || op == "==") ? 1 : 0;
  OInt a = value(b->getLHS());
  if ((op == "&&" && a && *a == 0) || (op == "||" && a && *a != 0)) return (int64_t)(op == "||");
  OInt c = value(b->getRHS());
  if (!a || !c) return {};
  int64_t x = *a, y = *c;
  if (((op == "/" || op == "%") && y == 0) || ((op == "<<" || op == ">>") && !(0 <= y && y < 64))) return {};
  uint64_t ux = x, uy = y;
  if (op == "+") return (int64_t)(ux + uy);
  if (op == "-") return (int64_t)(ux - uy);
  if (op == "*") return (int64_t)(ux * uy);
  if (op == "<") return x < y;
  if (op == "<=") return x <= y;
  if (op == ">") return x > y;
  if (op == ">=") return x >= y;
  if (op == "==") return x == y;
  if (op == "!=") return x != y;
  if (op == "&") return x & y;
  if (op == "|") return x | y;
  if (op == "^") return x ^ y;
  if (op == "&&") return x && y;
  if (op == "||") return x || y;
  if (op == "<<") return (int64_t)(ux << y);
  if (op == ">>") return x >> y;
  if (op == "/" || op == "%") {
    if (x == INT64_MIN && y == -1) return {};
    return op == "/" ? x / y : x % y;
  }
  return {};
}

//@cat a
// ---------------------------------------------------------------- 타입 범주 (QualType 질의)
static const char *typeCat(QualType t) {
  t = t.getCanonicalType();
  while (const ArrayType *a = Ctx->getAsArrayType(t)) t = a->getElementType().getCanonicalType();
  if (t->isPointerType() || t->isBlockPointerType()) return "pointer";
  if (t->isFunctionType()) return nullptr;
  if (t->isStructureType()) return "struct";
  if (t->isUnionType()) return "union";
  if (t->isEnumeralType()) return "enum";
  if (t->isRealFloatingType() || t->isAnyComplexType()) return "float";
  return nullptr;
}

//@cat b-gap-cfg
// ---------------------------------------------------------------- 함수별 clang::CFG + GCC 접기 가지치기 + 도달성
struct FnCFG {
  std::unique_ptr<CFG> cfg;
  vector<vector<std::pair<CFGBlock *, int>>> succ;  // 블록 ID → (후속, 0=참쪽/1=거짓쪽/-1)
  vector<char> pruned, reach;                      // pruned: 조건이 상수라 한쪽만 남김
  std::set<const Stmt *> elems, self;              // 도달 블록의 원소 / 종결자·레이블
  std::set<const VarDecl *> elemDecls;
  std::map<const Stmt *, bool> liveMemo;
};
static bool isCondTerm(const CFGBlock *b) {
  const Stmt *t = b->getTerminatorStmt();
  return t && !isa<SwitchStmt>(t) && b->succ_size() == 2 && b->getLastCondition();
}
static std::map<const FunctionDecl *, std::unique_ptr<FnCFG>> CFGS;
static FnCFG &fnCFG(const FunctionDecl *fd) {
  auto &p = CFGS[fd];
  if (p) return *p;
  p.reset(new FnCFG);
  FnCFG &F = *p;
  CFG::BuildOptions o;
  o.PruneTriviallyFalseEdges = false;                // clang 의 접기 대신 GCC 접기 규칙으로 자른다
  F.cfg = CFG::buildCFG(fd, fd->getBody(), Ctx, o);
  unsigned n = F.cfg->getNumBlockIDs();
  F.succ.resize(n);
  F.pruned.assign(n, 0);
  F.reach.assign(n, 0);
  for (CFGBlock *b : *F.cfg) {
    int i = 0;
    OInt v = isCondTerm(b) ? value(b->getLastCondition()) : OInt();
    if (v) F.pruned[b->getBlockID()] = 1;
    for (auto it = b->succ_begin(); it != b->succ_end(); ++it, ++i) {
      CFGBlock *s = it->getReachableBlock();
      if (!s) continue;
      if (v && (i == 0) != (*v != 0)) continue;
      F.succ[b->getBlockID()].push_back({s, b->succ_size() == 2 ? i : -1});
    }
  }
  vector<CFGBlock *> st{&F.cfg->getEntry()};
  while (!st.empty()) {
    CFGBlock *b = st.back();
    st.pop_back();
    if (F.reach[b->getBlockID()]) continue;
    F.reach[b->getBlockID()] = 1;
    for (auto &s : F.succ[b->getBlockID()]) st.push_back(s.first);
    for (auto &e : *b)
      if (auto cs = e.getAs<CFGStmt>()) {
        F.elems.insert(cs->getStmt());
        if (auto *ds = dyn_cast<DeclStmt>(cs->getStmt()))
          for (auto *d : ds->decls())
            if (auto *vd = dyn_cast<VarDecl>(d)) F.elemDecls.insert(vd);
      }
    if (b->getTerminatorStmt()) F.self.insert(b->getTerminatorStmt());
    if (b->getLabel()) F.self.insert(b->getLabel());
  }
  return F;
}
//@cat a
// 죽은 코드 = 도달 블록의 원소 아래에도 없고, 자기 아래에 도달 원소·종결자도 없는 노드
static bool containsLive(FnCFG &F, const Stmt *s) {
  auto it = F.liveMemo.find(s);
  if (it != F.liveMemo.end()) return it->second;
  bool r = F.elems.count(s) || F.self.count(s);
  if (auto *ds = dyn_cast<DeclStmt>(s)) {
    for (auto *d : ds->decls())
      if (auto *vd = dyn_cast<VarDecl>(d)) r = r || F.elemDecls.count(vd) || (vd->getInit() && containsLive(F, vd->getInit()));
  } else
    for (auto *c : s->children())
      if (c && containsLive(F, c)) r = true;
  return F.liveMemo[s] = r;
}
// 살아 있는 노드만 전위 순서로
static void walkLive(FnCFG &F, const Stmt *s, bool under, const std::function<void(Node)> &f) {
  if (!s) return;
  under = under || F.elems.count(s);
  if (!under && !containsLive(F, s)) return;
  f({s, nullptr});
  if (auto *ds = dyn_cast<DeclStmt>(s)) {
    for (auto *d : ds->decls())
      if (auto *vd = dyn_cast<VarDecl>(d)) {
        bool u = under || F.elemDecls.count(vd);
        f({nullptr, vd});
        walkLive(F, vd->getInit(), u, f);
      }
    return;
  }
  for (auto *c : s->children()) walkLive(F, c, under, f);
}

//@cat b
// ---------------------------------------------------------------- GIMPLE 모양 3-주소 문장
struct Op {
  char k = 0;               // 0 없음, 'c' 상수, 'v' 변수, 't' 임시값, 'm' 메모리
  int64_t c = 0;
  string id;                // 'v': 선언 식별자
  OStr name;
  int t = 0;
  string mk;                // 'm': array / deref / member / global / local / other
  std::shared_ptr<Op> idx;
  bool glob = false;
  string key() const { return k == 't' ? "t" + std::to_string(t) : "v" + id; }
};
static Op C(int64_t v) { Op o; o.k = 'c'; o.c = v; return o; }
static bool isC(const Op &o, int64_t v) { return o.k == 'c' && o.c == v; }
struct St {
  char k;                   // 'a' 대입, 'c' 조건, 'l' 호출, 'r' 반환
  Op lhs;
  string op;
  vector<Op> rhs;
  Op a, b, v;
  string name;
};
struct Block {
  int id = 0;
  vector<St *> st;
  vector<std::pair<Block *, int>> succ;     // flag: 1 참, 0 거짓, -1 없음
  vector<Block *> pred;
  bool keep = false;
};
struct RV {                 // rv() 결과: 연산수 하나 ('o') 또는 연산 ('e')
  bool isOp;
  Op o;
  string op;
  vector<Op> args;
};
static RV O(Op o) { return {true, o, "", {}}; }
static RV E(string op, vector<Op> a) { return {false, Op(), op, a}; }
static string declId(const ValueDecl *d) {
  char buf[32];
  snprintf(buf, sizeof buf, "%p", (const void *)d);
  return buf;
}

struct Lower {
  std::deque<St> pool;
  std::deque<Block> bpool;
  int ntmp = 0, niftmp = 0;
  Block *cur = nullptr;
  std::set<const ValueDecl *> addrTaken;

  St *emit(St s) {
    pool.push_back(s);
    cur->st.push_back(&pool.back());
    return &pool.back();
  }
  Op tmp() { Op o; o.k = 't'; o.t = ++ntmp; return o; }
  Op assign(optional<Op> lhs, string op, vector<Op> rhs) {
    Op l = lhs ? *lhs : tmp();
    St s{'a'};
    s.lhs = l; s.op = op; s.rhs = rhs;
    emit(s);
    return l;
  }
  Op put(const RV &r, optional<Op> target = {}) {
    if (r.isOp) {
      if (!target) return r.o;
      return assign(target, r.o.k == 'c' ? "const" : "copy", {r.o});
    }
    return assign(target, r.op, r.args);
  }
  Op val(const Expr *e) { return put(rv(e)); }
  //@cat b-gap-shape
  std::map<const Expr *, Op> iftmp;          // CFG 가 가른 값 문맥 &&, ||, ?: → iftmp 변수
  //@cat b
  RV rv(const Expr *e) {
    if (OInt c = value(e)) return O(C(*c));
    e = e->IgnoreParens();
    auto it = iftmp.find(e);
    if (it != iftmp.end()) return O(it->second);
    if (auto *ic = dyn_cast<ImplicitCastExpr>(e))
      if (ic->getCastKind() == CK_LValueToRValue) return O(read(lvalue(ic->getSubExpr())));
    if (auto *ce = dyn_cast<CastExpr>(e)) {
      if (isa<ImplicitCastExpr>(ce) || isa<CStyleCastExpr>(ce)) {
        auto ck = ce->getCastKind();
        if (ck == CK_ArrayToPointerDecay || ck == CK_FunctionToPointerDecay) return E("addr", {});
        Op o = val(ce->getSubExpr());
        if (Ctx->hasSameUnqualifiedType(ce->getType(), ce->getSubExpr()->getType()) || ck == CK_NoOp ||
            ck == CK_LValueToRValue)
          return O(o);
        return E("cast", {o});
      }
    }
    if (auto *b = dyn_cast<BinaryOperator>(e)) {
      const Expr *l = b->getLHS(), *r = b->getRHS();
      if (auto *ca = dyn_cast<CompoundAssignOperator>(b)) {
        (void)ca;
        Op lv = lvalue(l);
        Op cu = read(lv), rr = val(r);
        return O(write(lv, E(opStr(b), {cu, rr})));
      }
      string op = opStr(b);
      if (op == "=") return O(write(lvalue(l), rv(r)));
      if (op == ",") { val(l); return rv(r); }
      if (op == "&&" || op == "||") return E("other", {});
      if (op == "+" && same(l, r)) return E("*", {val(l), C(2)});     // GCC fold: x + x → x * 2
      Op a = val(l), c = val(r);
      return E(op, {a, c});
    }
    if (auto *u = dyn_cast<UnaryOperator>(e)) {
      const Expr *x = u->getSubExpr();
      switch (u->getOpcode()) {
      case UO_PostInc: case UO_PostDec: case UO_PreInc: case UO_PreDec: {
        Op lv = lvalue(x);
        Op cu = read(lv);
        Op old = (u->isPostfix() && lv.k != 'v') ? assign({}, "copy", {cu}) : cu;
        write(lv, E(u->isIncrementOp() ? "+" : "-", {cu, C(1)}));
        return O(u->isPostfix() ? old : lv.k == 'v' ? lv : read(lv));
      }
      case UO_Minus: return E("neg", {val(x)});
      case UO_Plus: return rv(x);
      case UO_LNot: return E("cast", {assign({}, "==", {val(x), C(0)})});
      case UO_Not: return E("~", {val(x)});
      case UO_AddrOf: lvalue(x, true); return E("addr", {});
      default: break;
      }
    }
    if (auto *c = dyn_cast<CallExpr>(e)) {
      vector<Op> args;
      for (auto *a : c->arguments()) args.push_back(val(a));
      Op t = tmp();
      St s{'l'};
      s.name = callee(c); s.lhs = t; s.rhs = args;
      emit(s);
      return O(t);
    }
    return E("other", {});
  }

  Op lvalue(const Expr *e, bool addr = false) {
    e = e->IgnoreParens();
    Op m; m.k = 'm';
    if (auto *d = dyn_cast<DeclRefExpr>(e)) {
      const ValueDecl *vd = d->getDecl();
      if (addr) addrTaken.insert(vd);
      auto *v = dyn_cast<VarDecl>(vd);
      bool glob = v && v->hasGlobalStorage();
      QualType t = vd->getType();
      if (auto *el = dyn_cast<ElaboratedType>(t.getTypePtr())) t = el->getNamedType();
      if (glob || addrTaken.count(vd) || isa<ArrayType>(t.getTypePtr()) || isa<RecordType>(t.getTypePtr())) {
        m.mk = glob ? "global" : "local"; m.name = vd->getNameAsString(); m.glob = glob;
        return m;
      }
      Op o; o.k = 'v'; o.id = declId(vd); o.name = vd->getNameAsString();
      return o;
    }
    if (auto *a = dyn_cast<ArraySubscriptExpr>(e)) {
      const Expr *base = a->getLHS()->IgnoreParens(), *idx = a->getRHS();
      auto *ic = dyn_cast<ImplicitCastExpr>(base);
      if (ic && ic->getCastKind() == CK_ArrayToPointerDecay) {
        const Expr *arr = ic->getSubExpr()->IgnoreParens();
        Op i = val(idx);
        m.mk = "array"; m.idx = std::make_shared<Op>(i);
        if (auto *d = dyn_cast<DeclRefExpr>(arr)) {
          auto *v = dyn_cast<VarDecl>(d->getDecl());
          m.name = d->getDecl()->getNameAsString(); m.glob = v && v->hasGlobalStorage();
          return m;
        }
        Op in = lvalue(arr);
        if (in.k == 'm') { m.name = in.name; m.glob = in.glob; }
        return m;
      }
      Op p = val(base), i = val(idx);
      if (!isC(i, 0))                                     // p[i] → p + i*size (포인터 임시값)
        p = assign({}, "+", {p, assign({}, "*", {assign({}, "cast", {i}), C(4)})});
      m.mk = "deref"; if (p.k == 'v') m.name = p.name;
      return m;
    }
    if (auto *me = dyn_cast<MemberExpr>(e)) {
      Op b = me->isArrow() ? val(me->getBase()) : lvalue(me->getBase());
      m.mk = "member"; if (b.k == 'v' || b.k == 'm') m.name = b.name;
      m.glob = b.k == 'm' && b.glob;
      return m;
    }
    if (isUn(e, UO_Deref)) {
      Op p = val(cast<UnaryOperator>(e)->getSubExpr());
      m.mk = "deref"; if (p.k == 'v') m.name = p.name;
      return m;
    }
    m.mk = "other";
    return m;
  }
  Op read(const Op &lv) { return lv.k == 'v' ? lv : assign({}, "load", {lv}); }
  Op write(const Op &lv, const RV &r) {
    if (lv.k == 'v') return put(r, lv);
    return put(O(put(r)), lv);
  }
  // 조건: 비교 하나 (GimpleCond). 반환값 = 참/거짓 간선이 뒤바뀌었는가 ('!')
  bool cond(const Expr *e) {
    e = e->IgnoreParens();
    while (auto *ic = dyn_cast<ImplicitCastExpr>(e)) {
      if (ic->getCastKind() == CK_LValueToRValue) break;
      e = ic->getSubExpr()->IgnoreParens();
    }
    if (isUn(e, UO_LNot)) return !cond(cast<UnaryOperator>(e)->getSubExpr());
    Op a, b;
    string op;
    auto *bo = dyn_cast<BinaryOperator>(e);
    if (bo && CMPS.count(opStr(bo)) && !iftmp.count(e)) {
      a = val(bo->getLHS()); b = val(bo->getRHS()); op = opStr(bo);
    } else {
      a = val(e); b = C(0); op = "!=";
    }
    if (a.k == 'c' && b.k != 'c') {
      std::swap(a, b);
      static std::map<string, string> SW{{"<", ">"}, {"<=", ">="}, {">", "<"}, {">=", "<="}, {"==", "=="}, {"!=", "!="}};
      op = SW[op];
    }
    St s{'c'};
    s.op = op; s.a = a; s.b = b;
    emit(s);
    return false;
  }
  void decl(const VarDecl *vd) {
    if (!vd->getInit() || vd->hasGlobalStorage() || vd->hasExternalStorage()) return;
    QualType t = vd->getType();
    if (auto *el = dyn_cast<ElaboratedType>(t.getTypePtr())) t = el->getNamedType();
    if (isa<ArrayType>(t.getTypePtr()) || isa<RecordType>(t.getTypePtr()) || isa<InitListExpr>(vd->getInit())) {
      Op m; m.k = 'm'; m.mk = "local"; m.name = vd->getNameAsString();
      assign(m, "other", {});
      return;
    }
    Op v; v.k = 'v'; v.id = declId(vd); v.name = vd->getNameAsString();
    write(v, rv(vd->getInit()));
  }

  //@cat b-gap-shape
  // clang::CFG 블록 → GIMPLE 모양 블록
  vector<Block *> build(const FunctionDecl *fd) {
    FnCFG &F = fnCFG(fd);
    CFG &cfg = *F.cfg;
    std::map<const CFGBlock *, Block *> bm;
    vector<Block *> order;
    auto nb = [&](bool keep) { bpool.emplace_back(); Block *b = &bpool.back(); b->keep = keep; order.push_back(b); return b; };
    // 값 문맥의 &&, ||, ?: (CFG 가 블록으로 가른 것) 와 그 피연산자의 역할
    std::map<const Expr *, std::pair<const Expr *, int>> role;   // 원소 식 → (X, 0 참 팔 / 1 거짓 팔 / 2 && || 의 오른쪽)
    std::map<const Expr *, std::pair<Block *, Block *>> tf;      // && || X → (iftmp=1 블록, iftmp=0 블록)
    vector<const CFGBlock *> cbs;
    for (const CFGBlock *b : cfg)
      if (F.reach[b->getBlockID()] && b != &cfg.getEntry() && b != &cfg.getExit()) cbs.push_back(b);
    std::sort(cbs.begin(), cbs.end(), [](const CFGBlock *x, const CFGBlock *y) { return x->getBlockID() > y->getBlockID(); });
    bm[&cfg.getEntry()] = nb(false);
    for (const CFGBlock *b : cbs) {
      bm[b] = nb(b->getLabel() != nullptr);
      auto *x = dyn_cast_or_null<Expr>(b->getTerminatorStmt());
      if (!x || value(x)) continue;
      auto *co = dyn_cast<ConditionalOperator>(x);
      auto *lo = dyn_cast<BinaryOperator>(x);
      if (!co && !(lo && lo->isLogicalOp() && F.elems.count(lo))) continue;
      Op it; it.k = 'v'; it.id = "iftmp." + std::to_string(++niftmp); it.name = it.id;
      iftmp[x] = it;
      if (co) {
        role[co->getTrueExpr()->IgnoreParens()] = {x, 0};
        role[co->getFalseExpr()->IgnoreParens()] = {x, 1};
      } else {
        role[lo->getRHS()->IgnoreParens()] = {x, 2};
        tf[x] = {nb(false), nb(false)};
      }
    }
    Block *ret = bm[&cfg.getExit()] = nb(true);
    for (auto &kv : tf) {                                        // T: iftmp = 1, F: iftmp = 0 → 합류
      Block *join = nullptr;                                     // X 의 값을 쓰는 블록
      for (const CFGBlock *b : cbs)
        for (auto &e : *b)
          if (auto cs = e.getAs<CFGStmt>(); cs && cs->getStmt() == kv.first) join = bm[b];
      for (int k = 0; k < 2; k++) {
        cur = k == 0 ? kv.second.first : kv.second.second;
        put(O(C(k == 0)), iftmp[kv.first]);
        if (join) cur->succ.push_back({join, -1});
      }
    }
    vector<const CFGBlock *> withEntry{&cfg.getEntry()};
    withEntry.insert(withEntry.end(), cbs.begin(), cbs.end());
    for (const CFGBlock *cb : withEntry) {
      Block *b = cur = bm[cb];
      vector<const Stmt *> el;
      for (auto &e : *cb)
        if (auto cs = e.getAs<CFGStmt>()) el.push_back(cs->getStmt());
      std::set<const Stmt *> sub;                                // 뒤 원소의 하위 식 = 그 원소를 낮출 때 함께 펼친다
      std::function<void(const Stmt *)> mark = [&](const Stmt *s) {
        if (auto *ds = dyn_cast<DeclStmt>(s)) {
          for (auto *d : ds->decls()) if (auto *vd = dyn_cast<VarDecl>(d)) if (vd->getInit()) { sub.insert(vd->getInit()); mark(vd->getInit()); }
          return;
        }
        for (auto *c : s->children()) if (c) { sub.insert(c); mark(c); }
      };
      for (auto *s : el) mark(s);
      bool condT = isCondTerm(cb) && !F.pruned[cb->getBlockID()];
      bool handled = false;
      for (size_t i = 0; i < el.size(); i++) {
        const Stmt *s = el[i];
        auto *e = dyn_cast<Expr>(s);
        if (sub.count(s)) continue;
        bool last = i + 1 == el.size();
        if (last && isCondTerm(cb) && e && e->IgnoreParens() == cb->getLastCondition()) {
          if (!condT) continue;                                  // 상수 조건: GCC 가 접어 문장이 없다
          bool sw = cond(e);
          auto *x = dyn_cast_or_null<Expr>(cb->getTerminatorStmt());
          Block *bt = nullptr, *bf = nullptr;
          for (auto &p : F.succ[cb->getBlockID()]) (p.second == 0 ? bt : bf) = bm[p.first];
          if (x && tf.count(x)) {
            if (cast<BinaryOperator>(x)->getOpcode() == BO_LAnd) bf = tf[x].second;
            else bt = tf[x].first;
          }
          if (sw) std::swap(bt, bf);
          b->succ = {{bt, 1}, {bf, 0}};
          handled = true;
          continue;
        }
        auto r = e ? role.find(e->IgnoreParens()) : role.end();
        if (r != role.end() && iftmp.count(r->second.first)) {
          const Expr *x = r->second.first;
          if (r->second.second < 2) { put(rv(e), iftmp[x]); continue; }
          Block *bt = tf[x].first, *bf = tf[x].second;
          if (OInt c = value(e)) b->succ = {{*c ? bt : bf, -1}};
          else {
            if (cond(e)) std::swap(bt, bf);
            b->succ = {{bt, 1}, {bf, 0}};
          }
          handled = true;
          continue;
        }
        //@cat b
        if (auto *ds = dyn_cast<DeclStmt>(s)) {
          for (auto *d : ds->decls()) if (auto *vd = dyn_cast<VarDecl>(d)) decl(vd);
        } else if (auto *rs = dyn_cast<ReturnStmt>(s)) {
          Op t0; t0.k = 't'; t0.t = 0;
          if (rs->getRetValue()) put(rv(rs->getRetValue()), t0);
        } else if (e)
          val(e);
        //@cat b-gap-shape
      }
      if (!handled) {
        // 상수 거짓 if 의 합류점은 GCC 에서 레이블로 남는다 (블록 경계)
        auto *is = dyn_cast_or_null<IfStmt>(cb->getTerminatorStmt());
        for (auto &p : F.succ[cb->getBlockID()]) {
          b->succ.push_back({bm[p.first], -1});
          if (is && F.pruned[cb->getBlockID()] && p.second == 1 && !is->getElse()) bm[p.first]->keep = true;
        }
      }
    }
    // 반환 블록
    cur = ret;
    {
      St s{'r'};
      bool hasv = false;
      walk(fd->getBody(), [&](Node n) { if (auto *r = dyn_cast_or_null<ReturnStmt>(n.s)) hasv = hasv || r->getRetValue(); });
      if (hasv) { s.v.k = 't'; s.v.t = 0; }
      emit(s);
    }
    // 빈 전달 블록 제거 (clang 의 루프 되돌이 블록 등; GIMPLE 에는 없다)
    Block *entry = order[0];
    for (bool ch = true; ch;) {
      ch = false;
      for (Block *b : order) {
        if (b == entry || b->keep || !b->st.empty() || b->succ.size() != 1 || b->succ[0].second != -1 || b->succ[0].first == b) continue;
        Block *to = b->succ[0].first;
        for (Block *p : order)
          for (auto &s : p->succ)
            if (s.first == b && p != b) { s.first = to; ch = true; }
      }
    }
    for (size_t i = 0; i < order.size(); i++) order[i]->id = i;
    std::swap(order.back(), *std::find(order.begin(), order.end(), ret));
    for (size_t i = 0; i < order.size(); i++) order[i]->id = i;
    return cleanup(entry, order);
  }
  //@cat b
  // 도달 불가 블록 제거 + 단일 선행·단일 후속 블록 병합 (GCC CFG 정리)
  static vector<Block *> cleanup(Block *entry, vector<Block *> &all) {
    std::set<Block *> seen;
    vector<Block *> stck{entry}, live;
    while (!stck.empty()) {
      Block *b = stck.back();
      stck.pop_back();
      if (!seen.insert(b).second) continue;
      live.push_back(b);
      for (auto it = b->succ.rbegin(); it != b->succ.rend(); ++it) stck.push_back(it->first);
    }
    std::sort(live.begin(), live.end(), [](Block *x, Block *y) { return x->id < y->id; });
    for (Block *b : live) b->pred.clear();
    for (Block *b : live) for (auto &s : b->succ) s.first->pred.push_back(b);
    for (bool ch = true; ch;) {
      ch = false;
      for (size_t i = 0; i < live.size(); i++) {
        Block *b = live[i];
        if (b->succ.size() != 1 || b->succ[0].second != -1) continue;
        Block *s = b->succ[0].first;
        if (s == b || s == entry || s->pred.size() != 1 || s->keep) continue;
        b->st.insert(b->st.end(), s->st.begin(), s->st.end());
        b->succ = s->succ;
        for (auto &d : s->succ) for (auto *&p : d.first->pred) if (p == s) p = b;
        live.erase(std::find(live.begin(), live.end(), s));
        ch = true;
        break;
      }
    }
    return live;
  }
};

//@cat c
// ---------------------------------------------------------------- 생성 단계 거부 조건 (generator.py → ast_gen.py)
static vector<std::pair<int, std::set<int>>> naturalLoops(const vector<Block *> &blocks) {
  std::set<int> visited, inStack;
  vector<std::pair<Block *, Block *>> back;
  std::function<void(Block *)> dfs = [&](Block *b) {
    visited.insert(b->id); inStack.insert(b->id);
    for (auto &s : b->succ) {
      if (inStack.count(s.first->id)) back.push_back({b, s.first});
      else if (!visited.count(s.first->id)) dfs(s.first);
    }
    inStack.erase(b->id);
  };
  dfs(blocks[0]);
  vector<std::pair<int, std::set<int>>> loops;
  for (auto &e : back) {
    std::set<int> body{e.second->id};
    vector<Block *> work{e.first};
    while (!work.empty()) {
      Block *n = work.back();
      work.pop_back();
      if (body.count(n->id)) continue;
      body.insert(n->id);
      for (Block *p : n->pred) if (!body.count(p->id)) work.push_back(p);
    }
    loops.push_back({e.second->id, body});
  }
  return loops;
}

struct Fail {
  string cat, msg;
};
struct Crash {             // 파이썬 판이 예외로 죽는 경우 (run_one 이 error 로 바꾼다)
  string msg;
};
static bool cmp(const string &op, int64_t a, int64_t b) {
  return op == ">" ? a > b : op == ">=" ? a >= b : op == "<" ? a < b : op == "<=" ? a <= b : op == "==" ? a == b : a != b;
}
static const std::set<string> ARITH{"+", "-", "*", "<<", ">>"};
static bool isNum(const string &s) {
  size_t i = 0;
  while (i < s.size() && s[i] == '-') i++;
  if (i == s.size()) return false;
  for (; i < s.size(); i++) if (!isdigit((unsigned char)s[i])) return false;
  return true;
}
static int64_t wrap32(__int128 x) { return (int32_t)(uint32_t)(unsigned __int128)x; }
template <class K, class V> struct ODict {   // 파이썬 dict (삽입 순서)
  vector<std::pair<K, V>> v;
  V *get(const K &k) { for (auto &p : v) if (p.first == k) return &p.second; return nullptr; }
  void set(const K &k, const V &x) { if (V *p = get(k)) *p = x; else v.push_back({k, x}); }
  bool has(const K &k) { return get(k) != nullptr; }
  void erase(const K &k) { for (size_t i = 0; i < v.size(); i++) if (v[i].first == k) { v.erase(v.begin() + i); return; } }
};

struct Gen {
  vector<Block *> blocks;
  std::map<int, Block *> by;
  std::map<string, vector<St *>> defs, vdefs;
  std::set<int> loop, post, skip;
  int header = -1;
  std::map<string, int64_t> vals;
  ODict<string, int64_t> folded, initVals, trueConsts;
  std::set<string> retBases, reg, nonfinal_names;
  std::set<const St *> loopStmts, nonfinal;
  std::map<const St *, std::pair<Block *, int>> where;
  bool hasMac = false;
  OStr outBase;

  Gen(vector<Block *> bl) : blocks(bl) {
    for (Block *b : blocks) {
      by[b->id] = b;
      for (St *s : b->st)
        if (s->k == 'a' && (s->lhs.k == 't' || s->lhs.k == 'v'))
          (s->lhs.k == 't' ? defs : vdefs)[s->lhs.k == 't' ? std::to_string(s->lhs.t) : s->lhs.id].push_back(s);
    }
  }
  vector<St *> &defsOf(const Op &o) { static vector<St *> none; auto &m = o.k == 't' ? defs : vdefs; auto it = m.find(o.k == 't' ? std::to_string(o.t) : o.id); return it == m.end() ? none : it->second; }
  string clean(const Op &o, int depth = 0) {
    if (o.k == 'c') return std::to_string(o.c);
    if (o.k == 'v') return o.name ? *o.name : "None";
    if (o.k == 'm') {
      if (o.mk == "array") return (o.name ? *o.name : "None") + "[" + (o.idx ? clean(*o.idx) : "0") + "]";
      return o.mk == "global" ? (o.name ? *o.name : "None") : "unknown";
    }
    auto &ds = defsOf(o);
    if (ds.size() == 1 && ds[0]->rhs.size() == 1 && depth < 30) return clean(ds[0]->rhs[0], depth + 1);
    return "ssa_" + std::to_string(o.t);
  }
  static OStr base(const Op &o) {
    if (o.k == 'v' || (o.k == 'm' && (o.mk == "global" || o.mk == "deref"))) return o.name;
    return {};
  }
  static string sym(const St *s) {
    const string &op = s->op;
    if (op == "const") return ">=";
    if (op == "neg" || (op == "load" && s->rhs[0].mk == "member")) return "!=";
    return (ARITH.count(op) || CMPS.count(op)) ? op : "+";
  }
  static bool isLoad(const St *s) { return s->op == "load" && s->rhs[0].mk == "array"; }

  bool noncompute(Block *b) {
    St *s = b->st.back();
    std::set<string> names;
    for (const Op *side : {&s->a, &s->b}) {
      string nm = clean(*side);
      if (nm != "0" && nm != "unknown") names.insert(nm);
      if (OStr bs = base(*side)) names.insert(*bs);
    }
    for (auto &d : b->succ) {
      bool hasCall = false;
      for (St *x : d.first->st) hasCall = hasCall || x->k == 'l';
      for (St *x : d.first->st) {
        if (x->k != 'a') continue;
        string sy = sym(x);
        if (sy != "+" && sy != "-" && sy != "*") continue;
        OStr lb = base(x->lhs);
        if (hasCall && !lb) continue;
        if (lb && !lb->empty() && names.count(*lb)) {
          bool any = false;
          for (auto &r : x->rhs) any = any || base(r) == lb;
          if (any) continue;
        }
        return false;
      }
    }
    return true;
  }
  vector<Block *> conds(const std::set<int> &ids) {
    vector<Block *> out;
    for (int i : ids) { Block *b = by[i]; if (!b->st.empty() && b->st.back()->k == 'c') out.push_back(b); }
    return out;
  }
  void regions() {
    vector<std::pair<int, std::set<int>>> comp;
    for (auto &l : naturalLoops(blocks)) {
      bool any = false;
      for (Block *b : conds(l.second)) any = any || !noncompute(b);
      if (any) comp.push_back(l);
    }
    if (comp.size() > 1) throw Fail{"multi_loop", std::to_string(comp.size()) + " computational loops"};
    if (!comp.empty()) { header = comp[0].first; loop = comp[0].second; }
    vector<int> work;
    for (int i : loop) for (auto &s : by[i]->succ) if (!loop.count(s.first->id)) work.push_back(s.first->id);
    while (!work.empty()) {
      int i = work.back();
      work.pop_back();
      if (post.count(i) || loop.count(i)) continue;
      post.insert(i);
      for (auto &s : by[i]->succ) work.push_back(s.first->id);
    }
    fold();
    checkPost();
  }
  OInt fval(const Op &o) {
    if (o.k == 'c') return o.c;
    if (o.k == 't' || o.k == 'v') { auto it = vals.find(o.key()); if (it != vals.end()) return it->second; }
    return {};
  }
  void fold() {
    Block *b = blocks[0];
    int steps = 0;
    while (b && !loop.count(b->id)) {
      if (++steps > 100000) throw Fail{"preloop_nonconst", "control flow before the loop does not terminate"};
      Block *nxt = nullptr;
      for (St *s : b->st) {
        if (s->k == 'a') {
          if (s->lhs.k == 'm') throw Fail{"preloop_nonconst", "memory write before the loop"};
          OInt v;
          if (s->rhs.size() == 1 && (s->op == "const" || s->op == "copy" || s->op == "cast")) v = fval(s->rhs[0]);
          else if (s->rhs.size() == 2 && ARITH.count(s->op)) {
            OInt a = fval(s->rhs[0]), c = fval(s->rhs[1]);
            if (a && c && !((s->op == "<<" || s->op == ">>") && !(0 <= *c && *c < 32))) {
              __int128 x = *a, y = *c;
              v = wrap32(s->op == "+" ? x + y : s->op == "-" ? x - y : s->op == "*" ? x * y
                         : s->op == "<<" ? (__int128)((unsigned __int128)x << (int)y) : x >> (int)y);
            }
          }
          if (!v) throw Fail{"preloop_nonconst", "not constant before the loop (" + s->op + ")"};
          vals[s->lhs.key()] = *v;
          if (s->lhs.k == 'v') folded.set(*s->lhs.name, *v);
        } else if (s->k == 'c') {
          OInt a = fval(s->a), c = fval(s->b);
          if (!a || !c) throw Fail{"preloop_nonconst", "non-constant condition before the loop"};
          int taken = cmp(s->op, *a, *c);
          for (auto &d : b->succ) if (d.second == taken) { nxt = d.first; break; }
          if (!nxt) throw Crash{"crash StopIteration"};
        } else if (s->k == 'r') return;
        else if (s->k == 'l') throw Fail{"preloop_nonconst", "call before the loop: " + s->name};
      }
      if (!nxt) {
        if (b->succ.size() != 1) {
          if (b->succ.empty()) return;
          throw Fail{"preloop_nonconst", "branch before the loop"};
        }
        nxt = b->succ[0].first;
      }
      b = nxt;
    }
  }
  vector<St *> retStmts() {
    vector<St *> out;
    for (Block *b : blocks) for (St *s : b->st) if (s->k == 'r') out.push_back(s);
    return out;
  }
  void checkPost() {
    for (St *r : retStmts()) {
      Op node = r->v;
      int guard = 0;
      while ((node.k == 't' || node.k == 'v') && guard < 50) {
        guard++;
        if (node.k == 'v') retBases.insert(*node.name);
        auto &ds = defsOf(node);
        if (ds.size() == 1 && ds[0]->rhs.size() == 1) node = ds[0]->rhs[0];
        else break;
      }
    }
    for (int i : post)
      for (St *s : by[i]->st) {
        if (s->k != 'a') continue;
        if (s->lhs.k == 'm') throw Fail{"post_loop_effect", "memory write after the loop"};
        OStr bs = base(s->lhs);
        if (bs && retBases.count(*bs)) throw Fail{"post_loop_effect", "return value modified after the loop"};
      }
  }
  vector<std::pair<Block *, St *>> loopAssigns() {
    vector<std::pair<Block *, St *>> out;
    for (Block *b : blocks) if (loop.count(b->id)) for (St *s : b->st) if (s->k == 'a') out.push_back({b, s});
    return out;
  }
  ODict<string, int64_t> coeff;
  void features() {
    ODict<string, int64_t> cnst;
    std::set<string> reassigned, outs, ins;
    for (auto &p : loopAssigns()) {
      St *s = p.second;
      OStr lb = base(s->lhs);
      if (s->rhs.size() == 1 && s->rhs[0].k == 'c') {
        if (lb && !lb->empty()) cnst.set(*lb, s->rhs[0].c);
      } else if (lb && !lb->empty() && !(s->rhs.size() == 1 && base(s->rhs[0]) == lb))
        reassigned.insert(*lb);
      if (s->lhs.k == 'm' && s->lhs.mk == "array") outs.insert(s->lhs.name ? *s->lhs.name : "None");
      for (auto &r : s->rhs) if (r.k == 'm' && r.mk == "array") ins.insert(r.name ? *r.name : "None");
    }
    for (auto &kv : folded.v) cnst.set(kv.first, kv.second);
    initVals = cnst;
    for (auto &kv : cnst.v) if (!reassigned.count(kv.first)) trueConsts.set(kv.first, kv.second);
    std::set<string> addUsed;
    vector<St *> mults;
    for (auto &p : loopAssigns()) {
      St *s = p.second;
      string sy = sym(s);
      if (sy == "*" && s->rhs.size() == 2) {
        mults.push_back(s);
        for (const Op *node : {&s->rhs[1], &s->rhs[0]}) {
          string nm = clean(*node);
          if (int64_t *v = trueConsts.get(nm)) { coeff.set(nm, *v); break; }
          if (node->k == 'c') {
            string k = "imm=" + std::to_string(node->c);
            for (auto &kv : trueConsts.v) if (kv.second == node->c && !coeff.has(kv.first)) { k = kv.first; break; }
            coeff.set(k, node->c);
            break;
          }
        }
      } else if ((sy == "+" || sy == "-") && s->rhs.size() == 2)
        for (auto &r : s->rhs) { string nm = clean(r); if (trueConsts.has(nm)) addUsed.insert(nm); }
    }
    for (Block *b : conds(loop))
      for (const Op *x : {&b->st.back()->a, &b->st.back()->b}) { string nm = clean(*x); if (trueConsts.has(nm)) addUsed.insert(nm); }
    for (auto &k : addUsed) coeff.erase(k);
    for (auto &kv : trueConsts.v) if (!addUsed.count(kv.first) && !coeff.has(kv.first)) coeff.set(kv.first, kv.second);
    bool taps = false;
    if (!coeff.v.empty())
      for (St *s : mults) for (auto &r : s->rhs) taps = taps || coeff.has(clean(r));
    hasMac = !mults.empty() && !coeff.v.empty() && taps && !outs.empty() && !ins.empty();
    if (!outs.empty()) outBase = *outs.begin();
    for (Block *b : conds(loop)) if (noncompute(b)) skip.insert(b->id);
    auto ok = [](const string &n) { return n != "0" && n != "unknown" && n.rfind("ssa_", 0) != 0 && !isNum(n); };
    std::set<string> r;
    for (auto &p : loopAssigns()) {
      St *s = p.second;
      r.insert(clean(s->lhs));
      if ((s->rhs.size() == 2 && (sym(s) == "+" || sym(s) == "-")) || s->rhs.size() == 1)
        for (auto &x : s->rhs) r.insert(clean(x));
    }
    for (auto &n : r) if (ok(n) && !coeff.has(n)) reg.insert(n);
    for (Block *b : conds(loop))
      if (!skip.count(b->id))
        for (const Op *x : {&b->st.back()->a, &b->st.back()->b}) { string n = clean(*x); if (ok(n)) reg.insert(n); }
  }
  St *reaching(Block *blk, int idx, const string &name) {
    Block *b = blk;
    int i = idx;
    while (true) {
      for (int j = i - 1; j >= 0; j--) {
        St *s = b->st[j];
        if (s->k == 'a' && s->lhs.k == 'v' && *s->lhs.name == name) return s;
      }
      if (b->id == header || b->pred.size() != 1 || !loop.count(b->pred[0]->id)) return nullptr;
      b = b->pred[0];
      i = b->st.size();
    }
  }
  St *valueDef(Op node, std::pair<Block *, int> w, int depth = 0) {
    while (depth < 30) {
      St *s = nullptr;
      if (node.k == 't') {
        auto &ds = defsOf(node);
        s = (ds.size() == 1 && loopStmts.count(ds[0])) ? ds[0] : nullptr;
      } else if (node.k == 'v')
        s = reaching(w.first, w.second, *node.name);
      else
        return nullptr;
      if (!s || isLoad(s)) return nullptr;
      if (s->rhs.size() == 1 && (s->op == "const" || s->op == "copy" || s->op == "cast")) {
        node = s->rhs[0];
        depth++;
        w = where[s];
        continue;
      }
      return s;
    }
    return nullptr;
  }
  bool sumLeaves(const Op &node, std::pair<Block *, int> w, vector<Op> &out, int depth = 0) {
    St *d = valueDef(node, w);
    if (!d) { out.push_back(node); return true; }
    if (depth > 30 || d->rhs.size() != 2 || sym(d) != "+") return false;
    for (auto &o : d->rhs) if (!sumLeaves(o, where[d], out, depth + 1)) return false;
    return true;
  }
  bool hasCore(const Op &o) {
    if (o.k != 't' && o.k != 'v') return true;
    string nm = clean(o);
    return reg.count(nm) || trueConsts.has(nm) || isNum(nm);
  }
  bool leavesOk(bool ok, const vector<Op> &leaves) {
    if (!ok) return false;
    for (auto &lf : leaves) if (!hasCore(lf)) throw Fail{"no_core", "operand " + clean(lf) + " has no core"};
    std::set<string> names;
    for (auto &lf : leaves) names.insert(clean(lf));
    if (names.size() != leaves.size()) throw Fail{"same_iter_dep", "sums the same core twice"};
    return true;
  }
  void dependencies() {
    std::set<string> assigned, readNames;
    for (auto &p : loopAssigns()) {
      if (p.second->lhs.k == 'v') assigned.insert(*p.second->lhs.name);
      if (p.second->lhs.k == 't' || p.second->lhs.k == 'v') for (auto &r : p.second->rhs) readNames.insert(clean(r));
    }
    for (Block *b : conds(loop)) {
      if (skip.count(b->id)) continue;
      St *s = b->st.back();
      bool exT = false, exF = false;
      for (auto &d : b->succ) {
        if (d.second == 1 && !loop.count(d.first->id)) exT = true;
        if (d.second == 0 && !loop.count(d.first->id)) exF = true;
      }
      if (!exT && !exF) throw Fail{"cond_without_exit", "'if' inside the loop body without exit"};
      if (exT && exF) throw Fail{"both_exit", "both branches leave the loop"};
      const Op &rb = s->b;
      if (rb.k == 't' || rb.k == 'v') {
        string nm = clean(rb);
        if (valueDef(rb, {b, (int)b->st.size() - 1}) || assigned.count(nm)) throw Fail{"bound_changes", "loop bound changes"};
        if (readNames.count(nm)) throw Fail{"bound_in_arith", "loop bound used in arithmetic"};
      } else if (rb.k != 'c')
        throw Fail{"bound_unsupported", "unsupported loop bound"};
      if (b->id == header && s->a.k == 'v' && assigned.count(*s->a.name)) {
        int64_t *init = folded.get(*s->a.name);
        OInt bound;
        if (rb.k == 'c') bound = rb.c;
        else if (int64_t *x = folded.get(clean(rb))) bound = *x;
        if (!init || !bound) throw Fail{"first_test_unknown", "cannot verify the first loop test"};
        if (cmp(s->op, *init, *bound) == exT) throw Fail{"zero_trip", "loop executes zero times"};
        continue;
      }
      std::set<int> seen;
      vector<int> work;
      for (auto &d : b->succ) if (loop.count(d.first->id)) work.push_back(d.first->id);
      while (!work.empty()) {
        int i = work.back();
        work.pop_back();
        if (seen.count(i) || i == header) continue;
        seen.insert(i);
        for (St *st : by[i]->st) {
          OStr bs = base(st->lhs);
          if (st->k == 'a' && ((st->lhs.k == 'm' && st->lhs.mk == "array") || (bs && retBases.count(*bs))))
            throw Fail{"observable_after_exit", "observable result after exit condition"};
        }
        for (auto &d : by[i]->succ) if (loop.count(d.first->id)) work.push_back(d.first->id);
      }
    }
    for (auto &p : loopAssigns()) {
      St *s = p.second;
      if (nonfinal.count(s)) continue;
      string name = clean(s->lhs);
      const Op &lhs = s->lhs;
      if (!((lhs.k == 'm' && lhs.mk == "array") || reg.count(name))) {
        if (lhs.k == 't' || !base(lhs)) continue;
        throw Fail{"no_core", "assignment to " + name + " in the loop has no core"};
      }
      if (s->rhs.size() == 1 && s->rhs[0].k == 'c') throw Fail{"const_assign_in_loop", "constant assignment inside the loop"};
      auto w = where[s];
      if (s->rhs.size() == 2 && sym(s) == "+") {
        vector<Op> l0, l1;
        bool a = sumLeaves(s->rhs[0], w, l0), b2 = a && sumLeaves(s->rhs[1], w, l1);
        vector<Op> all = l0;
        all.insert(all.end(), l1.begin(), l1.end());
        if (!a || !b2 || !leavesOk(true, all)) throw Fail{"same_iter_dep", name + " reads a value computed earlier"};
        continue;
      }
      if (s->rhs.size() == 1 && (s->rhs[0].k == 't' || s->rhs[0].k == 'v')) {
        St *d = valueDef(s->rhs[0], w);
        if (d) {
          string ds = sym(d);
          auto dw = where[d];
          bool ok;
          if (ds == "+") {
            vector<Op> lv;
            bool r = sumLeaves(s->rhs[0], w, lv);
            ok = leavesOk(r, lv);
          } else if (ds == "-" && d->rhs.size() == 2) {
            ok = true;
            for (auto &o : d->rhs) ok = ok && !valueDef(o, dw);
            ok = ok && leavesOk(true, d->rhs);
          } else
            ok = false;
          if (!ok) throw Fail{"same_iter_dep", name + " copies a value computed earlier"};
          continue;
        }
      }
      for (auto &o : s->rhs) {
        if (valueDef(o, w)) throw Fail{"same_iter_dep", name + " reads a value computed earlier"};
        if (!hasCore(o)) throw Fail{"no_core", "operand has no core"};
      }
    }
  }
  void streams() {
    std::set<string> counters, reads, writes;
    for (auto &p : loopAssigns()) {
      St *s = p.second;
      if (s->rhs.size() == 2 && sym(s) == "+") {
        OStr lb = base(s->lhs);
        for (int k = 0; k < 2; k++) {
          const Op &x = s->rhs[k], &y = s->rhs[1 - k];
          if (isC(y, 1) && lb && !lb->empty() && base(x) == lb) counters.insert(*lb);
        }
      }
    }
    for (auto &p : loopAssigns()) {
      bool call = false;
      for (St *x : p.first->st) call = call || x->k == 'l';
      if (call) continue;
      St *s = p.second;
      vector<std::pair<const Op *, bool>> nodes{{&s->lhs, true}};
      for (auto &r : s->rhs) nodes.push_back({&r, false});
      for (auto &nw : nodes) {
        const Op &node = *nw.first;
        if (node.k != 'm' || node.mk != "array") continue;
        string idx = node.idx ? clean(*node.idx) : "0";
        if (!counters.count(idx)) throw Fail{"index_not_counter", "array index is not the loop counter"};
        int64_t *iv = initVals.get(idx);
        if (iv && *iv != 0) throw Fail{"counter_start_nonzero", "loop counter does not start at 0"};
        (nw.second ? writes : reads).insert(node.name ? *node.name : "None");
      }
    }
    for (auto &r : reads) if (writes.count(r)) throw Fail{"inplace_array", "array " + r + " is both read and written"};
  }
  void returnValue() {
    for (St *r : retStmts()) {
      if (r->v.k == 0 || r->v.k == 'c') continue;
      string nm = clean(r->v);
      if (!isNum(nm) && !reg.count(nm) && !trueConsts.has(nm)) throw Fail{"ret_not_in_core", "return value " + nm + " is not held in any core"};
    }
  }
  void nonsum() {
    for (auto &p : loopAssigns()) {
      St *s = p.second;
      string lhs = clean(s->lhs);
      if (!reg.count(lhs) && !(s->lhs.k == 'm' && s->lhs.mk == "array")) continue;
      if (nonfinal.count(s) || (s->rhs.size() == 1 && s->rhs[0].k == 'c')) continue;
      if (hasMac && (s->lhs.k != 'm' || s->lhs.name == outBase)) continue;
      OStr op2;
      string sy, op1;
      if (s->rhs.size() == 2) {
        op1 = clean(s->rhs[0]); op2 = clean(s->rhs[1]); sy = sym(s);
      } else {
        if (s->rhs.empty()) throw Crash{"crash IndexError: list index out of range"};
        const Op &r0 = s->rhs[0];
        op1 = clean(r0);
        St *d = (r0.k == 't' || r0.k == 'v') ? valueDef(r0, where[s]) : nullptr;
        if (d && d->rhs.size() == 2) { sy = sym(d); op1 = clean(d->rhs[0]); op2 = clean(d->rhs[1]); }
      }
      if (sy == "*" || sy == "<<" || sy == ">>") {
        bool imm = op2 && (isNum(*op2) || trueConsts.has(*op2));
        if (op1 != lhs || !imm) throw Fail{"nonsum_op", lhs + " = " + op1 + " " + sy + " ...: non-summation op"};
      }
    }
  }
  void run() {
    regions();
    for (Block *b : blocks) if (loop.count(b->id)) for (St *s : b->st) loopStmts.insert(s);
    for (Block *b : blocks) for (size_t i = 0; i < b->st.size(); i++) where[b->st[i]] = {b, (int)i};
    std::map<string, St *> last;
    for (auto &p : loopAssigns()) if (p.second->lhs.k == 'v') last[*p.second->lhs.name] = p.second;
    for (auto &p : loopAssigns()) if (p.second->lhs.k == 'v' && last[*p.second->lhs.name] != p.second) nonfinal.insert(p.second);
    features();
    if (!hasMac) { dependencies(); streams(); }
    returnValue();
    nonsum();
  }
};

//@cat d
static string dumpOp(const Op &o) {
  switch (o.k) {
  case 'c': return std::to_string(o.c);
  case 'v': return *o.name;
  case 't': return "t" + std::to_string(o.t);
  case 'm': return "M(" + o.mk + "," + (o.name ? *o.name : "None") + (o.idx ? "," + dumpOp(*o.idx) : "") + ")";
  }
  return "_";
}
static void dumpBlocks(const vector<Block *> &bl) {
  for (Block *b : bl) {
    fprintf(stderr, "B%d%s:", b->id, b->keep ? "k" : "");
    for (St *s : b->st) {
      if (s->k == 'a') { fprintf(stderr, " [%s = %s", dumpOp(s->lhs).c_str(), s->op.c_str()); for (auto &r : s->rhs) fprintf(stderr, " %s", dumpOp(r).c_str()); fprintf(stderr, "]"); }
      else if (s->k == 'c') fprintf(stderr, " [if %s %s %s]", dumpOp(s->a).c_str(), s->op.c_str(), dumpOp(s->b).c_str());
      else if (s->k == 'l') fprintf(stderr, " [%s = call %s]", dumpOp(s->lhs).c_str(), s->name.c_str());
      else fprintf(stderr, " [ret %s]", dumpOp(s->v).c_str());
    }
    fprintf(stderr, " ->");
    for (auto &p : b->succ) fprintf(stderr, " B%d%s", p.first->id, p.second == 1 ? "T" : p.second == 0 ? "F" : "");
    fprintf(stderr, "\n");
  }
}

//@cat c
// ---------------------------------------------------------------- 함수 단위 검사 (TypeChecker 등 7개 모듈)
static std::map<string, const FunctionDecl *> funcs, mainFuncs;

static bool isLoadE(const Expr *e) {      // 메모리에서 읽은 rvalue (배열 원소·역참조·멤버)
  auto *ic = dyn_cast<ImplicitCastExpr>(e);
  if (!ic || ic->getCastKind() != CK_LValueToRValue) return false;
  const Expr *in = stripW(ic->getSubExpr());
  return isa<ArraySubscriptExpr>(in) || isa<MemberExpr>(in) || isUn(in, UO_Deref);
}
static bool anyLoad(const Stmt *s) {
  bool r = false;
  walk(s, [&](Node n) { if (n.s && isa<Expr>(n.s) && isLoadE(cast<Expr>(n.s))) r = true; });
  return r;
}
static void liveNodes(const FunctionDecl *fd, const Stmt *root, const std::function<void(Node)> &f) {
  walkLive(fnCFG(fd), root, false, f);
}
static bool callGraph(const string &name, vector<string> &stack, std::set<string> &cats, vector<string> &notes) {
  for (auto &s : stack) if (s == name) { cats.insert("recursion"); notes.push_back("recursion: " + name); return false; }
  if ((int)stack.size() >= MAX_CALL_DEPTH) { cats.insert("call_depth"); notes.push_back("call depth: " + name); return false; }
  stack.push_back(name);
  const FunctionDecl *fd = funcs[name];
  vector<string> calls;
  liveNodes(fd, fd->getBody(), [&](Node n) { if (auto *c = dyn_cast_or_null<CallExpr>(n.s)) calls.push_back(callee(c)); });
  for (auto &cn : calls) {
    if (cn.empty() || IGNORED.count(cn)) continue;
    if (funcs.count(cn)) {
      if (!callGraph(cn, stack, cats, notes)) return false;
    } else {
      cats.insert("undefined_call"); notes.push_back("undefined call: " + cn);
    }
  }
  stack.pop_back();
  return true;
}

struct FnResult {
  std::set<string> cats;
  vector<string> st, notes;
};
static FnResult checkFunction(const FunctionDecl *fn) {
  FnResult R;
  auto &cats = R.cats;
  const FunctionDecl *bodyFn = funcs[fn->getNameAsString()];
  const Stmt *body = bodyFn->getBody();
  std::set<const Decl *> params(fn->param_begin(), fn->param_end());
  if (!isa<TypedefType>(fn->getReturnType().getTypePtr()))
    if (const char *c = typeCat(fn->getReturnType())) cats.insert(c);
  vector<string> stack;
  callGraph(fn->getNameAsString(), stack, cats, R.notes);
  // 무시 함수(printf 등) 인자는 검사하지 않는다
  std::set<const void *> skipN, alive;
  walk(body, [&](Node n) {
    if (auto *c = dyn_cast_or_null<CallExpr>(n.s))
      if (IGNORED.count(callee(c))) walk(c, [&](Node x) { if (x.s != c) skipN.insert(x.s ? (const void *)x.s : x.v); });
  });
  liveNodes(bodyFn, body, [&](Node n) { alive.insert(n.s ? (const void *)n.s : n.v); });
  auto isParam = [&](const Expr *e) { auto *d = dyn_cast<DeclRefExpr>(e); return d && params.count(d->getDecl()); };
  walk(body, [&](Node n) {
    const void *key = n.s ? (const void *)n.s : n.v;
    if (skipN.count(key) || !(alive.count(key) || n.v)) return;
    if (n.v) { if (const char *c = typeCat(n.v->getType())) cats.insert(c); return; }
    const Stmt *s = n.s;
    if (auto *e = dyn_cast<Expr>(s)) {
      auto *ic = dyn_cast<ImplicitCastExpr>(e);
      auto *dr = dyn_cast<DeclRefExpr>(e);
      bool excl = (ic && (ic->getCastKind() == CK_ArrayToPointerDecay || ic->getCastKind() == CK_FunctionToPointerDecay)) ||
                  (dr && isa<FunctionDecl>(dr->getDecl())) || isParam(e) || (ic && isParam(stripW(ic->getSubExpr())));
      if (!excl) if (const char *c = typeCat(e->getType())) cats.insert(c);
    }
    if (auto *a = dyn_cast<ArraySubscriptExpr>(s)) {
      OInt v = value(a->getRHS());
      auto *d = dyn_cast<DeclRefExpr>(stripW(a->getLHS()));
      bool arrDecl = d && (d->getType()->isArrayType() || (d->getType()->isPointerType() && d->getType()->getPointeeType()->isArrayType()));
      if (typeCat(a->getLHS()->getType()) == string("pointer") && !(v && *v == 0) && !arrDecl) cats.insert("pointer");
    }
    if (auto *c = dyn_cast<CallExpr>(s); c && ALLOC.count(callee(c))) cats.insert("malloc");
    else if (isa<GotoStmt>(s) || isa<IndirectGotoStmt>(s)) cats.insert("goto");
    else if (isa<SwitchStmt>(s)) cats.insert("switch");
    else if (auto *a = dyn_cast<ArraySubscriptExpr>(s)) { if (anyLoad(a->getRHS())) cats.insert("double_idx"); }
    else if (auto *m = dyn_cast<MemberExpr>(s); m && m->isArrow()) { if (anyLoad(m->getBase())) cats.insert("ptr_chain"); }
    else if (isUn(s, UO_Deref) && isLoadE(cast<UnaryOperator>(s)->getSubExpr()->IgnoreParens())) cats.insert("ptr_chain");
    else if (auto *b = dyn_cast<BinaryOperator>(s)) {
      if (!SAFE_BINOPS.count(opStr(b)) && !value(b)) { cats.insert("unsafe_op"); R.notes.push_back("op " + opStr(b)); }
    }
    if (isUn(s, UO_Not) && !value(cast<Expr>(s))) { cats.insert("unsafe_op"); R.notes.push_back("op ~"); }
    if (isLoop(s)) {
      bool nested = false;
      liveNodes(bodyFn, s, [&](Node x) { if (x.s && x.s != s && isLoop(x.s)) nested = true; });
      if (nested) cats.insert("nested_loop");
    }
  });
  // 전역 쓰기 (지역 static 도 전역처럼 메모리에 산다)
  walk(body, [&](Node n) {
    const Expr *lhs = nullptr;
    if (auto *b = dyn_cast_or_null<BinaryOperator>(n.s); b && (b->getOpcode() == BO_Assign || isa<CompoundAssignOperator>(b))) lhs = b->getLHS();
    if (auto *u = dyn_cast_or_null<UnaryOperator>(n.s); u && u->isIncrementDecrementOp()) lhs = u->getSubExpr();
    if (!lhs || !alive.count(n.s)) return;
    const Expr *e = lhs->IgnoreParens();
    auto glob = [](const Expr *x) { auto *v = refVar(x); return v && v->hasGlobalStorage(); };
    if (glob(e)) { cats.insert("global_write"); R.notes.push_back("global write"); }
    else if (auto *a = dyn_cast<ArraySubscriptExpr>(e))
      if (glob(stripW(a->getLHS())) && value(a->getRHS())) { cats.insert("global_write"); R.notes.push_back("global write[]"); }
  });
  // 생성 단계 조건
  Lower low;
  walk(body, [&](Node n) {
    if (isUn(n.s, UO_AddrOf))
      if (auto *d = dyn_cast<DeclRefExpr>(stripWC(cast<UnaryOperator>(n.s)->getSubExpr()))) low.addrTaken.insert(d->getDecl());
  });
  try {
    vector<Block *> bl = low.build(bodyFn);
    if (getenv("AST_V1_DEBUG")) dumpBlocks(bl);
    Gen(bl).run();
  } catch (Fail &f) {
    R.st.push_back(f.cat);
    R.notes.push_back("generation: " + f.msg);
  }
  return R;
}

//@cat c
// ---------------------------------------------------------------- prechecker (v1 prechecker.py 의 소스 텍스트 규칙)
static string removeComments(const string &s) {
  string a;
  for (size_t i = 0; i < s.size();) {                       // /* ... */ (DOTALL, 비탐욕)
    if (s.compare(i, 2, "/*") == 0) {
      size_t j = s.find("*/", i + 2);
      if (j != string::npos) { i = j + 2; continue; }
    }
    a += s[i++];
  }
  string b;
  for (size_t i = 0; i < a.size();) {                       // // ... 줄 끝
    if (a.compare(i, 2, "//") == 0) { while (i < a.size() && a[i] != '\n') i++; continue; }
    b += a[i++];
  }
  return b;
}
static string removeQuoted(const string &s, char q) {     // "(?:[^"\\]|\\.)*" → ""
  string out;
  for (size_t i = 0; i < s.size();) {
    if (s[i] == q) {
      size_t j = i + 1;
      bool ok = false;
      while (j < s.size()) {
        if (s[j] == q) { ok = true; break; }
        if (s[j] == '\\') { if (j + 1 < s.size() && s[j + 1] != '\n') { j += 2; continue; } break; }
        j++;
      }
      if (ok) { out += q; out += q; i = j + 1; continue; }
    }
    out += s[i++];
  }
  return out;
}
static bool isW(char c) { return isalnum((unsigned char)c) || c == '_'; }
static const char *TYPES[] = {"int", "long", "short", "unsigned", "signed", "char", "_Bool"};
static size_t typeAt(const string &s, size_t i) {          // \b(?:int|...)\b 가 i 에서 맞으면 길이
  if (i > 0 && isW(s[i - 1])) return 0;
  for (auto *t : TYPES) {
    size_t n = strlen(t);
    if (s.compare(i, n, t) == 0 && (i + n == s.size() || !isW(s[i + n]))) return n;
  }
  return 0;
}
static int countVarDecls(const string &code) {
  int total = 0;
  std::stringstream ss(code);
  string line;
  while (std::getline(ss, line)) {
    size_t a = line.find_first_not_of(" \t\r\f\v"), b = line.find_last_not_of(" \t\r\f\v");
    if (a == string::npos) continue;
    line = line.substr(a, b - a + 1);
    if (!typeAt(line, 0)) continue;
    if (line.find('(') != string::npos && line.find(')') != string::npos) continue;
    size_t semi = line.find(';');
    if (semi == string::npos) continue;
    string d = line.substr(0, semi), e;
    for (size_t i = 0; i < d.size();) {                     // \{[^}]*\} 제거
      if (d[i] == '{') { size_t j = d.find('}', i); if (j != string::npos) { i = j + 1; continue; } }
      e += d[i++];
    }
    string f;
    for (size_t i = 0; i < e.size();) { size_t n = typeAt(e, i); if (n) { i += n; continue; } f += e[i++]; }
    size_t x = f.find_first_not_of(" \t\r\n\f\v");
    if (x == string::npos) continue;
    total += std::count(f.begin(), f.end(), ',') + 1;
  }
  return total;
}

//@cat a
// ---------------------------------------------------------------- 프런트엔드 + 진입점
struct FirstError : DiagnosticConsumer {
  string msg;
  void HandleDiagnostic(DiagnosticsEngine::Level l, const Diagnostic &info) override {
    DiagnosticConsumer::HandleDiagnostic(l, info);
    if (l >= DiagnosticsEngine::Error && msg.empty()) {
      llvm::SmallString<256> s;
      info.FormatDiagnostic(s);
      msg = "error: " + string(s.str());
    }
  }
};
//@cat d
static string jstr(const string &s) {
  string o = "\"";
  for (char c : s) {
    if (c == '"' || c == '\\') { o += '\\'; o += c; }
    else if ((unsigned char)c < 0x20) { char b[8]; snprintf(b, sizeof b, "\\u%04x", c); o += b; }
    else o += c;
  }
  return o + "\"";
}
static string jlist(const vector<string> &v) {
  string o = "[";
  for (size_t i = 0; i < v.size(); i++) o += (i ? ", " : "") + jstr(v[i]);
  return o + "]";
}

int main(int argc, char **argv) {
  if (argc < 2) { fprintf(stderr, "usage: ast_v1 file.c [clang args]\n"); return 2; }
  auto t0 = std::chrono::steady_clock::now();
  string src = argv[1];
  //@cat a
  vector<string> args{"-w", "-resource-dir", "/usr/lib/llvm-14/lib/clang/14.0.0"};
  for (int i = 2; i < argc; i++) args.push_back(argv[i]);
  tooling::FixedCompilationDatabase db(".", args);
  tooling::ClangTool tool(db, {src});
  FirstError diag;
  tool.setDiagnosticConsumer(&diag);
  vector<std::unique_ptr<ASTUnit>> asts;
  int rc = tool.buildASTs(asts);
  auto t1 = std::chrono::steady_clock::now();
  vector<string> targets, fileAux;
  string err;
  std::map<string, FnResult> results;
  if (rc != 0 || asts.empty() || diag.getNumErrors() > 0) err = diag.msg.empty() ? "clang failed" : diag.msg;
  else {
    Ctx = &asts[0]->getASTContext();
    SourceManager &SM = Ctx->getSourceManager();
    for (Decl *d : Ctx->getTranslationUnitDecl()->decls()) {
      auto *fd = dyn_cast<FunctionDecl>(d);
      if (!fd || !fd->doesThisDeclarationHaveABody()) continue;
      bool inMain = SM.isInMainFile(SM.getExpansionLoc(fd->getLocation()));
      string name = fd->getNameAsString();
      funcs[name] = fd;
      if (inMain || !mainFuncs.count(name)) mainFuncs[name] = fd;
      bool g = false;
      walk(fd->getBody(), [&](Node n) { g = g || (n.s && isa<GotoStmt>(n.s)); });
      if (inMain && g) fileAux = {"goto"};
    }
    //@cat c
    std::ifstream in(src, std::ios::binary);
    std::stringstream ss;
    ss << in.rdbuf();
    if (countVarDecls(removeQuoted(removeQuoted(removeComments(ss.str()), '"'), '\'')) > MAX_VARS) fileAux.push_back("varcount");
    if (funcs.count("main")) {
      walk(funcs["main"]->getBody(), [&](Node n) {
        auto *c = dyn_cast_or_null<CallExpr>(n.s);
        string cn = c ? callee(c) : "";
        if (!cn.empty() && !MAIN_IGNORED.count(cn) && mainFuncs.count(cn) && cn != "main" &&
            std::find(targets.begin(), targets.end(), cn) == targets.end())
          targets.push_back(cn);
      });
      try {
        for (auto &t : targets) results[t] = checkFunction(mainFuncs[t]);
      } catch (Crash &c) {
        err = c.msg;
        targets.clear();
      }
    }
  }
  //@cat d
  auto t2 = std::chrono::steady_clock::now();
  string o = "{\"targets\": " + jlist(targets) + ", \"functions\": {";
  bool first = true;
  for (auto &t : targets) {
    auto &r = results[t];
    o += (first ? "" : ", ") + jstr(t) + ": {\"ir\": " + jlist(vector<string>(r.cats.begin(), r.cats.end())) +
         ", \"aux\": [], \"structural\": " + jlist(r.st) + ", \"notes\": " + jlist(r.notes) + "}";
    first = false;
  }
  o += "}, \"file_aux\": " + jlist(fileAux) + ", \"error\": " + (err.empty() ? "null" : jstr(err)) + "}";
  printf("%s\n", o.c_str());
  if (getenv("AST_V1_TIME"))
    fprintf(stderr, "frontend_ms %.2f analysis_ms %.2f\n", std::chrono::duration<double, std::milli>(t1 - t0).count(),
            std::chrono::duration<double, std::milli>(t2 - t1).count());
  fflush(stdout);
  _exit(0);                                    // ASTUnit 해제 생략 (빠른 종료)
}
