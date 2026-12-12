#!/bin/bash
# 跨平台逐位一致检查：把本机编译的 sim_cpp 的输出和 Windows / MSVC 上的参考结果（reference/*.sha256）逐字节比较。
#   bash verify.sh <sim_cpp 可执行文件> <输出目录> [线程数，默认 16]
# 检查：242 个对照场景（定点·全局顺序 1 / N 线程、定点·着色 1 / N 线程、浮点）、16 个标准基准点的终态、
# 扩展性测试的状态哈希。定点版应当全部相同；浮点版依赖数学库和编译器，不同只说明浮点不可移植（预期之一）。
set -u
BIN=$(realpath "$1"); OUT=$(mkdir -p "$2" && realpath "$2"); T=${3:-16}
HERE=$(cd "$(dirname "$0")" && pwd)
REF="$HERE/reference"
DATA="$HERE/../../sc2_pathing/port_data"
SC="$DATA/scenarios"; MAPS="$DATA/maps"
[ -d "$SC" ] || { echo "找不到场景目录 $SC"; exit 2; }
SUMMARY="$OUT/verify_summary.txt"; : > "$SUMMARY"
JSON="$OUT/verify_summary.json"; echo "[" > "$JSON"; FIRST=1

record() {   # 名字 相同数 总数
    local line; line=$(printf "%-22s %4s / %-4s identical" "$1" "$2" "$3")
    echo "$line" | tee -a "$SUMMARY"
    [ $FIRST -eq 1 ] && FIRST=0 || echo "," >> "$JSON"
    printf '  {"check": "%s", "identical": %s, "total": %s}' "$1" "$2" "$3" >> "$JSON"
}

compare_dir() {   # 名字 输出目录 参考清单
    local name=$1 dir=$2 manifest=$3 total bad
    total=$(grep -c . "$manifest")
    (cd "$dir" && sha256sum -c "$manifest" 2>/dev/null) > "$OUT/$name.sha256check"
    bad=$(grep -vc ': OK$' "$OUT/$name.sha256check")
    record "$name" $((total - bad)) "$total"
}

run_scen() {   # 名字 参数...
    local name=$1; shift
    rm -rf "$OUT/$name"
    "$BIN" run "$SC" --out "$OUT/$name" "$@" > "$OUT/$name.log" 2>&1
}

echo "== 242 个对照场景"
run_scen fx_global_t1 --fixed;                                compare_dir fx_global_t1 "$OUT/fx_global_t1" "$REF/scenarios_fx_global.sha256"
run_scen fx_global_t$T --fixed --threads "$T" --par-min 0;    compare_dir fx_global_t$T "$OUT/fx_global_t$T" "$REF/scenarios_fx_global.sha256"
run_scen fx_colored_t1 --fixed --colored;                     compare_dir fx_colored_t1 "$OUT/fx_colored_t1" "$REF/scenarios_fx_colored.sha256"
run_scen fx_colored_t$T --fixed --colored --threads "$T" --par-min 0
compare_dir fx_colored_t$T "$OUT/fx_colored_t$T" "$REF/scenarios_fx_colored.sha256"
run_scen float;                                               compare_dir float "$OUT/float" "$REF/scenarios_float.sha256"

echo "== 16 个标准基准点的终态（定点）"
rm -rf "$OUT/bench_dump"
"$BIN" bench --fixed --reps 1 --threads 1 "$T" --par-min 0 --dump "$OUT/bench_dump" --maps "$MAPS" \
    --out-dir "$OUT/bench_json" --label verify > "$OUT/bench_dump.log" 2>&1
compare_dir bench_dump_fx "$OUT/bench_dump" "$REF/bench_dump_fx.sha256"

echo "== 扩展性测试的状态哈希（3200 / 12800 个单位，1 / $T 线程）"
for mode in colored global; do
    flag=""; [ $mode = colored ] && flag="--colored"
    rm -rf "$OUT/scale_$mode"
    "$BIN" bench --fixed $flag --scale --sizes 3200 12800 --reps 1 --threads 1 "$T" --out-dir "$OUT/scale_$mode" --label verify \
        > "$OUT/scale_$mode.log" 2>&1
    got=$(cat "$OUT"/scale_$mode/*.json | sed -n 's/.*"case": "\([a-z_]*\)", "n": \([0-9]*\), "threads": \([0-9]*\),.*"hash": "\([0-9a-f]*\)".*/\1 \2 \3 \4/p')
    same=0; total=0
    while read -r c n t h; do
        [ -z "$c" ] && continue
        want=$(awk -v m=$mode -v c="$c" -v n="$n" '$1==m && $2==c && $3==n {print $4}' "$REF/scale_hashes.txt")
        [ -z "$want" ] && continue
        total=$((total + 1)); [ "$h" = "$want" ] && same=$((same + 1))
    done <<< "$got"
    record "scale_$mode" $same $total
done
echo "]" >> "$JSON"
echo "== 完成，结果在 $OUT（verify_summary.txt / .json，不同的文件见 *.sha256check）"
