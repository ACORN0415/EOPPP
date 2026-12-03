// llvm_v1.cpp — v1.0 수용 판정을 LLVM IR 에서 계산한다 (C++ 네이티브 API 판). spec.py 형식 JSON 을 stdout 으로.
//
//   llvm_v1 <src.c> [추가 컴파일 인자...]
//
// llvm_check.py + llvm_gen.py 와 같은 규칙·같은 범주. 차이는 입력 경로뿐이다:
//   - clang 라이브러리(ToolInvocation + EmitLLVMOnlyAction)로 프로세스 안에서 -O0 -g IR 을 만들고
//     (clang-14 -O0 -g -Xclang -disable-O0-optnone -fno-discard-value-names 와 같은 인자)
//   - 체커 단계는 그 alloca 형태 Module 을 llvm::Instruction/Type/DI* 객체로 직접 본다
//   - 생성 단계는 같은 Module 에 PromotePass(mem2reg)를 프로세스 안에서 돌린 SSA 형태를 본다
//     (mem2reg 가 지우는 load 에 대한 정보 — 피연산자의 원래 변수, store 원천 — 는 돌리기 전에 기록)
#include "clang/Basic/Diagnostic.h"
#include "clang/Basic/FileManager.h"
#include "clang/CodeGen/CodeGenAction.h"
#include "clang/Frontend/CompilerInstance.h"
#include "clang/Frontend/TextDiagnosticPrinter.h"
#include "clang/Tooling/Tooling.h"
#include "llvm/Analysis/LoopInfo.h"
#include "llvm/IR/DebugInfo.h"
#include "llvm/IR/DebugInfoMetadata.h"
#include "llvm/IR/Dominators.h"
#include "llvm/IR/Instructions.h"
#include "llvm/IR/IntrinsicInst.h"
#include "llvm/IR/LLVMContext.h"
#include "llvm/IR/Module.h"
#include "llvm/IR/Operator.h"
#include "llvm/Passes/PassBuilder.h"
#include "llvm/Support/raw_ostream.h"
#include "llvm/Transforms/Utils/Mem2Reg.h"
#include <chrono>
#include <deque>
#include <fstream>
#include <functional>
#include <map>
#include <optional>
#include <set>
#include <sstream>

using namespace llvm;
using std::map;
using std::optional;
using std::set;
using std::string;
using std::vector;
typedef int64_t i64;

static const set<string> IGNORED = {"printf", "__printf_chk", "fprintf", "clock", "time", "memset", "memcpy"};
static const set<string> MAIN_IGNORED = {"printf", "__printf_chk", "clock", "time", "fprintf"};
static const set<string> ALLOC = {"malloc", "calloc", "realloc", "free", "aligned_alloc", "posix_memalign"};
static const int MAX_VARS = 127, MAX_CALL_DEPTH = 2;

static bool startsWith(StringRef s, StringRef p) { return s.startswith(p); }

// ============================================================================ prechecker (v1 prechecker.py 의미)
static bool isWord(char c) { return isalnum((unsigned char)c) || c == '_'; }

static string removeComments(const string &s) {
  string a, out;                                               // /\*.*?\*/ (DOTALL) 다음 //.*?$
  for (size_t i = 0; i < s.size();) {
    if (s.compare(i, 2, "/*") == 0) {
      size_t j = s.find("*/", i + 2);
      if (j == string::npos) { a += s.substr(i); break; }
      i = j + 2;
    } else a += s[i++];
  }
  for (size_t i = 0; i < a.size();) {
    if (a.compare(i, 2, "//") == 0) { while (i < a.size() && a[i] != '\n') i++; }
    else out += a[i++];
  }
  return out;
}

static string removeQuoted(const string &s, char q) {        // "(?:[^"\\]|\\.)*" → ""
  string out;
  for (size_t i = 0; i < s.size();) {
    if (s[i] == q) {
      size_t k = i + 1;
      bool ok = false;
      while (k < s.size()) {
        if (s[k] == q) { ok = true; break; }
        if (s[k] == '\\') { if (k + 1 < s.size() && s[k + 1] != '\n') k += 2; else break; }
        else k++;
      }
      if (ok) { out += q; out += q; i = k + 1; continue; }
    }
    out += s[i++];
  }
  return out;
}

static bool typeWordAt(const string &l, size_t i, size_t *len) {
  static const char *T[] = {"int", "long", "short", "unsigned", "signed", "char", "_Bool"};
  if (i > 0 && isWord(l[i - 1])) return false;
  for (auto *t : T) {
    size_t n = strlen(t);
    if (l.compare(i, n, t) == 0 && (i + n >= l.size() || !isWord(l[i + n]))) { *len = n; return true; }
  }
  return false;
}

static int countDecls(const string &code) {
  int total = 0;
  std::stringstream ss(code);
  string line;
  while (std::getline(ss, line, '\n')) {
    size_t b = line.find_first_not_of(" \t\r\v\f"), e = line.find_last_not_of(" \t\r\v\f");
    if (b == string::npos) continue;
    line = line.substr(b, e - b + 1);
    size_t n;
    if (!typeWordAt(line, 0, &n)) continue;
    if (line.find('(') != string::npos && line.find(')') != string::npos) continue;
    if (line.find(';') == string::npos) continue;
    string d = line.substr(0, line.find(';')), d2, d3;
    for (size_t i = 0; i < d.size();) {                         // \{[^}]*\} 제거
      size_t j = d[i] == '{' ? d.find('}', i) : string::npos;
      if (j != string::npos) i = j + 1; else d2 += d[i++];
    }
    for (size_t i = 0; i < d2.size();) {                        // 타입 키워드 제거
      if (typeWordAt(d2, i, &n)) i += n; else d3 += d2[i++];
    }
    if (d3.find_first_not_of(" \t\r\n\v\f") != string::npos) total += std::count(d3.begin(), d3.end(), ',') + 1;
  }
  return total;
}

static vector<string> precheck(const string &path) {
  std::ifstream f(path, std::ios::binary);
  if (!f) return {"varcount"};                                  // Python: 'Cannot read file' 오류 → varcount
  std::stringstream b;
  b << f.rdbuf();
  string c = removeQuoted(removeQuoted(removeComments(b.str()), '"'), '\'');
  set<string> out;
  for (size_t i = c.find("goto"); i != string::npos; i = c.find("goto", i + 1))
    if ((i == 0 || !isWord(c[i - 1])) && (i + 4 >= c.size() || !isWord(c[i + 4]))) { out.insert("goto"); break; }
  if (countDecls(c) > MAX_VARS) out.insert("varcount");
  return vector<string>(out.begin(), out.end());
}

// ============================================================================ 프런트엔드 (clang 라이브러리)
struct EmitIR : clang::tooling::ToolAction {
  LLVMContext &Ctx;
  std::unique_ptr<Module> M;
  explicit EmitIR(LLVMContext &C) : Ctx(C) {}
  bool runInvocation(std::shared_ptr<clang::CompilerInvocation> Inv, clang::FileManager *Files,
                     std::shared_ptr<clang::PCHContainerOperations> PCH, clang::DiagnosticConsumer *DC) override {
    clang::CompilerInstance CI(std::move(PCH));
    CI.setInvocation(std::move(Inv));
    CI.setFileManager(Files);
    CI.createDiagnostics(DC, false);
    CI.createSourceManager(*Files);
    clang::EmitLLVMOnlyAction A(&Ctx);
    if (!CI.ExecuteAction(A)) return false;
    M = A.takeModule();
    return M != nullptr;
  }
};

static std::unique_ptr<Module> emit(const string &src, const vector<string> &extra, LLVMContext &C, string &err) {
  vector<string> args = {"/usr/lib/llvm-14/bin/clang", "-O0", "-g", "-Xclang", "-disable-O0-optnone",
                         "-fno-discard-value-names", "-w", "-c", "-o", "/dev/null"};
  args.insert(args.end(), extra.begin(), extra.end());
  args.push_back(src);
  string diag;
  raw_string_ostream ds(diag);
  clang::DiagnosticOptions *DO = new clang::DiagnosticOptions();
  clang::TextDiagnosticPrinter P(ds, DO);
  IntrusiveRefCntPtr<clang::FileManager> FM(new clang::FileManager(clang::FileSystemOptions()));
  EmitIR act(C);
  clang::tooling::ToolInvocation TI(args, &act, FM.get(), std::make_shared<clang::PCHContainerOperations>());
  TI.setDiagnosticConsumer(&P);
  bool ok = TI.run();
  ds.flush();
  if (!ok || !act.M) { err = diag.empty() ? "clang failed" : diag.substr(0, 300); return nullptr; }
  return std::move(act.M);
}

// ============================================================================ 체커 단계 (alloca 형태)
// llvm_check.py 의 정규식 판정을 타입·명령 질의로 옮긴다. 정규식이 보던 '텍스트 조각'의 의미를 그대로 맞춘다.
static bool isFP(Type *T) { return T->isHalfTy() || T->isFloatTy() || T->isDoubleTy() || T->isX86_FP80Ty(); }

