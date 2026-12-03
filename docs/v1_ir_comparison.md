# v1.0 프런트엔드 IR 비교: GCC GIMPLE vs LLVM IR vs Clang AST (2026-12-03 2차 개정)

질문: **v1.0 의 수용 판정(소스 텍스트 사전 검사 + 체커 7개 모듈 + 생성 단계 조건)을 GIMPLE 이 아닌 IR 로 재현하려면
무엇이 얼마나 드는가.** 2026-12-02 초판은 Codex·Claude 독립 리뷰에서 "시험 집합에서만 맞는 100%", "측정하지 않은 결론",
"LLVM 은 SSA 를 쓰지 않았음"을 지적받았다. 1차 개정판은 그 지적을 반영해 다시 측정했다. 2차 리뷰(Codex·Claude, `/tmp/review2-*/report.md`)는 소형 반례로
"SSA IR 이 일반화된다"와 "판정 변화 0"을 깨뜨렸다. 이 2차 개정판은 그 반례를 회귀 집합(`evaluation/counterexamples/`)에 넣고 주장을 좁혔다.

## ⚠ 평가 기준 재정의 (2026-12-03, 사용자 지적)

목적은 **C → EOPPP 전용 MIF** 이다. 고정된 것은 출력 쪽뿐이다.
- eFLOW MIF 형식
- Z/Y 코드 생성 방식: `eoppp_zcode.py`. v1 과 2.0 이 같은 파일이다.

그 위의 단계는 IR 에 따라 달라도 된다. 어떤 C 를 받을지, 어떻게 분석·배치할지가 여기에 해당한다.
- 따라서 이 문서 3~4절의 **"다른 IR 이 v1 의 수용·거부 판정을 재현하는가"는 IR 선택의 기준이 아니다.**
  - 이식 비용 중 GCC `-O0` 흉내 코드는 그 잘못된 기준 때문에 생긴 비용이다.
  - 반례의 "v1 과 다름"은 만들어진 MIF 가 틀렸을 때만 오류다.
- **바른 기준**: 프런트엔드만 바꾸고 고정 백엔드로 MIF 를 만든 뒤 네 가지를 잰다.
  1. 정확성: MIF 실행 결과가 C 네이티브 실행과 같은가
  2. 수용 범위: 올바른 MIF 를 만든 프로그램 수
  3. 자원: 행·사이클·코어
  4. 구현·의존성 비용
- 이 기준으로 2.0 경로(2.0 IR → 고정 백엔드, MIF 시뮬레이터와 네이티브 대조)에서 측정했다
  (`/home/EOPPP-claude-2.0` 의 `docs/frontend_ir_comparison.md` 12-03 절).
  - IR 단계 패스와 정책 2개를 넣으면 GCC·LLVM·AST 가 RTPG 10,000개에서 수락이 같아지고, 행 차이는 0.2% 이내, 네이티브 불일치는 0이다.
  - **2.0 에서는 프런트엔드가 결과를 정하지 않는다.**
- v1은 `symbols.json`과 별도 v1 시뮬레이터를 이용해 네이티브 C 실행과 대조할 수 있다. MAC과 SUM_NEG에 하드웨어에서 확인할 가정이 남아 있다. 재현 방법과 결과는 [v1 MIF 차등 검증](v1_mif_oracle.md)에 정리했다.
- 이 문서에서 여전히 유효한 것:
  - 2절의 v1 결함 수정과 결함 목록
  - "v1 수용 범위가 GCC 정규화에 묶여 있다"는 발견 (5절). 논문에서 수용 규칙을 의미 수준으로 서술해야 하는 근거다.
  - 차분·검증·반례 집합. 바른 기준의 입력으로 다시 쓸 수 있다.

## 0. 기준 정의

- **v1 = prechecker.py + checker.py + generator.py**, 진입점 `main.py` (gcc 플러그인, SSA 직후).
  기존 평가 스크립트만 prechecker 를 호출하던 불일치를 없애려고 `main.py` 도 prechecker 를 호출하게 고쳤다 (판정 변화 0).
- 비교 대상 판정기 (모두 `gcc_eoppp/v1ir/`, 결과 형식은 `spec.py`):

