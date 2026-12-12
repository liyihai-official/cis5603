#!/bin/bash
# 记录这台机器的硬件和软件环境（写进结果，论文的 Artifact Description 需要）
echo "date:     $(date -Is)"
echo "host:     $(hostname)"
echo "kernel:   $(uname -srm)"
echo "cpu:      $(grep -m1 'model name' /proc/cpuinfo | cut -d: -f2- | sed 's/^ *//')"
echo
echo "== lscpu"; lscpu 2>&1
echo; echo "== numactl -H"; (numactl -H 2>&1 || echo "numactl not available")
echo; echo "== memory"; (free -g 2>&1 || head -3 /proc/meminfo)
echo; echo "== compilers"
for c in icpx g++ clang++; do command -v "$c" > /dev/null && echo "$c: $("$c" --version | head -1)"; done
echo; echo "== OpenMP / scheduler environment"
env | grep -E '^(OMP|KMP|GOMP|PBS_JOBID|PBS_QUEUE|PBS_O_HOST)' | sort
echo; echo "== modules"; (module list 2>&1 || echo "no module command")
echo; echo "== CPU frequency governor"; (cat /sys/devices/system/cpu/cpu1/cpufreq/scaling_governor 2>/dev/null || echo "not readable")