static bool floatAny(Type *T, int d = 0) {                    // 타입 문자열 어디에든 float/double 이 있다
  if (d > 8) return false;
  if (isFP(T)) return true;
  if (T->isPointerTy()) return floatAny(T->getPointerElementType(), d + 1);
  if (T->isArrayTy()) return floatAny(T->getArrayElementType(), d + 1);
  if (auto *V = dyn_cast<VectorType>(T)) return floatAny(V->getElementType(), d + 1);
  if (auto *S = dyn_cast<StructType>(T))
    if (!S->hasName()) for (Type *E : S->elements()) if (floatAny(E, d + 1)) return true;
  if (auto *F = dyn_cast<FunctionType>(T)) {
    if (floatAny(F->getReturnType(), d + 1)) return true;
    for (Type *P : F->params()) if (floatAny(P, d + 1)) return true;
  }
  return false;
}

static bool floatFirstPart(Type *T, int d = 0) {              // 'load T, ...' / 'alloca T, ...' 의 첫 쉼표 앞
  if (d > 8) return false;
  if (isFP(T)) return true;
  if (T->isPointerTy()) return floatFirstPart(T->getPointerElementType(), d + 1);
  if (T->isArrayTy()) return floatFirstPart(T->getArrayElementType(), d + 1);
  if (auto *V = dyn_cast<VectorType>(T)) return floatFirstPart(V->getElementType(), d + 1);
  if (auto *S = dyn_cast<StructType>(T)) return !S->hasName() && S->getNumElements() && floatFirstPart(S->getElementType(0), d + 1);
  if (auto *F = dyn_cast<FunctionType>(T))
    return floatFirstPart(F->getReturnType(), d + 1) || (F->getNumParams() && floatFirstPart(F->getParamType(0), d + 1));
  return false;
}

static bool floatFirstToken(Type *T) {                         // 'store T v' 의 T 첫 토큰
  while (T->isPointerTy()) T = T->getPointerElementType();
  if (auto *F = dyn_cast<FunctionType>(T)) return floatFirstToken(F->getReturnType());
  return isFP(T);
}

static Type *stripPtr(Type *T) { while (T->isPointerTy()) T = T->getPointerElementType(); return T; }

static bool namedStruct(Type *T, StringRef prefix) {
  auto *S = dyn_cast<StructType>(T);
  return S && S->hasName() && startsWith(S->getName(), prefix);
}

static bool isEnumType(const DIType *T, int d = 0) {           // typedef·const·포인터(DIDerivedType)를 거쳐 enum 인가
  if (!T || d > 8) return false;
  if (auto *C = dyn_cast<DICompositeType>(T)) return C->getTag() == dwarf::DW_TAG_enumeration_type;
  if (auto *D = dyn_cast<DIDerivedType>(T)) return isEnumType(D->getBaseType(), d + 1);
  return false;
}

static bool isZeroInt(const Value *V) {
  auto *C = dyn_cast<ConstantInt>(V);
  return C && C->getBitWidth() > 1 && C->isZero();
}

struct FuncResult {
  set<string> ir, aux;
  vector<string> structural, notes;
};

struct FunctionCheck {
  Function &F;
  FuncResult &R;
  FunctionCheck(Function &F, FuncResult &R) : F(F), R(R) {}

  static bool regSlot(const Value *p) {                         // 지역 스칼라 alloca (= v1.0 레지스터 변수)
    auto *A = dyn_cast<AllocaInst>(p);
    if (!A) return false;
    Type *T = A->getAllocatedType();
    return T->isIntegerTy(8) || T->isIntegerTy(16) || T->isIntegerTy(32) || T->isIntegerTy(64);
  }

  bool fromMemory(const Value *v, int d = 0) {                 // 메모리(전역·배열·포인터)에서 읽힌 값인가
    auto *I = dyn_cast<Instruction>(v);
    if (d > 6 || !I) return false;
    if (auto *L = dyn_cast<LoadInst>(I)) return !regSlot(L->getPointerOperand());
    if (isa<SExtInst>(I) || isa<ZExtInst>(I) || isa<TruncInst>(I)) return fromMemory(I->getOperand(0), d + 1);
    switch (I->getOpcode()) {
    case Instruction::Add: case Instruction::Sub: case Instruction::Mul:
    case Instruction::Shl: case Instruction::AShr: case Instruction::LShr:
      return fromMemory(I->getOperand(0), d + 1) || fromMemory(I->getOperand(1), d + 1);
    }
    return false;
  }

  // [N x T](T 는 배열 아님) 위의 'inbounds ..., i64 0, i64 idx' GEP
  static bool arrayElemGEP(const GEPOperator *G) {
    auto *AT = dyn_cast<ArrayType>(G->getSourceElementType());
    return G->isInBounds() && AT && !AT->getElementType()->isArrayTy() && G->getNumIndices() == 2 &&
           G->getOperand(1)->getType()->isIntegerTy(64) && isZeroInt(G->getOperand(1)) &&
           G->getOperand(2)->getType()->isIntegerTy(64);
  }

  void run() {
    // 타입: 반환 타입, 지역 변수(alloca, 매개변수 .addr 제외)
    Type *RT = F.getReturnType();
    if (!(isa<StructType>(RT) && !cast<StructType>(RT)->hasName())) {
      if (isFP(stripPtr(RT))) R.ir.insert("float");
      if (RT->isPointerTy()) R.ir.insert("pointer");
      if (namedStruct(stripPtr(RT), "struct.")) R.ir.insert("struct");
      if (namedStruct(stripPtr(RT), "union.")) R.ir.insert("union");
    }
    int nVars = 0;
    for (auto &I : instructions(F))
      if (auto *A = dyn_cast<AllocaInst>(&I)) {
        StringRef n = A->getName();
        if (n != "retval" && !n.endswith(".addr")) nVars++;
        if (n.endswith(".addr")) continue;
        Type *T = A->getAllocatedType();
        if (floatAny(T)) R.ir.insert("float");
        if (T->isPointerTy()) R.ir.insert("pointer");
        if (namedStruct(stripPtr(T), "struct.")) R.ir.insert("struct");
        if (namedStruct(stripPtr(T), "union.")) R.ir.insert("union");
      }
    // 명령
    for (auto &I : instructions(F)) {
      if (auto *C = dyn_cast<CallInst>(&I)) {
        Function *callee = C->getCalledFunction();
        if (!callee) { R.ir.insert("undefined_call"); continue; }
        StringRef n = callee->getName();
        if (startsWith(n, "llvm.")) {
          if (startsWith(n, "llvm.dbg.") || startsWith(n, "llvm.lifetime.") || startsWith(n, "llvm.memset") ||
              startsWith(n, "llvm.memcpy")) continue;
          R.notes.push_back("intrinsic " + n.str());
        } else if (ALLOC.count(n.str())) R.ir.insert("malloc");
        continue;
      }
      unsigned op = I.getOpcode();
      if (isa<SwitchInst>(I)) R.ir.insert("switch");
      else if (op == Instruction::SDiv || op == Instruction::UDiv || op == Instruction::SRem || op == Instruction::URem ||
               op == Instruction::And || op == Instruction::Or || op == Instruction::Xor) {
        if (!I.getType()->isIntegerTy(1)) R.ir.insert("unsafe_op");
      } else if (op == Instruction::FAdd || op == Instruction::FSub || op == Instruction::FMul || op == Instruction::FDiv ||
                 op == Instruction::FRem || op == Instruction::FNeg || op == Instruction::FCmp || op == Instruction::FPToSI ||
                 op == Instruction::SIToFP || op == Instruction::FPExt || op == Instruction::FPTrunc) {
        R.ir.insert("float");
      } else if (auto *G = dyn_cast<GetElementPtrInst>(&I)) {
        auto *GO = cast<GEPOperator>(G);
        auto *base = G->getPointerOperand();
        if (arrayElemGEP(GO) && !(isa<ConstantExpr>(base) && cast<ConstantExpr>(base)->getOpcode() == Instruction::GetElementPtr) &&
            fromMemory(G->getOperand(2)))
          R.ir.insert("double_idx");                            // A[B[i]]
        if (G->isInBounds() && namedStruct(G->getSourceElementType(), "struct.") && G->getNumIndices() >= 1 &&
            (isa<Instruction>(base) || isa<Argument>(base)) && !isa<AllocaInst>(base) && fromMemory(base))
          R.ir.insert("ptr_chain");                             // node->next
      } else if (auto *S = dyn_cast<StoreInst>(&I)) {
        if (floatFirstToken(S->getValueOperand()->getType())) R.ir.insert("float");
        Value *p = S->getPointerOperand();
        if (isa<GlobalVariable>(p)) R.ir.insert("global_write");
        else if (auto *CE = dyn_cast<ConstantExpr>(p)) {        // a[3] = ... (상수 GEP 식)
          auto *G = dyn_cast<GEPOperator>(CE);
          if (G && arrayElemGEP(G) && isa<GlobalVariable>(G->getPointerOperand()) &&
              isa<ConstantInt>(G->getOperand(2)) && !cast<ConstantInt>(G->getOperand(2))->isNegative())
            R.ir.insert("global_write");
        }
        // llvm_check.py 의 세 번째 형태('%p = getelementptr ... \S+ @g, i64 0, i64 C')는 typed pointer
        // 텍스트에서 '[N x T]* @g' 가 한 토큰이 아니어서 맞는 경우가 없다 — 같은 판정을 위해 옮기지 않는다.
      } else if (auto *L = dyn_cast<LoadInst>(&I)) {
        if (floatFirstPart(L->getType())) R.ir.insert("float");
      } else if (auto *A = dyn_cast<AllocaInst>(&I)) {
        if (floatFirstPart(A->getAllocatedType())) R.ir.insert("float");
      }
    }
    if (nVars + (int)F.arg_size() > MAX_VARS)                   // v1 용량 판정은 prechecker(file_aux)뿐 — 기록만
      R.notes.push_back("declared vars " + std::to_string(nVars + F.arg_size()) + " > " + std::to_string(MAX_VARS));
    // 중첩 루프: LoopInfo (DominatorTree 기반 natural loop, 같은 머리 합침)
    DominatorTree DT(F);
    LoopInfo LI(DT);
    for (Loop *L : LI.getLoopsInPreorder())
      if (!L->isInnermost()) { R.ir.insert("nested_loop"); break; }
    // debug info (aux): 지역 변수·매개변수의 DILocalVariable 타입이 enum
    for (auto &I : instructions(F))
      if (auto *D = dyn_cast<DbgDeclareInst>(&I))
        if (isEnumType(D->getVariable()->getType())) R.aux.insert("enum");
  }
};