| IR | Python 판 (텍스트/JSON 입력) | C++ 판 (네이티브 API) |
|---|---|---|
| GCC GIMPLE | `gimple_probe.py` = v1 코드 그대로 실행 | — (v1 자체가 플러그인 객체 API) |
| LLVM IR | `llvm_check.py` + `llvm_gen.py` (clang-14 `-O0 -g` + `opt -passes=mem2reg`) | `native/llvm_v1.cpp` (프로세스 내 clang 코드 생성 + PromotePass, LoopInfo, DominatorTree, DI 메타데이터) |
| Clang AST | `ast_check.py` + `ast_cfg.py` + `ast_gen.py` (`-ast-dump=json`) | `native/ast_v1.cpp` (LibTooling, `clang::CFG`, `EvaluateAsInt`, QualType) |

## 1. 평가 집합과 기준선

| 집합 | 수 | 참조 | 상수 'reject' 판정기 |
|---|---|---|---|
| 경계 | 39 | manifest | 21/39 |
| RTPG | 10,000 | manifest_v1 (태그 + 정규식 2개) | 7,410/10,000 |
| Csmith | 10,100 | 전부 reject | **10,100/10,100** |
| **차분 (diff_suite)** | 4,130 | 실제 v1 판정 | 2,181/4,130 |
| **검증 (holdout_suite)** | 3,541 | 실제 v1 판정 | 1,472/3,541 |
| **반례 (counterexamples)** | 58 | 실제 v1 판정 | 38/58 |

- 리뷰 지적: Csmith 는 상수 판정기도 만점이고, RTPG 라벨은 태그와 생성기 규칙과 같은 커밋의 정규식으로 정해져 IR 간 차이를 거의 가르지 못한다.
- 그래서 **차분 집합**(`evaluation/mutate_suite.py`)을 추가했다. 수용 프로그램 143개(커널 5 + 경계 PASS 18 + 루프 있는 RTPG PASS 120)에
  변형 29종을 하나씩 가했다. 예: 지역 배열, `return s+1`, `A[i+1]`, unsigned, `do{}while(0)`, `if(0){switch}`, 포인터 매개변수, 호출되지 않는 goto, break/continue, const 표.
- **검증 집합**(`evaluation/make_holdout.py`)은 이식 작업 내내 숨겨 두었다. 다른 RTPG 시드 120개에 **처음 보는 변형 17종**과 기존 변형 10종을 가했다.
- 주 지표는 정확도가 아니라 **실제 v1 과 판정이 다른 수**다.
- 검증 집합의 한계 (2차 리뷰): 시드 143개 중 23개(커널 5 + 경계 18)가 차분 집합과 겹치고, 기존 변형 10종이 섞여 있다.
  "처음 보는 변형"도 대부분 지역 스칼라 문장 하나를 넣는 형태라, 루프 안 배열 식·루프 머리·상수 접기는 다루지 않는다.
  한 변형은 거의 모든 시드에서 같은 판정을 내므로 독립 표본 수는 파일 수가 아니라 **변형 종류 수**(17종)에 가깝다.
- **반례 집합**은 두 리뷰어가 직접 만든 소형 프로그램 58개다. 예: 루프 안 전역 읽기, `i-i`, `sizeof(A)`, `i<10u`, `for(;;)`,
  `static const` 지역 변수, 이름만 다른 지역 배열, volatile, `#line`.

## 2. v1 결함 수정 (기존 집합에서 판정·MIF 변화 0)

리뷰와 이식 과정에서 확인한 v1 결함이다. `evaluation/v1_regress.py` 로 기존 집합 24,272개(경계·RTPG·Csmith·벤치·차분)와
검증 집합 3,541개의 판정·사유·MIF 해시를 수정 전후 비교했다. **이 집합들에서** 판정이 바뀐 파일 0개, PASS 의 Z/Y MIF 바이트 변화 0개.
(사유는 11,081개, 단계는 479개 바뀌었다 — 결함 1~5 의 의도된 효과.)

집합 밖에서는 판정이 바뀌는 경우가 있다 (2차 리뷰). 정책 변경으로 명시한다:
- `main.py` 직접 실행에도 prechecker 를 붙였다 → 쓰이지 않는 함수 안 goto, 선언 128개 이상이 이제 직접 실행에서도 거부된다
  (평가 경로는 원래부터 거부). 입력 경로는 `#line` 에 속지 않도록 cc1 명령줄에서 찾는다.
