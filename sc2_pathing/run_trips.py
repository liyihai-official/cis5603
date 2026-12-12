r"""
为每张天梯图自动挑长距离路线，并在 SC2 里采集真实轨迹（调用 collect_groups.py --trip）。

挑选规则：从 export_map.py 的 query_pathing 点对里，选游戏路径长度 60~120、两端离出生点都超过 30 格的，
按路径长度分散取 3 条；三条分别用 4x2 小狗、1 只雷兽、6x4 小狗跑。

用法：
    .\.venv\Scripts\python.exe sc2_pathing\run_trips.py AcropolisLE EphemeronLE ...
    .\.venv\Scripts\python.exe sc2_pathing\run_trips.py --all --dry   # 只打印挑出的路线
"""

import json
import math
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
LADDER = ["AcropolisLE", "DiscoBloodbathLE", "EphemeronLE", "ThunderbirdLE", "TritonLE", "WintersGateLE",
          "WorldofSleepersLE"]
PLANS = [("ZERGLING", (4, 2)), ("ULTRALISK", (1, 1)), ("ZERGLING", (6, 4))]


def pick(name, k=3):
    m = json.loads((ROOT / "data_maps" / f"{name}.json").read_text(encoding="utf-8"))
    S = m["start_locations"]
    cand = [q for q in m["queries"] if q["d"] and 60 < q["d"] < 120
            and all(math.dist(q["a"], s) > 30 and math.dist(q["b"], s) > 30 for s in S)]
    cand.sort(key=lambda q: q["d"])
    if len(cand) < k:
        return cand
    return [cand[int(i * (len(cand) - 1) / (k - 1))] for i in range(k)]


TYPE_PLANS = [("ZEALOT", (2, 2)), ("STALKER", (2, 2)), ("HELLION", (2, 2)), ("SIEGETANK", (2, 2)), ("THOR", (2, 2))]


# 数量梯度：1 / 4 / 8 / 16 / 24 / 48 只小狗（8x6 的包围盒超过 6.0 → 汇聚，其余保持阵型），每个跑 3 个种子
COUNT_GRIDS = [(1, 1), (2, 2), (4, 2), (4, 4), (6, 4), (8, 6)]
COUNT_SEEDS = [11, 12, 13]


def run(py, args, label, dry, seed=11):
    print(label, flush=True)
    if dry:
        return
    out = subprocess.run([py, str(ROOT / "collect_groups.py")] + args + ["--seed", str(seed)],
                         capture_output=True, text=True, encoding="utf-8", errors="replace")
    saved = [l for l in out.stdout.splitlines() if "[saved]" in l]
    err = out.stderr.strip().splitlines()[-1] if out.stderr.strip() else ""
    print("   " + (saved[0] if saved else "失败：" + err), flush=True)


def main():
    """默认：每张图 3 条路线（4x2 小狗 / 雷兽 / 6x4 小狗）。
    --types：每张图中等长度那条路线上，5 种单位各 2x2；--mixed：同一路线上混编部队；
    --chokes：data_maps/chokes.json 里的每个窄口跑 hold / idle / headon。
    --counts：中等长度那条路线上，COUNT_GRIDS 的每种数量 × COUNT_SEEDS 的每个种子（数量梯度 + SC2 自身噪声）。"""
    args = sys.argv[1:]
    dry = "--dry" in args
    names = LADDER if "--all" in args else [a for a in args if not a.startswith("--")]
    py = str(ROOT.parent / ".venv" / "Scripts" / "python.exe")
    modes = [m for m in ("--types", "--mixed", "--chokes", "--counts") if m in args] or ["--default"]
    for name in names:
        trips = pick(name)
        mid = trips[len(trips) // 2] if trips else None
        if "--default" in modes:
            for (unit, (c, r)), q in zip(PLANS, trips):
                (x0, y0), (x1, y1) = q["a"], q["b"]
                run(py, ["--trip", name, str(x0), str(y0), str(x1), str(y1), "--unit", unit, "--grid", str(c), str(r)],
                    f"{name}: {unit} {c}x{r}  ({x0},{y0}) -> ({x1},{y1})  游戏路径 {q['d']:.1f}", dry)
        if "--types" in modes and mid:
            (x0, y0), (x1, y1) = mid["a"], mid["b"]
            for unit, (c, r) in TYPE_PLANS:
                run(py, ["--trip", name, str(x0), str(y0), str(x1), str(y1), "--unit", unit, "--grid", str(c), str(r)],
                    f"{name}: {unit} {c}x{r}  ({x0},{y0}) -> ({x1},{y1})  游戏路径 {mid['d']:.1f}", dry)
        if "--counts" in modes and mid:
            (x0, y0), (x1, y1) = mid["a"], mid["b"]
            for c, r in COUNT_GRIDS:
                for seed in COUNT_SEEDS:
                    run(py, ["--trip", name, str(x0), str(y0), str(x1), str(y1), "--unit", "ZERGLING",
                             "--grid", str(c), str(r), "--count-tag"],
                        f"{name}: 小狗 {c}x{r}={c * r}  种子 {seed}", dry, seed=seed)
        if "--mixed" in modes and mid:
            (x0, y0), (x1, y1) = mid["a"], mid["b"]
            run(py, ["--mixed", name, str(x0), str(y0), str(x1), str(y1)],
                f"{name}: 混编  ({x0},{y0}) -> ({x1},{y1})", dry)
        if "--chokes" in modes:
            chokes = json.loads((ROOT / "data_maps" / "chokes.json").read_text(encoding="utf-8"))
            for ch in (c for c in chokes if c["map"] == name):
                for kind in ("hold", "idle", "headon"):
                    run(py, ["--choke", name, str(ch["c"][0]), str(ch["c"][1]), str(ch["n"][0]), str(ch["n"][1]),
                             str(ch["width"]), kind], f"{name}: 窄口 {ch['c']} {kind}", dry)


if __name__ == "__main__":
    main()
