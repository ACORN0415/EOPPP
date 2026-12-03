#!/bin/sh
# llvm_v1 빌드 (LLVM/Clang 14 공유 라이브러리, 헤더는 llvm-14-dev/libclang-14-dev 를 푼 경로)
set -e
cd "$(dirname "$0")"
INC=${LLVM_INC:-/tmp/native/root/usr/lib/llvm-14/include}
g++ -std=c++17 -O2 -fno-rtti -Wno-deprecated-declarations -I"$INC" llvm_v1.cpp -o llvm_v1 \
    /usr/lib/llvm-14/lib/libclang-cpp.so.14 /usr/lib/x86_64-linux-gnu/libLLVM-14.so