- `check_locals` 는 **문장에서 참조되는** 지역 변수만 본다 (1차 개정판은 미사용 선언까지 거부해 정책을 넓혔다 → 되돌림).
- `is_global_decl` 수정으로, 예전에 "전역 쓰기" 오판정으로만 거부되던 프로그램 일부가 다른 사유로 거부되거나 통과로 바뀔 수 있다.
  예: 루프 안 volatile 지역 변수 쓰기는 v1 생성기가 받아들인다. volatile 정책은 v1 에 없으므로 따로 정해야 한다.
- 지원 범위는 1차원 직접 접근이다. 다차원 `a[0][0]` 의 고정 인덱스 쓰기는 체커가 아니라 생성기가 거부한다.

| # | 결함 | 원인 | 수정 |
|---|---|---|---|
| 1 | union 변수를 검출하지 못함 | `TypeChecker` 가 `RecordType` 만 봄. 필드 대입 `u.x=3` 은 좌변이 int | `UnionType` 추가, 선언된 지역 변수 타입 검사(`check_locals`) |
| 2 | 지역 변수를 "전역 쓰기"로 보고 | 플러그인 `VarDecl` 에 `context` 속성이 없어 모든 VarDecl 좌변이 전역이 됨 | `local_decls` 소속과 `static` 으로 판별 (`is_global_decl`) |
| 3 | 스코프 끝 CLOBBER·실수 상수를 미지원 연산으로 보고 | `x ={v} {CLOBBER}` 의 rhs 가 `Constructor` | CLOBBER 제외, `RealCst` 는 타입 위반으로 |
| 4 | 단항 `~` 를 통과시킴 | 피연산자 1개 대입은 exprcode 를 보지 않음 | 단항 허용 목록 |
| 5 | 전역 배열 상수 인덱스 쓰기 검사가 죽은 코드 | `ArrayRef.operand()` 가 없어 예외가 삼켜짐 | `.array/.index` 사용 |
| 6 | 생성기가 CLOBBER 를 "루프 뒤 메모리 쓰기"로 거부 | 위와 같은 산물 | 생성기에서 CLOBBER 제외 |
| 7 | 반복 수 1,000만 상한 (1,500만 회 루프를 1,000만으로 보고) | 단순 반복 계산 | 지수·이분 탐색 (`_first_exit`; 전수·무작위 20만 건 대조 일치). 보고용 지표라 판정·MIF 와 무관. 고정폭 래핑은 모델링하지 않음(미상으로 보고) |
| 8 | `gimple_probe` 가 분류 못한 위반·union 반환형을 판정에서 누락 | 비교 도구 결함 | 모든 위반을 범주로 (`other` 포함) |
| 9 | `VariableChecker`(SSA 버전 ≤126)가 한 번도 실행되지 않음 | 플러그인 함수 객체에 `gimple_ssa` 속성이 없음 | **수정하지 않음** (켜면 정책이 바뀜). 실제 용량 제한은 prechecker 선언 127개와 생성기 할당 실패 |
| 10 | 판정이 **식별자 이름**에 의존 | MAC 배치가 `sorted(output_arrays)[0]` 을 출력 기준으로 씀 → fir8 에 지역 배열 `la` 는 거부, `zz` 는 통과 | **수정하지 않음** (MAC 배치 재설계 필요). 반례 `cl_name_la.c`/`cl_name_zz.c` |
| 11 | `for(;;)` + break 를 루프 이전 코드 비상수로 거부 | 가상 PHI(`.MEM = PHI`)를 루프 이전 문장으로 봄 | **수정하지 않음**. 반례 `cl_forever.c` |
| 12 | prechecker 입력 경로 | `main.py` 가 decl 위치(`#line` 가상 경로)를 열어 정상 입력을 거부 | cc1 명령줄의 실제 입력 |

효과 (RTPG, GIMPLE): union 의 맞는 이유 검출 0% → 100%, 엉뚱한 이유 검출 unsafe_op 3,375건·global_write 3,076건 → 0건.
초판의 "하나만 고치면 union 223개를 잘못 통과시킨다"는 문장은 틀렸다. 생성기가 223개를 모두 거부한다.

## 3. 판정 재현: 이식 전 → 후

