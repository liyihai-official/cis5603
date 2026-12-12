r"""
量化"阵型是否保持"：每个单位的 终点 - 起点 与 理想平移(目标 - 起始中心) 的偏差。
RMS 接近 0 = 整体平移保持阵型；RMS 接近起始阵型半径 = 向一点汇聚。

用法：py -3.12 sc2_pathing\formation_error.py
"""

import csv
import json
import math
from pathlib import Path

DATA = Path(__file__).resolve().parent / "data"

print(f"{'scenario':9s} {'mode':11s} {'loops':>5s} {'阵型偏差RMS':>10s} {'起始阵型半径':>10s} {'终点离目标均值':>12s}")
for meta_p in sorted(DATA.glob("*_meta.json")):
    m = json.loads(meta_p.read_text(encoding="utf-8"))
    last = {}
    with open(str(meta_p)[: -len("_meta.json")] + "_traj.csv", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            last[r["tag"]] = (float(r["x"]), float(r["y"]))
    sx, sy = m["spawn_center"]
    tx, ty = m["target"]
    dx, dy = tx - sx, ty - sy
    errs, spread, to_target = [], [], []
    for tag, (x0, y0) in m["start_positions"].items():
        x1, y1 = last[tag]
        errs.append((x1 - x0 - dx) ** 2 + (y1 - y0 - dy) ** 2)
        spread.append((x0 - sx) ** 2 + (y0 - sy) ** 2)
        to_target.append(math.hypot(x1 - tx, y1 - ty))
    rms = math.sqrt(sum(errs) / len(errs))
    rad = math.sqrt(sum(spread) / len(spread))
    print(f"{m['scenario']:9s} {m.get('command_mode', '?'):11s} {m['end_loop'] - m['command_loop']:5d} "
          f"{rms:10.2f} {rad:10.2f} {sum(to_target) / len(to_target):12.2f}")
