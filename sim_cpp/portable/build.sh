#!/bin/bash
# 编译 Linux 版：Intel oneAPI（icpx）和 GCC（g++）各一份，分别放在 sim_cpp/build-icpx、sim_cpp/build-gcc；
# 再加一份激进浮点优化的对照版（build-<编译器>-fast：-O3 -ffast-math -march=…，icpx 用 -fp-model=fast）。
# 对照版的目标架构：Aurora 上是计算节点的 sapphirerapids（登录节点可能是别的 CPU），其他机器用 native；可用 FAST_ARCH=… 覆盖。
# Aurora 上在登录节点运行即可（只用 CPU，不需要计算节点）：bash sim_cpp/portable/build.sh
set -u
cd "$(dirname "$0")/.."   # sim_cpp/
if command -v module > /dev/null 2>&1; then module load cmake > /dev/null 2>&1 || true; fi
command -v cmake > /dev/null || { echo "找不到 cmake（Aurora 上先 module load cmake）"; exit 1; }
FAST_ARCH=${FAST_ARCH:-native}
case "$(hostname -f 2>/dev/null)" in *aurora*) FAST_ARCH=${FAST_ARCH/native/sapphirerapids} ;; esac
FAST_DONE=0
for cc in icpx g++; do
  command -v "$cc" > /dev/null || { echo "没有 $cc，跳过"; continue; }
  base=gcc; [ "$cc" = icpx ] && base=icpx
  variants="$base"; [ $FAST_DONE = 0 ] && variants="$base $base-fast" && FAST_DONE=1   # 对照版只编第一个可用的编译器
  for name in $variants; do
    fast=OFF; [ "${name%-fast}" != "$name" ] && fast=ON
    echo "== $name: $("$cc" --version | head -1)$( [ $fast = ON ] && echo "  (aggressive FP flags, -march=$FAST_ARCH)")"
    if cmake -S . -B "build-$name" -DCMAKE_BUILD_TYPE=Release -DCMAKE_CXX_COMPILER="$cc" -DSIM_FP_FAST=$fast -DSIM_FP_FAST_ARCH="$FAST_ARCH" > "build-$name.log" 2>&1 &&
       cmake --build "build-$name" -j 16 >> "build-$name.log" 2>&1; then
        echo "   OK: build-$name/sim_cpp, build-$name/omp_overhead"
    else
        echo "   编译失败，最后几行（完整的在 sim_cpp/build-$name.log）："
        tail -20 "build-$name.log"
    fi
  done
done