**이식 전**에는 LLVM·AST 판정기가 생성 단계 조건을 3개만 구현했다. **이식 후**에는 v1 생성기 조건을 각 IR 에 구현했다.
이식할 때 변형·시드 이름에 맞춘 특례는 금지했다.

| v1 과 판정이 다른 수 | GIMPLE | LLVM 전 → 후 | AST 전 → 후 |
|---|---|---|---|
| 차분 4,130 | 0 | 1,104 → **2** | 1,666 → **0** |
| 검증: 기존 변형·새 시드 1,270 | 0 | 762 → **2** | 1,188 → **0** |
| 검증: **처음 보는 변형** 2,271 | 0 | 973 → **0** | 833 → **139** |
| 경계 / RTPG / Csmith | 0 / 0 / 0 | 0 / 0 / 0 | 0 / 0 / 0 |
| **반례 57** (문법 오류 1개 제외) | 0 | — → **12** | — → **6** |

- LLVM 의 차분·검증 2개는 fir8·fir16 에 지역 배열을 넣은 경우다. 원인은 v1 쪽 결함 #10(배열 **이름**에 따라 MAC 배치가 바뀜)이다.
- AST 의 검증 139개는 모두 `global_read_loop` **한 종류**다. 검증 집합의 독립 표본은 사실상 변형 종류 17개이므로
  "2,271개 중 0 대 139"는 "17종 중 0종 대 1종"으로 읽어야 한다.
- **반례 집합에서는 순서가 뒤집혔다.** LLVM 12개, AST 6개.
  - LLVM 이 v1 과 다른 예: 루프 안 전역 읽기(`s+=g`, `B[i]=G`), `i-i`, `sizeof(A)`, `i<10u`, `static const` 지역 변수, `for(;;)`, `-(-i)`, const 전역 배열.
  - 대부분 v1 이 거부하는 것을 LLVM 판이 통과시킨다.
  - 원인은 mem2reg·LLVM 상수 처리가 GCC `-O0` 정규화와 다른 지점이다. LLVM 판은 이를 하나씩 흉내 냈을 뿐이라, 시험 밖의 정규화 차이는 새 불일치가 된다.
  - 결국 이식판의 일치는 **시험한 형태에 한정**되고, SSA 유무로 일반화를 설명할 근거는 없다.
- **C++ 판은 두 IR 모두 Python 판과 24,269개 전부, 검증 3,541개 전부에서 판정이 같다.**
- RTPG 기능별 '맞는 이유' 검출률 (IR 만 / 보조 정보 포함):
  - 세 IR 모두 float, pointer, struct, union, malloc, switch, nested_loop, double_idx, recursion, unsafe_op 이 100/100.
  - 예외는 셋이다: LLVM enum 0/100 (debug info 필요), GIMPLE·LLVM goto 0/100 (소스 텍스트 필요).
  - 엉뚱한 이유의 검출은 세 IR 모두 0건이다.

## 4. 비용

### 4.1 코드량 (주석·빈 줄·docstring 제외)

| | GIMPLE | LLVM Python | LLVM C++ | AST Python | AST C++ |
|---|---|---|---|---|---|
| 추가 코드 | **0** (v1 자체: checker 322 + prechecker 60 + generator 1,826) | 1,042 | 1,268 | 1,160 | 1,475 |
| (a) IR 접근·파싱·이름 복원 | — | 289 | 169 | 93 | 126 |
| (b) GCC `-O0` 산물 흉내 | — | 164 | 272 | 494 | 363 + 블록 모양 맞춤 182 |
| (c) v1 규칙 (+ prechecker) | — | 537 (+import) | 625 + 78 | 548 (+import) | 709 (prechecker 68 포함) |
| (d) 기타 | — | 52 | 124 | 25 | 95 |

- **네이티브 API 로 바꿔도 코드는 줄지 않았다.** 파싱(a)은 줄었지만 (b)가 늘었다.
  - LLVM: mem2reg 가 지우는 변수 이름·복사문·피연산자 출처를 PromotePass 전에 기록해야 했다.
  - AST: `clang::CFG` 가 직접 만든 제어 흐름 낮추기 약 191줄을 대신했지만, clang CFG 블록을 GIMPLE 블록 모양으로 맞추는 코드가 182줄 들었다.