static Function *directCallee(const Instruction &I) {
  auto *C = dyn_cast<CallInst>(&I);
  Function *f = C ? C->getCalledFunction() : nullptr;
  return f && !startsWith(f->getName(), "llvm.") ? f : nullptr;
}

static set<string> callGraphChecks(Function *target) {        // StructureChecker: 재귀, 깊이, 본문 없는 호출
  set<string> cats;
  vector<Function *> stack;
  std::function<bool(Function *)> visit = [&](Function *f) {
    if (std::find(stack.begin(), stack.end(), f) != stack.end()) { cats.insert("recursion"); return false; }
    if ((int)stack.size() >= MAX_CALL_DEPTH) { cats.insert("call_depth"); return false; }
    stack.push_back(f);
    for (auto &I : instructions(*f))
      if (Function *c = directCallee(I)) {
        if (IGNORED.count(c->getName().str())) continue;
        if (!c->isDeclaration()) { if (!visit(c)) return false; }
        else cats.insert("undefined_call");
      }
    stack.pop_back();
    return true;
  };
  visit(target);
  return cats;
}

// ============================================================================ 생성 단계 (SSA 형태, GCC -O0 GIMPLE 흉내)
// mem2reg 가 지우는 -O0 정보: 명령 피연산자의 원래 변수, 블록·변수별 store 원천, ret 피연산자의 원래 변수.
struct AllocaFacts {
  map<const Value *, string> avar;                              // alloca → 변수 이름 (dbg.declare)
  map<const Instruction *, vector<string>> origin;              // 이름 있는 명령 → 피연산자별 원래 변수 ("" 없음)
  map<std::pair<const BasicBlock *, string>, vector<string>> sorg;   // (블록, 변수) → store 원천들
  map<const BasicBlock *, string> retOrigin;
};
static const string LIT = "\x01lit", PHISRC = "\x01phi";

static AllocaFacts collectFacts(Function &F) {
  AllocaFacts A;
  for (auto &I : instructions(F))
    if (auto *D = dyn_cast<DbgDeclareInst>(&I))
      if (Value *a = D->getAddress()) if (isa<Instruction>(a) || isa<Argument>(a)) A.avar[a] = D->getVariable()->getName().str();
  auto loadVar = [&](const Value *v) -> string {
    auto *L = dyn_cast<LoadInst>(v);
    if (!L) return "";
    auto it = A.avar.find(L->getPointerOperand());
    return it == A.avar.end() ? "" : it->second;
  };
  for (auto &BB : F)
    for (auto &I : BB) {
      if (I.hasName() && !isa<LoadInst>(I)) {
        vector<string> o;
        for (auto &U : I.operands()) o.push_back(loadVar(U.get()));
        A.origin[&I] = o;
      }
      if (auto *S = dyn_cast<StoreInst>(&I)) {
        auto it = A.avar.find(S->getPointerOperand());
        if (it == A.avar.end()) continue;
        Value *v = S->getValueOperand();
        A.sorg[{&BB, it->second}].push_back(isa<ConstantInt>(v) ? LIT : loadVar(v));
      }
      if (auto *Rt = dyn_cast<ReturnInst>(&I))
        if (Rt->getReturnValue() && !A.retOrigin.count(&BB)) A.retOrigin[&BB] = loadVar(Rt->getReturnValue());
    }
  return A;
}

// 값: llvm 값 / 생성기 임시(_tN) / 생성기 리터럴 / 메모리 위치 (기저 이름, 인덱스 값)
struct Val {
  const Value *v = nullptr;
  int t = 0;
  bool L = false;
  i64 n = 0;
  bool M = false;
  string base;
  const Value *idx = nullptr;
  static Val of(const Value *x) { Val r; r.v = x; return r; }
  static Val lit(i64 x) { Val r; r.L = true; r.n = x; return r; }
  static Val tmp(int k) { Val r; r.t = k; return r; }
  static Val mem(string b, const Value *i) { Val r; r.M = true; r.base = b; r.idx = i; return r; }
  bool isLit() const { return !M && (L || (v && isa<ConstantInt>(v))); }
  i64 litv() const {
    if (L) return n;
    auto *C = cast<ConstantInt>(v);
    return C->getBitWidth() == 1 ? (i64)C->getZExtValue() : C->getSExtValue();
  }
  bool isBool() const { return v && isa<ConstantInt>(v) && cast<ConstantInt>(v)->getBitWidth() == 1; }
  uintptr_t key() const { return M ? 0 : v ? (uintptr_t)v : t ? ((uintptr_t)t << 1 | 1) : 0; }
  bool str() const { return !M; }
};
static bool same(const Val &a, const Val &b) {                // Python 토큰 문자열 비교
  if (a.M || b.M) return a.M && b.M && a.base == b.base && a.idx == b.idx;
  if (a.isLit() || b.isLit()) return a.isLit() && b.isLit() && a.litv() == b.litv() && a.isBool() == b.isBool();
  return a.v == b.v && a.t == b.t;
}

struct Stmt {
  char kind;                                                    // a(ssign) c(ond) k(call) r(et)
  Val lhs;
  string op;
  vector<Val> rhs;
  vector<string> org;
  bool hidden = false;
  const BasicBlock *t = nullptr, *f = nullptr;
  bool hasLhs = false;
};

static bool isBinop(const Instruction *I) {
  switch (I->getOpcode()) {
  case Instruction::Add: case Instruction::Sub: case Instruction::Mul: case Instruction::Shl: case Instruction::AShr:
  case Instruction::LShr: case Instruction::SDiv: case Instruction::UDiv: case Instruction::SRem: case Instruction::URem:
  case Instruction::And: case Instruction::Or: case Instruction::Xor: return true;
  }
  return false;
}
static bool isCast(const Instruction *I) { return isa<SExtInst>(I) || isa<ZExtInst>(I) || isa<TruncInst>(I) || isa<BitCastInst>(I); }
static bool isArith(const Instruction *I) {
  switch (I->getOpcode()) {
  case Instruction::Add: case Instruction::Sub: case Instruction::Mul: case Instruction::Shl: case Instruction::AShr:
  case Instruction::LShr: return true;
  }
  return false;
}
static const DbgValueInst *asDbgValue(const Instruction &I) { return dyn_cast<DbgValueInst>(&I); }
static bool isDigits(const string &s) {
  size_t i = s.find_first_not_of('-');
  return i != string::npos && s.find_first_not_of("0123456789", i) == string::npos;
}
static string cmpSym(CmpInst::Predicate p) {
  switch (p) {
  case CmpInst::ICMP_SGT: case CmpInst::ICMP_UGT: return ">";
  case CmpInst::ICMP_SGE: case CmpInst::ICMP_UGE: return ">=";
  case CmpInst::ICMP_SLT: case CmpInst::ICMP_ULT: return "<";
  case CmpInst::ICMP_SLE: case CmpInst::ICMP_ULE: return "<=";
  case CmpInst::ICMP_EQ: return "==";
  default: return "!=";
  }
}
static bool test(const string &op, i64 a, i64 b) {
  return op == ">" ? a > b : op == ">=" ? a >= b : op == "<" ? a < b : op == "<=" ? a <= b : op == "==" ? a == b : a != b;
}

typedef const BasicBlock *BB;
static const uintptr_t UNKNOWN = 1, PHIV = 2, NOVAL = 3;      // var_values 의 '?', 'PHI', 해석 불가 dbg 값

struct Fn {
  Function &F;
  AllocaFacts &A;
  vector<BB> order, nodes;
  map<BB, vector<BB>> succ, preds, esucc, epreds;
  set<BB> join;
  map<uintptr_t, string> name;
  map<uintptr_t, Stmt *> sdef;
  map<BB, vector<Stmt *>> stmts;
  map<BB, BB> foldBr;
  std::deque<Stmt> pool;
  int nfresh = 0;

