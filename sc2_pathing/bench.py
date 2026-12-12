r"""
模拟器性能基准：固定场景、固定规模，输出每 loop 毫秒和每单位微秒，结果存档以便前后对比。

场景：
  flat_move  ：平地，N 只小狗一个方阵，群体移动到 25 格外（汇聚）
  flat_cross ：平地，两队各 N/2 迎面对穿
  flat_idle  ：平地，N 只闲置小狗（只有碰撞）
  flat_mixed ：平地，3/4 的单位组成大军原地闲置，1/4 从旁边几格外走过（不接触；更像实战里大部分单位站着）
  map_trip   ：真实地图 Thunderbird，N 只小狗走 (89,123) → (117,58) 约 70 格（含寻路、地形碰撞）
每个场景先跑 WARMUP 个 loop（不计时；真实地图的导航网格在建场景时就建好），再计时 LOOPS 个 loop。

用法：
    py -3.12 sc2_pathing\bench.py                    # 默认规模，写 bench_results/bench_<时间>.json
    py -3.12 sc2_pathing\bench.py --quick            # 小规模，几十秒
    py -3.12 sc2_pathing\bench.py --label rust-v1    # 文件名里带标签
    py -3.12 sc2_pathing\bench.py --compare bench_results\bench_xxx.json   # 和以前的结果对比（显示加速比）
性能目标参考：SC2 在 Faster 速度下每 loop 预算 44.6 ms；SC2 自己每个移动单位每 loop 约 5~13 µs（平地）。
"""

import argparse
import json
import math
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from sim.units import TYPES          # noqa: E402
from sim.world import Unit, World    # noqa: E402

LING = TYPES["ZERGLING"]
SIZES = {"flat_move": [100, 400, 1600, 3200], "flat_cross": [100, 400, 1600, 3200],
         "flat_idle": [400, 1600], "flat_mixed": [400, 1600, 3200], "map_trip": [48, 200, 800]}
QUICK = {"flat_move": [100, 400], "flat_cross": [100, 400], "flat_idle": [400], "flat_mixed": [400],
         "map_trip": [48, 200]}
WARMUP = 4
LOOPS = {100: 60, 400: 30, 800: 20, 1600: 12, 3200: 8}
ROUTE = ((89.0, 123.0), (117.0, 58.0))
_TERRAIN = {}


def block(n, cx, cy, sp=0.8, start=0, owner=1):
    cols = max(1, int(math.ceil(math.sqrt(n))))
    return [Unit(start + i, f"u{start + i}", LING, owner,
                 cx + (i % cols - (cols - 1) / 2) * sp, cy + (i // cols - (n / cols - 1) / 2) * sp) for i in range(n)]


def make(case, n):
    if case == "flat_move":
        us = block(n, 30, 64)
        w = World(us, [], (0, 0, 128, 128))
        w.move(us, (55, 64))
    elif case == "flat_cross":
        a, b = block(n // 2, 40, 64), block(n - n // 2, 88, 64, start=n // 2)
        w = World(a + b, [], (0, 0, 128, 128))
        w.move(a, (88, 64))
        w.move(b, (40, 64))
    elif case == "flat_idle":
        w = World(block(n, 64, 64), [], (0, 0, 128, 128))
    elif case == "flat_mixed":
        k = n // 4
        idle = block(n - k, 64, 76)                 # 3/4 闲置，方阵中心 (64, 76)
        mv = block(k, 20, 40, start=n - k)          # 1/4 从 y≈40 走过，离闲置方阵下沿 10 多格
        w = World(idle + mv, [], (0, 0, 128, 128))
        w.move(mv, (108, 40))
    elif case == "map_trip":
        from sim.terrain import Terrain
        t = _TERRAIN.get("ThunderbirdLE") or _TERRAIN.setdefault("ThunderbirdLE", Terrain.from_map("ThunderbirdLE"))
        w = World([], [], (0.0, 0.0, float(t.w), float(t.h)), terrain=t)
        (sx, sy), tgt = ROUTE
        cols = max(1, int(math.ceil(math.sqrt(n))))
        us = [w.add_unit(LING, 1, sx + (i % cols - (cols - 1) / 2) * 0.8, sy + (i // cols - (n / cols - 1) / 2) * 0.8)
              for i in range(n)]
        w.move(us, tgt)
    else:
        raise ValueError(case)
    return w


def run_once(case, n):
    w = make(case, n)
    for _ in range(WARMUP):
        w.step()
    loops = LOOPS.get(n, 60 if n < 400 else 20)
    t = time.perf_counter()
    for _ in range(loops):
        w.step()
    return (time.perf_counter() - t) / loops * 1000, len(w.units), loops


def run(case, n, reps=1):
    """跑 reps 次取中位数（两次跑基准之间实测有 10~30% 的机器波动，单次对比不可靠）。"""
    samples = []
    for _ in range(reps):
        ms, units, loops = run_once(case, n)
        samples.append(ms)
    samples.sort()
    ms = samples[len(samples) // 2]
    return dict(case=case, n=units, ms_per_loop=round(ms, 3), us_per_unit=round(ms / units * 1000, 1), loops=loops,
                reps=reps, ms_min=round(samples[0], 3), ms_max=round(samples[-1], 3))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true")
    ap.add_argument("--label", default="python")
    ap.add_argument("--compare")
    ap.add_argument("--only", nargs="*", help="只跑这些场景（flat_move flat_cross flat_idle map_trip）")
    ap.add_argument("--reps", type=int, default=3, help="每个点重复次数，取中位数（默认 3）")
    a = ap.parse_args()
    sizes = QUICK if a.quick else SIZES
    ref = {}
    if a.compare:
        for r in json.loads(Path(a.compare).read_text(encoding="utf-8"))["results"]:
            ref[(r["case"], r["n"])] = r["ms_per_loop"]
    res = []
    print("| 场景 | 单位 | ms/loop（中位） | 最小~最大 | µs/单位 | 占 Faster 预算 |" + (" 对比 | 加速比 |" if ref else ""))
    print("|---|---|---|---|---|---|" + ("---|---|" if ref else ""))
    for case, ns in sizes.items():
        if a.only and case not in a.only:
            continue
        for n in ns:
            r = run(case, n, a.reps)
            res.append(r)
            line = (f"| {case} | {r['n']} | {r['ms_per_loop']:.1f} | {r['ms_min']:.1f}~{r['ms_max']:.1f} | "
                    f"{r['us_per_unit']:.0f} | {r['ms_per_loop'] / 44.6:.0%} |")
            if ref:
                old = ref.get((case, r["n"]))
                line += f" {old:.1f} | {old / r['ms_per_loop']:.1f}× |" if old else " - | - |"
            print(line, flush=True)
    out = ROOT / "bench_results"
    out.mkdir(exist_ok=True)
    p = out / f"bench_{time.strftime('%Y%m%d_%H%M%S')}_{a.label}.json"
    p.write_text(json.dumps(dict(label=a.label, quick=a.quick, reps=a.reps, time=time.strftime("%Y-%m-%d %H:%M:%S"),
                                 results=res),
                            ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"\n[saved] {p}")


if __name__ == "__main__":
    main()
