#!/bin/sh
# ast_v1 (Clang AST 네이티브 판) 빌드. llvm-14-dev / libclang-14-dev 헤더를 /tmp/native/root 에 풀어 둔 상태를 가정.
set -e
cd "$(dirname "$0")"
INC=${LLVM_INC:-/tmp/native/root/usr/lib/llvm-14/include}
g++ -std=c++17 -O2 -fno-rtti -I"$INC" ast_v1.cpp -o ast_v1 \
    /usr/lib/llvm-14/lib/libclang-cpp.so.14 /usr/lib/x86_64-linux-gnu/libLLVM-14.so