  Fn(Function &F, AllocaFacts &A) : F(F), A(A) {
    for (auto &B : F) order.push_back(&B);
    for (BB b : order) {
      auto *Br = dyn_cast<BranchInst>(b->getTerminator());
      if (Br) for (unsigned k = 0; k < Br->getNumSuccessors(); k++) succ[b].push_back(Br->getSuccessor(k));
      else succ[b];
    }
    for (BB b : order) for (BB s : succ[b]) preds[s].push_back(b);
    for (BB b : order) if (preds[b].size() > 1) join.insert(b);
    buildStmts();
    for (auto &kv : foldBr) succ[kv.first] = {kv.second};
    set<BB> live;
    vector<BB> work = {order[0]};
    while (!work.empty()) {
      BB b = work.back(); work.pop_back();
      if (live.insert(b).second) for (BB s : succ[b]) work.push_back(s);
    }
    vector<BB> o2;
    for (BB b : order) if (live.count(b)) o2.push_back(b);
    order = o2;
    preds.clear();
    for (BB b : order) for (BB s : succ[b]) preds[s].push_back(b);
    buildCfg();
  }

  // 'uses' — Python 판이 피연산자로 기록하는 사용처 (산술·캐스트·비교·select·phi·load·store·GEP·ret·dbg.value)
  vector<const Instruction *> recUsers(const Value *v) {
    vector<const Instruction *> out;
    for (const User *U : v->users()) {
      auto *I = dyn_cast<Instruction>(U);
      if (!I) continue;
      if (isBinop(I) || isCast(I) || isa<ICmpInst>(I) || isa<SelectInst>(I) || isa<PHINode>(I) || isa<LoadInst>(I) ||
          isa<StoreInst>(I) || isa<GetElementPtrInst>(I) || isa<ReturnInst>(I))
        out.push_back(I);
    }
    SmallVector<DbgValueInst *, 2> dv;
    findDbgValues(dv, const_cast<Value *>(v));
    for (auto *D : dv) if (D->getFunction() == &F) out.push_back(D);
    return out;
  }

  string origin(const Instruction *I, unsigned k) {           // mem2reg 가 상수로 바꾼 피연산자의 원래 변수
    auto it = A.origin.find(I);
    return it == A.origin.end() || k >= it->second.size() ? "" : it->second[k];
  }
  static string var(const DbgValueInst *D) { return D->getVariable()->getName().str(); }
  static uintptr_t dbgTok(const DbgValueInst *D) { Value *v = D->getValue(); return v ? (uintptr_t)v : NOVAL; }
  const Instruction *inst(const Val &v) { return v.M || !v.v ? nullptr : dyn_cast<Instruction>(v.v); }

  optional<i64> cnst(const Val &v, int d = 0) {
    if (v.isLit()) return v.litv();
    auto *I = inst(v);
    if (I && isCast(I) && d < 8) return cnst(Val::of(I->getOperand(0)), d + 1);
    return std::nullopt;
  }

  static string vname(const Value *v) {
    if (v->hasName()) return v->getName().str();
    if (isa<UndefValue>(v)) return "undef";
    if (isa<ConstantPointerNull>(v)) return "null";
    char b[32];
    snprintf(b, sizeof b, "#%p", (const void *)v);
    return b;
  }
  static const Value *lastNamed(const Value *v, int d = 0) {   // 피연산자 텍스트의 마지막 @/% 이름
    if (isa<GlobalValue>(v) || isa<Instruction>(v) || isa<Argument>(v)) return v;
    const Value *r = nullptr;
    if (auto *C = dyn_cast<ConstantExpr>(v))
      if (d < 8) for (auto &U : C->operands()) if (auto *x = lastNamed(U.get(), d + 1)) r = x;
    return r;
  }
  static const GlobalValue *firstGlobal(const Value *v, int d = 0) {
    if (auto *g = dyn_cast<GlobalValue>(v)) return g;
    if (auto *C = dyn_cast<ConstantExpr>(v))
      if (d < 8) for (auto &U : C->operands()) if (auto *x = firstGlobal(U.get(), d + 1)) return x;
    return nullptr;
  }

  Val mem(const Value *p) {                                     // 포인터 → (기저, 인덱스|None)
    if (auto *G = dyn_cast<GEPOperator>(p)) {
      const Value *b = lastNamed(G->getPointerOperand());
      string base = "*";
      if (b && (isa<GlobalValue>(b) || !isa<Instruction>(b) || isa<AllocaInst>(b))) base = vname(b);
      if (G->getNumIndices() >= 2 && isZeroInt(G->getOperand(1)) && G->getSourceElementType()->isArrayTy())
        return Val::mem(base, G->getOperand(2));
      return Val::mem(base != "*" ? base + ".f" : "*", nullptr);
    }
    if (auto *g = firstGlobal(p)) return Val::mem(g->getName().str(), nullptr);
    return Val::mem("*", nullptr);
  }

  string base(const Val &v) {
    if (v.M) return "";
    auto it = name.find(v.key());
    return it == name.end() ? "" : it->second;
  }
  Stmt *sd(const Val &v) {
    if (v.M) return nullptr;
    auto it = sdef.find(v.key());
    return it == sdef.end() ? nullptr : it->second;
  }
  string clean(const Val &v, int d = 0) {                       // generator._get_clean_name
    if (v.M) return v.idx ? v.base + "[" + clean(Val::of(v.idx)) + "]" : v.base;
    if (v.isLit()) return std::to_string(v.litv());
    auto it = name.find(v.key());
    if (it != name.end()) return it->second;
    Stmt *s = sd(v);
    if (s && d < 30) {
      if (s->op == "load") return clean(s->rhs[0]);
      if (s->op == "cast" || s->op == "copy" || s->op == "skip") return !s->org[0].empty() ? s->org[0] : clean(s->rhs[0], d + 1);
    }
    return "ssa_" + (v.v ? vname(v.v) : "_t" + std::to_string(v.t));
  }
  string opname(Stmt *s, int k) { return !s->org[k].empty() ? s->org[k] : clean(s->rhs[k]); }
  string obase(Stmt *s, int k) { return !s->org[k].empty() ? s->org[k] : base(s->rhs[k]); }

  Stmt *mk(char kind, Val lhs, bool hasLhs, string op, vector<Val> rhs, vector<string> org) {
    pool.push_back(Stmt{kind, lhs, op, rhs, org});
    Stmt *s = &pool.back();
    s->hasLhs = hasLhs;
    if (s->org.size() < s->rhs.size()) s->org.resize(s->rhs.size());
    return s;
  }
  Val fresh() { return Val::tmp(++nfresh); }

  // dbg.value 데이터 흐름: 블록 입구에서 각 변수의 현재 값 (모든 선행이 같을 때만)
  typedef map<string, uintptr_t> VarMap;
  VarMap meet(BB b, map<BB, VarMap> &out) {
    VarMap cur;
    vector<VarMap *> ps;
    for (BB p : preds[b]) if (out.count(p)) ps.push_back(&out[p]);
    set<string> xs;
    for (auto *p : ps) for (auto &kv : *p) xs.insert(kv.first);
    for (auto &x : xs) {
      set<uintptr_t> vals;
      for (auto *p : ps) { auto it = p->find(x); vals.insert(it == p->end() ? UNKNOWN : it->second); }
      cur[x] = vals.size() == 1 ? *vals.begin() : PHIV;
    }
    return cur;
  }
  map<BB, VarMap> varValues() {
    map<BB, VarMap> out;
    for (int it = 0; it < 50; it++) {
      bool changed = false;
      for (BB b : order) {
        VarMap cur = meet(b, out);
        for (auto &I : *b) if (auto *D = asDbgValue(I)) cur[var(D)] = dbgTok(D);
        auto o = out.find(b);
        if (o == out.end() || o->second != cur) { out[b] = cur; changed = true; }
      }
      if (!changed) break;
    }
    return out;
  }

  // GCC 가 GIMPLE 을 만들며 하는 접기: x+x → x*2, x-x → 0, x-C → x+(-C), 0-x → -x, 상수는 오른쪽
  Stmt *binop(const Instruction *I) {
    Val a = Val::of(I->getOperand(0)), b = Val::of(I->getOperand(1));
    vector<string> org = {origin(I, 0), origin(I, 1)};
    string op = I->getOpcodeName();
    bool sameV = (same(a, b) && !a.isLit()) || (!org[0].empty() && org[0] == org[1]);
    bool sl0 = a.isLit() && org[0].empty(), sl1 = b.isLit() && org[1].empty();
    Val lhs = Val::of(I);
    if (op == "add" && sameV) return mk('a', lhs, true, "mul", {a, Val::lit(2)}, {org[0], ""});
    if (op == "sub" && sameV) return mk('a', lhs, true, "const", {Val::lit(0)}, {""});
    if (op == "sub" && sl0 && a.litv() == 0) return mk('a', lhs, true, "neg", {b}, {org[1]});
    if (op == "sub" && sl1) return mk('a', lhs, true, "add", {a, Val::lit(-b.litv())}, org);
    if ((op == "add" || op == "mul") && sl0 && !b.isLit()) return mk('a', lhs, true, op, {b, a}, {org[1], org[0]});
    return mk('a', lhs, true, op, {a, b}, org);
  }

