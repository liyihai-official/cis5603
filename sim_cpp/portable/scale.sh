#!/bin/bash
# 扩展性测试：强扩展（固定规模）、弱扩展（每线程 3200 个单位）、最好的串行版（全局顺序 1 线程）、本机上限校准。
#   bash scale.sh <sim_cpp> <omp_overhead> <输出目录> "<线程数列表>" ["<强扩展规模>"，默认 "51200 409600"]
# 线程绑定由调用者通过 OMP_PLACES / OMP_PROC_BIND 设定（Aurora 上见 job_scale.pbs）。
# 可选：HBM=1 时在最大线程数下把 409600 个单位的强扩展再用 HBM 跑一遍（numactl --interleave=2,3，Aurora 的 HBM 节点）。
set -u
BIN=$(realpath "$1"); OO=$(realpath "$2"); OUT=$(mkdir -p "$3" && realpath "$3")
THREADS=${4:-"1 2 4 8 16"}; SIZES=${5:-"51200 409600"}; REPS=${REPS:-3}
CASES="tile_cross tile_hetero tile_mixed tile_sparse"
MAXT=$(echo $THREADS | awk '{print $NF}')
log() { echo "[$(date +%H:%M:%S)] $*" | tee -a "$OUT/scale.log"; }
bench() { "$BIN" bench --fixed --scale --reps "$REPS" "$@" >> "$OUT/scale.log" 2>&1 || log "  (exit $?: see scale.log)"; }

log "binary $BIN"
log "OMP_PLACES=${OMP_PLACES:-<unset>} OMP_PROC_BIND=${OMP_PROC_BIND:-<unset>} threads: $THREADS sizes: $SIZES reps: $REPS"
for c in $CASES; do
    log "strong scaling, colored order: $c"
    bench --colored --only "$c" --sizes $SIZES --threads $THREADS --out-dir "$OUT/strong" --label "strong-$c"
done
log "best serial version: global order, 1 thread"
bench --only $CASES --sizes 3200 $SIZES --threads 1 --out-dir "$OUT/serial" --label serial
for c in $CASES; do
    log "weak scaling (3200 units per thread): $c"
    for T in $THREADS; do
        bench --colored --only "$c" --sizes $((3200 * T)) --threads "$T" --out-dir "$OUT/weak" --label "weak-$c-t$T"
    done
done
if [ "${HBM:-0}" = 1 ] && command -v numactl > /dev/null && numactl -H | grep -q '^node 3 size'; then
    log "HBM: tile_cross 409600, $MAXT threads, memory interleaved on NUMA nodes 2,3"
    numactl --interleave=2,3 "$BIN" bench --fixed --colored --scale --reps "$REPS" --only tile_cross --sizes 409600 \
        --threads 1 "$MAXT" --out-dir "$OUT/hbm" --label hbm >> "$OUT/scale.log" 2>&1
fi
log "machine ceiling: compute loop and sequential read"
"$OO" scale $THREADS > "$OUT/ceiling.txt" 2>&1
log "done"