- API 가 대신해 준 것: 블록·피연산자·상수·호출 대상 객체, 타입 질의, debug 변수 이름(DILocalVariable), LoopInfo(중첩 루프), `clang::CFG`, `isInMainFile`.
- API 로 대신할 수 없었던 것:
  - v1 루프 정의(back-edge 마다 별도 natural loop. LoopInfo 는 머리가 같은 루프를 합친다)
  - SCEV: v1 반복 수 규칙은 구문적 접기라 SCEV 와 답이 다르다
  - GCC fold 규칙(`x+x→x*2`, `x>x→0`, const 전역 배열 원소 접기 등. `EvaluateAsInt` 는 이 중 일부를 못 하고, 지역 const 는 GCC 와 달리 접는다)

### 4.2 시간 (파일당 중앙값, 단독 실행, 측정 경계가 행마다 다름 — 순위 비교용이 아님)

| | 프런트엔드 프로세스 | 판정 분석 |
|---|---|---|
| GIMPLE (gcc + 플러그인, 빈 스크립트) | 28 ms | v1 Python 체커·생성기 (전체 62~80 ms) |
| LLVM Python (clang + opt) | 46 + 33 ms | 1~20 ms |
| LLVM C++ | 45 ms (그중 공유 라이브러리 적재 ~35) | **0.3~2 ms** |
| AST Python (clang JSON) | 43 ms (Csmith 170 ms) | 2~233 ms (JSON 로드) |
| AST C++ | 41 ms | **0.5~2 ms** |

프런트엔드 프로세스 비용은 세 IR 이 같은 수준이다. 초판 표의 GIMPLE 시간이 컸던 것은 GIMPLE 경로만 생성기까지 Python 으로 돌렸기 때문이다.
이 측정으로는 같은 판정의 비용 순위를 정하지 않았다(입력→판정 완료를 같은 경계로, 반복·콜드/웜을 나눠 다시 재야 한다).

## 5. 해석 — 논문에 쓸 수 있는 것과 없는 것

**쓸 수 있다**
1. v1 수용 판정은 세 IR 모두에서 **시험한 형태에 한해** 재현할 수 있었다.
   - 추가 코드: GIMPLE 은 기존 구현 기준 0줄(`gimple_probe` 비교 도구와 플러그인 빌드는 별도)이다.
   - LLVM·AST 이식판은 Python 1,042~1,160줄, C++ 1,268~1,475줄이다. 이 수치는 이 구현들의 관측치다.
2. **v1 의 체커는 C 타입을, 생성기는 SSA 정의-사용과 CFG 를 쓴다.**
   - 관측 범위에서 두 정보를 한 표현으로 주는 것은 GIMPLE 이다.
   - AST 는 CFG 와 정의-사용 관계를 새로 만들어야 했다(간이 CFG 517줄).
   - LLVM 은 이번 실험에서 enum 을 debug info 로, 변수 이름·복사문은 mem2reg 이전 정보 기록으로 복원했다.
3. 네이티브 API 로 바꿔도 코드량은 줄지 않았다. 비용의 큰 몫은 파싱이 아니라 **GCC `-O0` 정규화 흉내**다.
4. **v1 규칙은 GIMPLE 정규화와 얽혀 있어, 다른 IR 로 옮기면 시험 밖에서 쉽게 어긋난다.**
   반례 57개에서 LLVM 판 12개, AST 판 6개가 v1 과 달랐다. 모두 시험 집합에서는 v1 과 일치하던 판이다.

**쓰면 안 된다 / 함께 밝혀야 한다**
1. "GIMPLE 이 측정상 최선", "SSA IR 이 일반화된다"는 쓰면 안 된다.
   - GIMPLE 이 0줄인 것은 v1 규칙이 GIMPLE 위에서 쓰였기 때문이다.
   - 이식판의 일치는 시험한 형태에 한정된다.
2. **v1 의 수용 언어 일부는 C 의미가 아니라 GCC 동작으로 정해져 있다.** 이식할 때 흉내 내야 했거나, 반례로 드러난 GCC 동작은 다음과 같다.
   - 죽은 분기 제거: `if(0)`, `while(0)`, `if(v>v)`
   - `do{}while(0)` 을 루프로 보지 않음
   - 상수 접기와 대수 재작성: const 전역 배열 원소, `x+x→x*2`, `i-i→0`, `-(-i)`, `(i+1)-1` 재결합, `sizeof` 상수 대입, `i<10u` 비교 재작성
   - `static const` 지역 변수가 메모리 읽기로 남음
   - 가상 PHI(`.MEM`)
   - 공유 반환 블록과 블록 경계 모양
   - `_get_op_symbol` 의 부분 문자열 특이 동작
   - (v1 자체) **배열 이름에 따른 MAC 배치**

   이 의존을 논문에서 밝히거나, 수용 규칙을 C 수준으로 다시 서술해야 한다. GCC 버전이 바뀌면 수용 집합이 바뀔 수 있다.