  Stmt *cond(BB b, const BranchInst *Br) {
    Val c = Val::of(Br->getCondition());
    auto *d = dyn_cast<ICmpInst>(Br->getCondition());
    if (!d) {
      Stmt *s = mk('c', Val(), false, "!=", {c, Val::lit(0)}, {"", ""});
      s->t = Br->getSuccessor(0); s->f = Br->getSuccessor(1);
      return s;
    }
    Val x = Val::of(d->getOperand(0)), y = Val::of(d->getOperand(1));
    auto p = d->getPredicate();
    vector<string> org = {origin(d, 0), origin(d, 1)};
    if ((same(x, y) && !x.isLit()) || (!org[0].empty() && org[0] == org[1])) {
      // GCC 는 x op x 를 상수로 접고 죽은 분기를 지운다
      string sym = cmpSym(p);
      foldBr[b] = (sym == "==" || sym == ">=" || sym == "<=") ? Br->getSuccessor(0) : Br->getSuccessor(1);
      return nullptr;
    }
    if (cnst(x) && org[0].empty() && !cnst(y)) { std::swap(x, y); p = CmpInst::getSwappedPredicate(p); std::swap(org[0], org[1]); }
    Stmt *s = mk('c', Val(), false, cmpSym(p), {x, y}, org);
    s->t = Br->getSuccessor(0); s->f = Br->getSuccessor(1);
    return s;
  }

  void buildStmts() {
    map<BB, VarMap> out = varValues();
    for (BB b : order) {
      VarMap cur = meet(b, out);
      vector<Stmt *> st;
      set<uintptr_t> mine;
      map<string, int> left;
      for (auto &I : *b) if (auto *D = asDbgValue(I)) left[var(D)]++;
      for (auto &II : *b) {
        const Instruction *I = &II;
        Stmt *s = nullptr;
        if (auto *D = asDbgValue(II)) {
          uintptr_t v = dbgTok(D);
          string x = var(D);
          auto oi = cur.find(x);
          uintptr_t old = oi == cur.end() ? 0 : oi->second;
          cur[x] = v;
          int l = --left[x];
          auto si = A.sorg.find({b, x});
          static const vector<string> none;
          const vector<string> &stores = si == A.sorg.end() ? none : si->second;
          string src = l < (int)stores.size() ? stores[stores.size() - 1 - l] : PHISRC;   // 뒤쪽 dbg.value = store
          const Value *V = v > NOVAL ? (const Value *)v : nullptr;
          if (src == x || (src == PHISRC && v == old) || (V && isa<UndefValue>(V))) continue;   // x = x / 합류점 재기록
          if (!V) continue;
          if ((mine.count(v) && !name.count(v)) || (isa<Argument>(V) && V->getName() == x)) { name[v] = x; continue; }
          string o = (src != LIT && src != PHISRC) ? src : "";
          Val val = Val::of(V);
          s = mk('a', fresh(), true, val.isLit() && o.empty() ? "const" : "copy", {val}, {o});
          name[s->lhs.key()] = x;
        } else if (isa<PHINode>(I)) {
          mine.insert((uintptr_t)I);
          continue;
        } else if (isBinop(I)) {
          s = binop(I);
        } else if (isa<SelectInst>(I)) {
          s = mk('a', Val::of(I), true, "select", {Val::of(I->getOperand(0)), Val::of(I->getOperand(1)), Val::of(I->getOperand(2))},
                 {origin(I, 0), origin(I, 1), origin(I, 2)});
        } else if (isCast(I)) {
          auto us = recUsers(I);
          bool hidden = std::all_of(us.begin(), us.end(), [](const Instruction *u) { return isa<GetElementPtrInst>(u); });
          s = mk('a', Val::of(I), true, hidden ? "skip" : "cast", {Val::of(I->getOperand(0))}, {origin(I, 0)});
          s->hidden = hidden;
        } else if (isa<ICmpInst>(I)) {
          if (!recUsers(I).empty())
            s = mk('a', Val::of(I), true, "cmp", {Val::of(I->getOperand(0)), Val::of(I->getOperand(1))}, {origin(I, 0), origin(I, 1)});
        } else if (auto *L = dyn_cast<LoadInst>(I)) {
          s = mk('a', Val::of(I), true, "load", {mem(L->getPointerOperand())}, {""});
        } else if (auto *S = dyn_cast<StoreInst>(I)) {
          s = mk('a', mem(S->getPointerOperand()), true, "store", {Val::of(S->getValueOperand())}, {""});
        } else if (auto *C = dyn_cast<CallInst>(I)) {
          Function *fn = C->getCalledFunction();
          StringRef n = fn ? fn->getName() : "?";
          if (!startsWith(n, "llvm.dbg.") && !startsWith(n, "llvm.lifetime.")) s = mk('k', Val::of(I), !I->getType()->isVoidTy(), "call", {}, {});
        } else if (auto *Br = dyn_cast<BranchInst>(I)) {
          if (Br->isConditional()) s = cond(b, Br);
        } else if (auto *Rt = dyn_cast<ReturnInst>(I)) {
          if (Rt->getReturnValue()) {
            auto ri = A.retOrigin.find(b);
            string o = ri == A.retOrigin.end() ? "" : ri->second;   // return v0; → GIMPLE '_t = v0'
            Val v = Val::of(Rt->getReturnValue());
            st.push_back(mk('a', fresh(), true, v.isLit() && o.empty() ? "const" : "copy", {v}, {o}));
            s = mk('r', Val(), false, "ret", {v}, {o});
          }
        }
        if (s) {
          if (s->kind == 'a' && s->lhs.str()) { mine.insert(s->lhs.key()); sdef[s->lhs.key()] = s; }
          st.push_back(s);
        }
      }
      stmts[b] = st;
    }
  }

  vector<Stmt *> visible(BB b) {
    vector<Stmt *> o;
    for (Stmt *s : stmts[b]) if (!s->hidden) o.push_back(s);
    return o;
  }

  // 전달 블록을 건너뛴 CFG (GIMPLE cleanup_tree_cfg 와 같은 모양)
  bool isFwd(BB b) {
    if (b == order[0] || !visible(b).empty() || succ[b].size() != 1) return false;
    for (auto &I : *b) if (isa<PHINode>(I)) return false;
    return true;
  }
  BB eff(BB b) {
    set<BB> seen;
    while (isFwd(b) && !seen.count(b)) { seen.insert(b); b = succ[b][0]; }
    return b;
  }
  void buildCfg() {
    for (BB b : order) for (Stmt *s : stmts[b]) if (s->kind == 'c') { s->t = eff(s->t); s->f = eff(s->f); }
    for (BB b : order) if (!isFwd(b)) nodes.push_back(b);
    for (BB b : nodes) { esucc[b]; for (BB s : succ[b]) esucc[b].push_back(eff(s)); }
    for (BB b : nodes) for (BB s : esucc[b]) epreds[s].push_back(b);
  }

  // b 에서 시작하는 GIMPLE BB: 단일 후속·단일 선행 블록을 이어 붙인다 (원래 합류점은 경계로 남김)
  vector<Stmt *> bbContent(BB b) {
    vector<Stmt *> out = visible(b);
    set<BB> seen = {b};
    while (esucc[b].size() == 1 && epreds[esucc[b][0]].size() == 1 && !join.count(esucc[b][0]) &&
           !seen.count(esucc[b][0]) && esucc[b][0] != order[0]) {
      b = esucc[b][0];
      seen.insert(b);
      auto v = visible(b);
      out.insert(out.end(), v.begin(), v.end());
    }
    return out;
  }

  // back-edge 마다 natural loop (checker.natural_loops 와 같다: 머리가 같아도 따로 센다)
  vector<std::pair<BB, set<BB>>> naturalLoops() {
    set<BB> visited, stack;
    vector<std::pair<BB, BB>> back;
    std::function<void(BB)> dfs = [&](BB b) {
      visited.insert(b);
      stack.insert(b);
      for (BB s : esucc[b]) {
        if (stack.count(s)) back.push_back({b, s});
        else if (!visited.count(s)) dfs(s);
      }
      stack.erase(b);
    };
    dfs(nodes[0]);
    vector<std::pair<BB, set<BB>>> loops;
    for (auto &e : back) {
      set<BB> body = {e.second};
      vector<BB> work = {e.first};
      while (!work.empty()) {
        BB n = work.back(); work.pop_back();
        if (body.insert(n).second) for (BB p : epreds[n]) work.push_back(p);
      }
      loops.push_back({e.second, body});
    }
    return loops;
  }
};

struct Reject { string why; };

// EFlowGenerator.generate 의 거부 조건을 같은 순서로 검사. 결과: 첫 거부 범주 또는 "".
struct Generator {
  Fn &f;
  BB header = nullptr;
  set<BB> loop, post;
  map<string, i64> folded;
  vector<string> foldedOrder;
  set<string> retBases, assigned;
  vector<std::pair<string, i64>> initVals, tc;                 // 삽입 순서 유지 (Python dict)
  set<Stmt *> nonfinal;
  bool hasMac = false;
  explicit Generator(Fn &f) : f(f) {}

  static optional<i64> lookup(const vector<std::pair<string, i64>> &d, const string &k) {
    for (auto &kv : d) if (kv.first == k) return kv.second;
    return std::nullopt;
  }

