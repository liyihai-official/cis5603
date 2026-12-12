"""Aggregate perf_all.json (same-window measurements, 2 interleaved rounds, each point the median of 3 runs)
into the datasets of the performance page. Each value = mean of the two rounds. Speedups are ratios of those means.
usage: py -3.12 make_datasets.py <perf_all.json> <out_dir>"""
import json, sys
from pathlib import Path

src, out = Path(sys.argv[1]), Path(sys.argv[2])
raw = json.loads(src.read_text(encoding="utf-8-sig"))
CODE = Path(__file__).read_text(encoding="utf-8")
BUDGET = 44.6   # ms per game loop at "Faster" speed (22.4 loops per real second)
COND = (f"Ryzen 9 8945H (8 cores / 16 threads), Windows 11, MSVC /O2 /openmp, Python 3.12; "
        f"power plan: {raw.get('power', '?').split('(')[-1].rstrip(') ')}; measured {raw['started']} to {raw['finished']}; "
        f"versions interleaved, 2 rounds, each point the median of 3 runs")


def mean(xs):
    return sum(xs) / len(xs)


def r3(x):
    return round(x, 3)


def write(name, rows, inputs):
    meta = [{"label": "make_datasets.py", "value": CODE, "type": "code", "lang": "python"},
            {"label": "Input", "value": inputs}, {"label": "Conditions", "value": COND}]
    (out / f"{name}.json").write_text(json.dumps({"rows": rows, "meta": meta}, ensure_ascii=False, indent=1), encoding="utf-8")


# 1. version ladder on the two standard workloads
WORK = {("flat_cross", 3200): "平地 3200 只对穿", ("map_trip", 1600): "真实地图 1600 只（Thunderbird）"}
VERS = [("py_base", "Python", "Python 基线（空间网格）"),
        ("py_opt", "Python", "Python + 四项算法优化"),
        ("cpp_float", "C++", "C++ 浮点移植（第三阶段优化），1 线程"),
        ("cpp_fixed", "C++", "C++ 定点数 + 之后的单线程优化，1 线程"),
        ("cpp_t16_global", "C++", "16 线程，碰撞按全局顺序（串行）"),
        ("cpp_t16_colored", "C++", "16 线程，分块着色碰撞")]
ladder = []
for (case, n), wlabel in WORK.items():
    prev = base = None
    for order, (ver, lang, label) in enumerate(VERS, 1):
        vals = [p["ms"] for p in raw["ladder"] if p["case"] == case and p["n"] == n and p["ver"] == ver]
        ms = mean(vals)
        base = base or ms
        ladder.append({"workload": f"{case}_{n}", "workload_label": wlabel, "order": order, "version": ver, "lang": lang,
                       "label": label, "ms": r3(ms), "ms_r1": vals[0], "ms_r2": vals[-1], "speedup": round(base / ms, 2),
                       "step": round(prev / ms, 2) if prev else None, "pct_budget": round(ms / BUDGET * 100, 1)})
        prev = ms
write("ladder", ladder, "perf_all.json → ladder (python sc2_pathing/bench.py via perf_py.py; sim_cpp.exe bench)")

# 2. the three optimization rounds after deterministic parallelism, 51200 units
STAGES = [("s5", "第五阶段：确定性并行", "第五阶段"), ("local", "+ 候选对局部更新", "局部更新"), ("serial", "+ 减少串行部分", "减少串行"),
          ("hot", "+ 热数据紧凑数组", "热数据数组")]
stages = []
for case in ("tile_cross", "tile_hetero", "tile_mixed"):
    def m(ver, mode, t):
        return mean([p["ms"] for p in raw["stages"] if p["case"] == case and p["ver"] == ver and p["mode"] == mode and p["threads"] == t])
    for order, (ver, label, short) in enumerate(STAGES, 1):
        serial = m(ver, "global", 1)
        for t in (1, 8, 16):
            ms = m(ver, "colored", t)
            stages.append({"case": case, "stage": ver, "stage_label": label, "stage_short": short, "stage_order": order, "threads": t, "ms": r3(ms),
                           "vs_stage5": round(m("s5", "colored", t) / ms, 2), "vs_best_serial": round(serial / ms, 2),
                           "best_serial_ms": r3(serial), "pct_budget": round(ms / BUDGET * 100, 1)})
write("stages", stages, "perf_all.json → stages (sim_cpp.exe bench --fixed --colored --scale; 4 builds: stage 5 = "
      "local-update build with --no-local, then local-update, serial-reduction and hot-array builds)")

# 3. strong scaling of the current build + the machine's ceiling
ceil = {c["threads"]: c for c in raw["ceiling"]}
c1 = ceil[1]["compute_ms"]
ceiling = [{"threads": t, "compute_ms": c["compute_ms"], "speedup": round(c1 / c["compute_ms"], 2), "stream_gbs": c["stream_gbs"]}
           for t, c in sorted(ceil.items())]
cs = {r["threads"]: r["speedup"] for r in ceiling}
scaling = []
for case in ("tile_cross", "tile_hetero", "tile_mixed", "tile_sparse"):
    pts = {p["threads"]: p["ms"] for p in raw["scaling"] if p["case"] == case}
    for t in sorted(pts):
        sp = pts[1] / pts[t]
        scaling.append({"case": case, "threads": t, "ms": pts[t], "speedup": round(sp, 2), "efficiency_pct": round(sp / t * 100, 1),
                        "ceiling_speedup": cs[t], "of_ceiling_pct": round(sp / cs[t] * 100, 1)})
write("scaling", scaling, "perf_all.json → scaling (sim_cpp.exe bench --fixed --colored --scale --sizes 51200 --threads 1 2 4 8 16)")
write("ceiling", ceiling, "perf_all.json → ceiling (sim_cpp/tools/omp_overhead.cpp scale: integer-sqrt compute loop and a "
      "512 MB sequential read, OMP_WAIT_POLICY=ACTIVE)")
# 4. the earlier step (another time window, fixed): Python pairwise O(N^2) collisions -> spatial grid (sc2_pathing/REPORT_CONTEXT.md 7.2)
history = [{"units": u, "pairwise_ms": a, "grid_ms": b, "speedup": round(a / b, 2)} for u, a, b in ((100, 7.6, 4.8), (200, 27.6, 9.7), (400, 111.5, 22.4))]
meta = [{"label": "Source", "value": "sc2_pathing/REPORT_CONTEXT.md, section 7.2 (Python simulator, pairwise vs spatial grid, flat zergling groups); "
         "measured before the grid replaced the pairwise code, not in the same window as the other datasets"}]
(out / "history.json").write_text(json.dumps({"rows": history, "meta": meta}, ensure_ascii=False, indent=1), encoding="utf-8")
print(len(ladder), len(stages), len(scaling), len(ceiling), len(history))
