#!/bin/bash
# EOPPP eFLOW Compiler 실행 스크립트
# 위치: EOPPP/run.sh
# 사용법: ./run.sh [소스파일]
#   예: ./run.sh eoppp_test.c
#       ./run.sh eoppp_test2.c

set -u
CALLER_DIR=$PWD
ROOT=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
cd -- "$ROOT" || exit 1
export PYTHONIOENCODING=utf-8
export PYTHONPATH="${PYTHONPATH:+$PYTHONPATH:}$ROOT/gcc_eoppp"
OUT=${EOPPP_OUT_DIR:-$ROOT/eflow_out}
export EOPPP_OUT_DIR="$OUT"

# 소스 파일: 인자가 없으면 기본값
SRC=${1:-eoppp_test.c}
case "$SRC" in
    /*) SRC_PATH="$SRC" ;;
    *)
        if [ -f "$CALLER_DIR/$SRC" ]; then
            SRC_PATH="$CALLER_DIR/$SRC"
        else
            SRC_PATH="$ROOT/gcc_eoppp/$SRC"
        fi
        ;;
esac

mkdir -p -- "$OUT" || exit 1
rm -f -- "$OUT/total_program_z.mif" "$OUT/total_program_y.mif" "$OUT/symbols.json"

if [ ! -f "$SRC_PATH" ]; then
    echo "[Error] ${SRC_PATH} not found"
    exit 1
fi

echo "=== EOPPP eFLOW Compiler ==="
echo "Source: ${SRC}"
echo ""

# GCC 실행 (stderr는 에러 로그로)
gcc -fplugin=./gcc-python-plugin/python.so \
    -fplugin-arg-python-script=./main.py \
    -O0 \
    "${SRC_PATH}" -c -o /dev/null 2>"$OUT/error.log"
GCC_STATUS=$?

# 결과 확인
if [ "$GCC_STATUS" -eq 0 ] && [ -s "$OUT/total_program_z.mif" ] && [ -s "$OUT/total_program_y.mif" ]; then
    echo "[Success] MIF files generated"
    echo ""
    echo "Output:"
    echo "  $OUT/total_program_z.mif"
    echo "  $OUT/total_program_y.mif"
    echo ""
    echo "Log files:"
    echo "  $OUT/gimple_ir.log"
    echo "  $OUT/checker.log"
    echo "  $OUT/generator.log"
    echo "  $OUT/metrics.log (v1), $OUT/v2.log (v2)"
else
    echo "[Error] MIF generation failed."
    echo ""
    echo "Check error log:"
    echo "  $OUT/error.log"
    echo ""
    # 에러 내용 표시
    if [ -s "$OUT/error.log" ]; then
        tail -20 "$OUT/error.log"
    fi
    if [ -s "$OUT/checker.log" ]; then
        tail -20 "$OUT/checker.log"
    fi
    rm -f -- "$OUT/total_program_z.mif" "$OUT/total_program_y.mif" "$OUT/symbols.json"
    exit 1
fi