  string run() {
    try {
      regions();
      features();
      if (!hasMac) { loopDependencies(); streams(); }
      returnValue();
      if (!hasMac) genericAssign();
    } catch (Reject &r) { return r.why; }
    return "";
  }

  // _is_noncompute_cond: 조건 블록의 후속 BB 에 카운터 갱신 외 산술 대입이 없다
  bool noncompute(BB b, Stmt *c) {
    set<string> names = {f.opname(c, 0), f.opname(c, 1), f.obase(c, 0), f.obase(c, 1)};
    names.erase(""); names.erase("0"); names.erase("unknown");
    for (BB s : f.esucc[b]) {
      auto st = f.bbContent(s);
      bool hasCall = std::any_of(st.begin(), st.end(), [](Stmt *x) { return x->kind == 'k'; });
      for (Stmt *x : st) {
        if (x->kind != 'a' || x->op == "const" || x->op == "cmp" || x->op == "neg" || x->op == "shl" || x->op == "ashr" || x->op == "lshr")
          continue;
        string lb = f.base(x->lhs);
        if (hasCall && lb.empty()) continue;
        if (!lb.empty() && names.count(lb)) {
          bool selfUse = false;
          for (size_t k = 0; k < x->rhs.size(); k++) if (f.obase(x, k) == lb) selfUse = true;
          if (selfUse) continue;
        }
        return false;
      }
    }
    return true;
  }

  void regions() {
    vector<std::pair<BB, set<BB>>> comp;
    for (auto &L : f.naturalLoops()) {
      bool c = false;
      for (BB b : L.second) for (Stmt *s : f.stmts[b]) if (s->kind == 'c' && !noncompute(b, s)) c = true;
      if (c) comp.push_back(L);
    }
    if (comp.size() > 1) throw Reject{"multi_loop"};
    if (!comp.empty()) { header = comp[0].first; loop = comp[0].second; }
    vector<BB> work;
    for (BB b : loop) for (BB s : f.esucc[b]) if (!loop.count(s)) work.push_back(s);
    while (!work.empty()) {
      BB b = work.back(); work.pop_back();
      if (!post.count(b) && !loop.count(b)) { post.insert(b); for (BB s : f.esucc[b]) work.push_back(s); }
    }
    foldPreLoop();
    checkPostLoop();
  }

  static i64 wrap(uint64_t x) { return (i64)(int32_t)(uint32_t)x; }

  // _fold_pre_loop: 진입점부터 실행 순서대로 해석해 상수로 접는다 (원래 LLVM 블록 단위)
  void foldPreLoop() {
    map<const Value *, i64> vals;
    auto ev = [&](const Value *t) -> optional<i64> {
      if (!t) return std::nullopt;
      Val v = Val::of(t);
      if (v.isLit()) return v.litv();
      auto it = vals.find(t);
      return it == vals.end() ? optional<i64>() : it->second;
    };
    BB cur = f.order[0], prev = nullptr;
    int steps = 0;
    while (!loop.count(cur)) {
      if (++steps > 100000) throw Reject{"preloop_nonconst"};
      BB nxt = nullptr;
      for (auto &II : *cur) {
        const Instruction *I = &II;
        optional<i64> v;
        if (auto *P = dyn_cast<PHINode>(I)) {
          for (unsigned k = 0; k < P->getNumIncomingValues(); k++)
            if (P->getIncomingBlock(k) == prev) { v = ev(P->getIncomingValue(k)); break; }
        } else if (auto *D = asDbgValue(II)) {
          if (auto x = ev(D->getValue())) {
            if (!folded.count(Fn::var(D))) foldedOrder.push_back(Fn::var(D));
            folded[Fn::var(D)] = *x;
          }
          continue;
        } else if (isa<CallInst>(I) && cast<CallInst>(I)->getCalledFunction() &&
                   (startsWith(cast<CallInst>(I)->getCalledFunction()->getName(), "llvm.lifetime.") ||
                    startsWith(cast<CallInst>(I)->getCalledFunction()->getName(), "llvm.dbg."))) {
          continue;
        } else if (isa<AllocaInst>(I) || isa<GetElementPtrInst>(I)) {
          continue;
        } else if (isArith(I) && !(I->getOpcode() == Instruction::Sub && isZeroInt(I->getOperand(0)) && f.origin(I, 0).empty())) {
          auto a = ev(I->getOperand(0)), b = ev(I->getOperand(1));            // 0 - x 는 GCC NEGATE_EXPR (접지 않음)
          unsigned op = I->getOpcode();
          if (a && b && (op == Instruction::Add || op == Instruction::Sub || op == Instruction::Mul || (*b >= 0 && *b < 32))) {
            uint64_t x = *a, y = *b;
            switch (op) {
            case Instruction::Add: v = wrap(x + y); break;
            case Instruction::Sub: v = wrap(x - y); break;
            case Instruction::Mul: v = wrap(x * y); break;
            case Instruction::Shl: v = wrap(x << y); break;
            default: v = wrap((uint64_t)(*a >> *b)); break;
            }
          }
        } else if (isCast(I)) {
          v = ev(I->getOperand(0));
        } else if (auto *C = dyn_cast<ICmpInst>(I)) {
          auto a = ev(I->getOperand(0)), b = ev(I->getOperand(1));
          if (a && b) {
            if (C->isUnsigned()) v = C->getPredicate() == CmpInst::ICMP_UGT ? (uint64_t)*a > (uint64_t)*b
                                   : C->getPredicate() == CmpInst::ICMP_UGE ? (uint64_t)*a >= (uint64_t)*b
                                   : C->getPredicate() == CmpInst::ICMP_ULT ? (uint64_t)*a < (uint64_t)*b
                                                                            : (uint64_t)*a <= (uint64_t)*b;
            else v = test(cmpSym(C->getPredicate()), *a, *b);
          }
        } else if (isa<SelectInst>(I)) {
          auto c = ev(I->getOperand(0));
          if (c) v = ev(I->getOperand(*c ? 1 : 2));
        } else if (auto *L = dyn_cast<LoadInst>(I)) {
          v = constLoad(f.mem(L->getPointerOperand()), ev);
        } else if (auto *Br = dyn_cast<BranchInst>(I)) {
          optional<i64> c = Br->isConditional() ? ev(Br->getCondition()) : optional<i64>(1);
          if (!c) throw Reject{"preloop_nonconst"};
          nxt = (*c || Br->getNumSuccessors() == 1) ? Br->getSuccessor(0) : Br->getSuccessor(1);
          continue;
        } else if (isa<ReturnInst>(I)) {
          return;
        }
        if (!v) throw Reject{"preloop_nonconst"};                // 메모리 쓰기·호출·접을 수 없는 연산
        vals[I] = *v;
      }
      prev = cur;
      cur = nxt;
      if (!cur) throw Reject{"preloop_nonconst"};
    }
  }

  // const 전역 (초기값 있음) 의 상수 인덱스 읽기 — GCC 가 GIMPLE 만들 때 상수로 접는다
  template <class EV> optional<i64> constLoad(const Val &m, EV &ev) {
    auto *G = f.F.getParent()->getGlobalVariable(m.base, true);
    if (!G || !G->isConstant() || !G->hasInitializer()) return std::nullopt;
    const Constant *init = G->getInitializer();
    if (!m.idx) {
      if (auto *C = dyn_cast<ConstantInt>(init)) return Val::of(C).litv();
      return std::nullopt;
    }
    auto k = ev(m.idx);
    if (isa<ConstantAggregateZero>(init)) return 0;
    if (!init->getType()->isArrayTy() || init->getType()->getArrayElementType()->isArrayTy()) return std::nullopt;
    if (auto *DA = dyn_cast<ConstantDataArray>(init)) if (DA->isString()) return std::nullopt;
    unsigned n = init->getType()->getArrayNumElements();
    if (!k || *k < 0 || *k >= (i64)n) return std::nullopt;
    if (auto *C = dyn_cast_or_null<ConstantInt>(init->getAggregateElement((unsigned)*k))) return Val::of(C).litv();
    return std::nullopt;
  }

  void checkPostLoop() {
    for (BB b : f.order)
      for (Stmt *s : f.stmts[b]) {
        if (s->kind != 'r') continue;
        if (!s->org[0].empty()) retBases.insert(s->org[0]);          // return v0; (mem2reg 가 상수로 바꿈)
        else if (!s->rhs[0].isLit()) {
          Val node = s->rhs[0];
          for (int i = 0; i < 50; i++) {
            string bn = f.base(node);
            if (!bn.empty()) retBases.insert(bn);
            Stmt *d = f.sd(node);
            if (!d || d->rhs.size() != 1 || !(d->op == "copy" || d->op == "cast" || d->op == "skip") || !d->rhs[0].str()) break;
            node = d->rhs[0];
          }
        }
      }
    for (BB b : post)
      for (Stmt *s : f.stmts[b])
        if (s->kind == 'a' && (s->lhs.M || retBases.count(f.base(s->lhs)))) throw Reject{"post_loop_effect"};
  }

  vector<Stmt *> loopAssigns() {
    vector<Stmt *> o;
    for (BB b : f.order) if (loop.count(b)) for (Stmt *s : f.stmts[b]) if (s->kind == 'a' && s->op != "skip") o.push_back(s);
    return o;
  }