3. 의존성 비용은 양쪽 모두 밝힌다.
   - GCC: 플러그인을 설치된 GCC 와 같은 버전으로 다시 빌드해야 한다(2026-12-02 에 gcc 패치 업그레이드로 실제로 멈췄다).
   - LLVM: 텍스트 판은 clang-14 typed pointer 에 묶여 있다. C++ 판은 LLVM API 버전에 묶여 있다.
4. 논문 대상 v1 은 커밋 하나로 동결해야 한다. Codex 의 `/home/EOPPP` 작업 트리가 같은 파일(generator.py, main.py)을 고치고 있으므로, 병합 후 회귀·차분·검증·반례를 다시 돌린다.

**논문 문구 제안**: "v1 의 체커는 C 타입을, 생성기는 SSA 정의-사용과 CFG 를 사용하며, GCC GIMPLE 은 이를 한 표현으로 제공한다.
같은 판정을 LLVM IR 과 Clang AST 위에 다시 구현한 결과, 시험 집합의 판정은 재현했지만 1,000~1,500줄의 추가 구현이 필요했고,
그중 상당 부분은 GCC `-O0` 정규화(죽은 분기 제거, 상수 접기, 대수 재작성)를 맞추는 코드였다.
리뷰어가 만든 반례에서는 두 재구현 모두 v1 과 어긋났다. 이는 v1 의 수용 규칙이 GCC 정규화에 의존한다는 한계이며,
수용 규칙을 IR 독립적으로 정의하는 것은 향후 과제(2.0 IR)로 남긴다."

## 6. Codex 병행 연구와의 관계

- Codex `cir_v1.py` (ClangIR → GIMPLE 모양 객체 → **수정 없는** v1 체커·생성기, 515줄): 경계 39개와 커널 2개에서 일치했다.
  "어댑터로 v1 백엔드를 다른 프런트엔드에 붙일 수 있다"는 보조 근거다. 이번 이식(1,000줄 이상)보다 작은 것은 부호 있는 정수·단일 루프 부분집합만 다루기 때문이다.
  ClangIR 이 들어 있는 clang 실행 파일은 이 머신에 끝까지 풀려 있지 않아 차분·검증 집합으로는 재측정하지 못했다.
- Codex KernelIR (241개 MIF 동일): 프런트엔드 IR 비교가 아니라 **백엔드 계획 계층의 리팩터링 회귀 시험**이다. IR 선택의 근거로는 쓰지 않는다.
  다만 반복 수 1,000만 상한 결함(표 2의 #7)을 드러냈다.
- Codex 의 Polygeist 출력은 fir16 에서 네이티브와 다른 결과를 냈다. 결론에 포함하지 않는다.

## 7. 재현

```bash
cd evaluation
python3 v1_regress.py snap after.json            # v1 판정·사유·MIF 해시 (diff 로 전후 비교)
python3 mutate_suite.py                          # diff_suite 재생성 (참조는 v1_regress 결과 → v1_reference.csv)
python3 v1ir_compare.py --suite diff|boundary|rtpg|csmith [--irs gimple,llvm,ast] [--json OUT]
python3 run_holdout.py OUT.json [gimple,llvm,ast]
python3 v1ir_compare.py --suite cex                 # 리뷰어 반례 58개 (참조: counterexamples/v1_reference.csv)
bash ../gcc_eoppp/v1ir/native/build_llvm.sh && bash ../gcc_eoppp/v1ir/native/build_ast.sh   # C++ 판 (헤더: llvm-14-dev, libclang-14-dev)
```

2.0 일반 경로에서 LLVM(mem2reg) 프런트엔드가 수락 +17.5%, 행 −13% 를 보인 결과(`claude/ir-frontends` 브랜치)는 부록·향후 과제로 둔다.