  // _analyze_ir: 상수 변수(true_consts), 초기값, MAC(FIR) 경로 여부
  void features() {
    auto la = loopAssigns();
    vector<std::pair<string, i64>> constAssigns;
    set<string> reassigned;
    auto put = [](vector<std::pair<string, i64>> &d, const string &k, i64 v) {
      for (auto &kv : d) if (kv.first == k) { kv.second = v; return; }
      d.push_back({k, v});
    };
    for (Stmt *s : la) {
      string lb = f.base(s->lhs);
      if (s->op == "const" && !lb.empty()) put(constAssigns, lb, s->rhs[0].litv());
      else if (!lb.empty() && !(s->rhs.size() == 1 && f.obase(s, 0) == lb)) reassigned.insert(lb);
    }
    initVals = constAssigns;                                    // dict(const_assigns, **folded), 삽입 순서
    for (auto &k : foldedOrder) put(initVals, k, folded[k]);
    for (auto &kv : initVals) if (!reassigned.count(kv.first)) tc.push_back(kv);
    set<string> addUsed;
    for (Stmt *s : la) if (s->op == "add" || s->op == "sub") { addUsed.insert(f.opname(s, 0)); addUsed.insert(f.opname(s, 1)); }
    for (BB b : loop) for (Stmt *s : f.stmts[b]) if (s->kind == 'c') { addUsed.insert(f.opname(s, 0)); addUsed.insert(f.opname(s, 1)); }
    vector<std::pair<string, i64>> coeff;
    vector<Stmt *> mults;
    for (Stmt *s : la) if (s->op == "mul") mults.push_back(s);
    for (Stmt *s : mults)
      for (int k : {1, 0}) {
        string nm = f.opname(s, k);
        auto c = f.cnst(s->rhs[k]);
        if (auto t = lookup(tc, nm)) { put(coeff, nm, *t); break; }
        if (s->rhs[k].isLit()) {
          string key = "imm=" + std::to_string(*c);
          for (auto &kv : tc) if (kv.second == *c && !lookup(coeff, kv.first)) { key = kv.first; break; }
          put(coeff, key, *c);
          break;
        }
      }
    vector<std::pair<string, i64>> c2;
    for (auto &kv : coeff) if (!addUsed.count(kv.first)) c2.push_back(kv);
    for (auto &kv : tc) if (!addUsed.count(kv.first)) put(c2, kv.first, kv.second);
    bool taps = false, outs = false, ins = false;
    for (Stmt *s : mults) if (lookup(c2, f.opname(s, 0)) || lookup(c2, f.opname(s, 1))) taps = true;
    for (Stmt *s : la) if (s->lhs.M && s->lhs.idx) outs = true;
    for (Stmt *s : la) if (s->op == "load" && s->rhs[0].idx) ins = true;
    hasMac = taps && outs && ins;
    // 한 반복에 여러 번 대입되는 변수: 마지막 정의(헤더 PHI 의 latch 인자 / 마지막 대입)만 코어 값
    map<string, Stmt *> fin;
    for (Stmt *s : la) { string lb = f.base(s->lhs); if (!lb.empty()) fin[lb] = s; }
    if (header)
      for (auto &I : *header)
        if (auto *P = dyn_cast<PHINode>(&I)) {
          string pb = f.base(Val::of(P));
          if (pb.empty()) continue;
          const Value *v = nullptr;
          for (unsigned k = 0; k < P->getNumIncomingValues(); k++)
            if (inLoop(P->getIncomingBlock(k))) { v = P->getIncomingValue(k); break; }
          Stmt *d = v ? f.sd(Val::of(v)) : nullptr;
          auto it = fin.find(pb);
          fin[pb] = d ? d : (it == fin.end() ? nullptr : it->second);
        }
    for (Stmt *s : la) {
      string lb = f.base(s->lhs);
      if (lb.empty()) continue;
      auto it = fin.find(lb);
      Stmt *fs = it == fin.end() ? nullptr : it->second;
      if (fs != s && !(s->op == "copy" && fs == f.sd(s->rhs[0]))) nonfinal.insert(s);
    }
    for (auto &kv : fin) assigned.insert(kv.first);
  }

  bool inLoop(BB raw) {                                         // 원래 LLVM 블록이 루프 안인가 (전달 블록은 선행으로)
    if (loop.count(raw)) return true;
    if (std::find(f.nodes.begin(), f.nodes.end(), raw) != f.nodes.end()) return false;
    for (BB p : f.preds[raw]) if (!loop.count(p)) return false;
    return true;
  }

  Stmt *valueDef(Val v, int d = 0) {                            // 이번 반복에 계산된 산술 결과면 그 정의문
    while (v.str() && d < 30) {
      Stmt *s = f.sd(v);
      auto *I = f.inst(v);
      if (!s || !I || !loop.count(I->getParent()) || s->op == "load") return nullptr;
      if (s->op == "copy" || s->op == "cast" || s->op == "skip" || s->op == "const") { v = s->rhs[0]; d++; continue; }
      return s;
    }
    return nullptr;
  }

  optional<vector<string>> sumLeaves(const Val &v, const string &nm, int d = 0) {
    Stmt *s = valueDef(v);
    if (!s) return vector<string>{nm};
    if (d > 30 || s->rhs.size() != 2 || s->op != "add") return std::nullopt;
    vector<string> out;
    for (int k : {0, 1}) {
      auto sub = sumLeaves(s->rhs[k], f.opname(s, k), d + 1);
      if (!sub) return std::nullopt;
      out.insert(out.end(), sub->begin(), sub->end());
    }
    return out;
  }
  bool leavesOk(const optional<vector<string>> &l) {
    if (!l) return false;
    if (set<string>(l->begin(), l->end()).size() != l->size()) throw Reject{"dup_source"};
    return true;
  }

  // _check_loop_dependencies
  void loopDependencies() {
    for (BB b : f.order)
      for (Stmt *s : f.stmts[b])
        if (s->kind == 'c' && loop.count(b) && !noncompute(b, s)) loopCond(b, s);
    for (Stmt *s : loopAssigns()) {
      if (nonfinal.count(s) || (!s->lhs.M && f.base(s->lhs).empty())) continue;
      if (s->op == "const") throw Reject{"const_assign_in_loop"};
      if (s->rhs.size() == 2 && s->op == "add") {
        auto l0 = sumLeaves(s->rhs[0], f.opname(s, 0)), l1 = sumLeaves(s->rhs[1], f.opname(s, 1));
        if (!l0 || !l1) throw Reject{"same_iter_value"};
        vector<string> all = *l0;
        all.insert(all.end(), l1->begin(), l1->end());
        if (!leavesOk(all)) throw Reject{"same_iter_value"};
        continue;
      }
      if (s->rhs.size() == 1 && s->rhs[0].str()) {
        Stmt *d = valueDef(s->rhs[0]);
        if (d) {
          bool ok;
          if (d->op == "add") ok = leavesOk(sumLeaves(s->rhs[0], f.opname(s, 0)));
          else if (d->op == "sub" && d->rhs.size() == 2)
            ok = !valueDef(d->rhs[0]) && !valueDef(d->rhs[1]) && leavesOk(vector<string>{f.opname(d, 0), f.opname(d, 1)});
          else ok = false;
          if (!ok) throw Reject{"same_iter_value"};
          continue;
        }
      }
      for (auto &o : s->rhs) if (o.str() && valueDef(o)) throw Reject{"same_iter_value"};
    }
  }

  // _check_loop_cond
  void loopCond(BB b, Stmt *s) {
    bool exitT = !loop.count(s->t), exitF = !loop.count(s->f);
    if (!exitT && !exitF) throw Reject{"loop_if_no_exit"};
    if (exitT && exitF) throw Reject{"loop_if_both_exit"};
    Val lhs = s->rhs[0], rhs = s->rhs[1];
    if (!f.cnst(rhs) || !s->org[1].empty()) {
      string nm = f.opname(s, 1);
      if (valueDef(rhs) || assigned.count(nm)) throw Reject{"bound_changes"};
      for (Stmt *x : loopAssigns())
        if (x->lhs.str()) for (size_t k = 0; k < x->rhs.size(); k++) if (f.opname(x, k) == nm) throw Reject{"bound_in_arith"};
    }
    if (!leavesOk(sumLeaves(lhs, f.opname(s, 0)))) throw Reject{"cond_not_one_cycle"};
    auto *phi = dyn_cast_or_null<PHINode>(f.inst(lhs));
    vector<const Value *> latch;
    if (phi && phi->getParent() == b)
      for (unsigned k = 0; k < phi->getNumIncomingValues(); k++)
        if (inLoop(phi->getIncomingBlock(k))) latch.push_back(phi->getIncomingValue(k));
    if (b == header && !f.base(lhs).empty() && !latch.empty() && !Val::of(latch[0]).isLit()) {
      auto fi = folded.find(f.base(lhs));
      optional<i64> bound = f.cnst(rhs);
      if (!bound) { auto bi = folded.find(f.opname(s, 1)); if (bi != folded.end()) bound = bi->second; }
      if (fi == folded.end() || !bound) throw Reject{"first_test_unknown"};
      if (test(s->op, fi->second, *bound) == exitT) throw Reject{"zero_trip_loop"};
      return;
    }
    set<BB> seen;
    vector<BB> work;
    for (BB x : f.esucc[b]) if (loop.count(x)) work.push_back(x);
    while (!work.empty()) {
      BB n = work.back(); work.pop_back();
      if (seen.count(n) || n == header) continue;
      seen.insert(n);
      for (Stmt *st : f.stmts[n])
        if (st->kind == 'a' && ((st->lhs.M && st->lhs.idx) || retBases.count(f.base(st->lhs)))) throw Reject{"observable_after_exit"};
      for (BB x : f.esucc[n]) if (loop.count(x)) work.push_back(x);
    }
  }

  // _plan_generic_streams
  void streams() {
    set<string> counters;
    for (Stmt *s : loopAssigns()) {
      string lb = f.base(s->lhs);
      if (s->op != "add" || lb.empty() || s->rhs.size() != 2) continue;
      for (int k : {0, 1}) { auto c = f.cnst(s->rhs[1 - k]); if (c && *c == 1 && f.obase(s, k) == lb) counters.insert(lb); }
    }
    set<string> reads, writes;
    for (BB b : f.order) {
      if (!loop.count(b)) continue;
      bool call = false;
      for (Stmt *s : f.stmts[b]) if (s->kind == 'k') call = true;
      if (call) continue;
      for (Stmt *s : f.stmts[b]) {
        if (s->kind != 'a') continue;
        vector<std::pair<Val, bool>> nodes = {{s->lhs, true}};
        for (auto &o : s->rhs) nodes.push_back({o, false});
        for (auto &nw : nodes) {
          if (!nw.first.M || !nw.first.idx) continue;
          string idx = f.clean(Val::of(nw.first.idx));
          if (!counters.count(idx)) throw Reject{"index_not_counter"};
          auto iv = lookup(initVals, idx);
          if (iv && *iv != 0) throw Reject{"counter_not_zero"};
          (nw.second ? writes : reads).insert(nw.first.base);
        }
      }
    }
    for (auto &r : reads) if (writes.count(r)) throw Reject{"inplace_array"};
  }

  // _augment_regs_from_gimple 의 add_mode_vars
  set<string> regNames() {
    set<string> out;
    for (Stmt *s : loopAssigns()) {
      out.insert(f.clean(s->lhs));
      if (s->rhs.size() == 1 || s->op == "add" || s->op == "sub") for (size_t k = 0; k < s->rhs.size(); k++) out.insert(f.opname(s, k));
    }
    for (BB b : loop) for (Stmt *s : f.stmts[b]) if (s->kind == 'c' && !noncompute(b, s)) { out.insert(f.opname(s, 0)); out.insert(f.opname(s, 1)); }
    set<string> r;
    for (auto &n : out) if (n.compare(0, 4, "ssa_") != 0 && !isDigits(n)) r.insert(n);
    return r;
  }

  // _locate_return_value
  void returnValue() {
    set<string> regs = regNames(), found;
    for (BB b : f.order)
      for (Stmt *s : f.stmts[b]) {
        if (s->kind != 'r') continue;
        Val v = s->rhs[0];
        string nm = f.clean(v);
        auto c = f.cnst(v);
        if (c || isDigits(nm)) found.insert(c ? "c" + std::to_string(*c) : "cNone");
        else if (regs.count(nm) || lookup(tc, nm)) found.insert(nm);
        else throw Reject{"ret_not_in_core"};
      }
    if (found.size() > 1) throw Reject{"multi_return"};
  }

  // _pass_generic_assign: 비합산 연산(*, <<, >>)은 자기 코어를 상수 피연산자로 갱신해야 한다
  void genericAssign() {
    set<string> regs = regNames();
    for (Stmt *s : loopAssigns()) {
      string lhs = f.clean(s->lhs);
      if (!regs.count(lhs) || s->op == "const" || nonfinal.count(s)) continue;
      string op = s->op, a, b;
      if (s->rhs.size() == 2) { a = f.opname(s, 0); b = f.opname(s, 1); }
      else if (s->rhs.size() == 1 && s->rhs[0].str()) {
        Stmt *d = valueDef(s->rhs[0]);
        if (d && d->rhs.size() == 2) { op = d->op; a = f.opname(d, 0); b = f.opname(d, 1); }
      }
      if (op == "mul" || op == "shl" || op == "ashr" || op == "lshr")
        if (a != lhs || !(isDigits(b) || lookup(tc, b))) throw Reject{"nonsum_not_self"};
    }
  }
};

// ============================================================================ 구동
static string jstr(const string &s) {
  string o = "\"";
  for (unsigned char c : s) {
    if (c == '"' || c == '\\') { o += '\\'; o += c; }
    else if (c < 0x20) { char b[8]; snprintf(b, sizeof b, "\\u%04x", c); o += b; }
    else o += c;
  }
  return o + "\"";
}
template <class C> static string jlist(const C &c) {
  string o = "[";
  for (auto &x : c) o += (o.size() > 1 ? ", " : "") + jstr(x);
  return o + "]";
}

int main(int argc, char **argv) {
  if (argc < 2) { fprintf(stderr, "usage: %s src.c [clang args...]\n", argv[0]); return 2; }
  string src = argv[1];
  vector<string> extra(argv + 2, argv + argc);
  auto t0 = std::chrono::steady_clock::now();
  LLVMContext Ctx;
  string err;
  auto M = emit(src, extra, Ctx, err);
  auto t1 = std::chrono::steady_clock::now();
  auto ms = [](auto a, auto b) { return std::chrono::duration<double, std::milli>(b - a).count(); };
  if (!M) {
    printf("{\"targets\": [], \"functions\": {}, \"file_aux\": [], \"error\": %s, \"_ms\": {\"frontend\": %.2f, \"analysis\": 0}}\n",
           jstr(err).c_str(), ms(t0, t1));
    return 0;
  }
  if (const char *dump = getenv("LLVM_V1_DUMP")) {               // 검증용: 프로세스 안 IR 을 텍스트로
    std::error_code ec;
    raw_fd_ostream os(dump, ec);
    M->print(os, nullptr);
  }
  vector<string> fileAux = precheck(src);
  vector<Function *> targets;
  if (Function *mainF = M->getFunction("main"))
    if (!mainF->isDeclaration())
      for (auto &I : instructions(*mainF))
        if (Function *c = directCallee(I))
          if (!c->isDeclaration() && !MAIN_IGNORED.count(c->getName().str()) &&
              std::find(targets.begin(), targets.end(), c) == targets.end())
            targets.push_back(c);
  map<Function *, FuncResult> res;
  vector<Function *> needGen;
  for (Function *t : targets) {
    FuncResult &R = res[t];
    FunctionCheck(*t, R).run();
    for (auto &c : callGraphChecks(t)) R.ir.insert(c);
    if (R.ir.empty()) needGen.push_back(t);
  }
  // 생성 단계: -O0 정보 기록 → 프로세스 안 mem2reg (PromotePass) → SSA 에서 GIMPLE 흉내
  map<Function *, AllocaFacts> facts;
  for (Function *t : needGen) facts[t] = collectFacts(*t);
  if (!needGen.empty()) {
    PassBuilder PB;
    LoopAnalysisManager LAM; FunctionAnalysisManager FAM; CGSCCAnalysisManager CGAM; ModuleAnalysisManager MAM;
    PB.registerModuleAnalyses(MAM); PB.registerCGSCCAnalyses(CGAM); PB.registerFunctionAnalyses(FAM); PB.registerLoopAnalyses(LAM);
    PB.crossRegisterProxies(LAM, FAM, CGAM, MAM);
    FunctionPassManager FPM;
    FPM.addPass(PromotePass());
    for (Function *t : needGen) FPM.run(*t, FAM);
  }
  for (Function *t : needGen) {
    Fn fn(*t, facts[t]);
    Generator g(fn);
    string r = g.run();
    if (!r.empty()) res[t].structural.push_back(r);
  }
  auto t2 = std::chrono::steady_clock::now();
  string o = "{\"targets\": [";
  for (size_t i = 0; i < targets.size(); i++) o += (i ? ", " : "") + jstr(targets[i]->getName().str());
  o += "], \"functions\": {";
  for (size_t i = 0; i < targets.size(); i++) {
    FuncResult &R = res[targets[i]];
    set<string> aux;
    for (auto &a : R.aux) if (!R.ir.count(a)) aux.insert(a);
    o += (i ? ", " : "") + jstr(targets[i]->getName().str()) + ": {\"ir\": " + jlist(R.ir) + ", \"aux\": " + jlist(aux) +
         ", \"structural\": " + jlist(R.ir.empty() ? R.structural : vector<string>{}) + ", \"notes\": " + jlist(R.notes) + "}";
  }
  char tail[256];
  snprintf(tail, sizeof tail, "}, \"file_aux\": %s, \"error\": null, \"_ms\": {\"frontend\": %.2f, \"analysis\": %.2f}}\n",
           jlist(fileAux).c_str(), ms(t0, t1), ms(t1, t2));
  o += tail;
  fputs(o.c_str(), stdout);
  return 0;
}
