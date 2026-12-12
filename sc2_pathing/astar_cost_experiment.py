r"""
实验：SC2 的三角形 A* 用什么代价估计？在 7 张图 × 400 个 query_pathing 真值上比较几种代价模型。

  midpoint  ：在三角形之间移动的代价 = 上一个"位置"到穿过的边中点的直线距离（当前实现）
  centroid  ：位置取三角形重心
  portal    ：位置取穿过的边上离上一个位置最近的点（"贴着边走"，更接近漏斗后的真实长度）

每种模型都用同一个漏斗算法拉直，再和游戏路径长度比较：中位误差、90% 误差、偏差 >5% 的点对数。

用法：py -3.12 sc2_pathing\astar_cost_experiment.py
"""

import heapq
import json
import math
import pickle
import statistics as st
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from sim.navmesh import NavMesh, funnel, path_length  # noqa: E402

D = Path(__file__).resolve().parent / "data_maps"
LADDER = ["AcropolisLE", "DiscoBloodbathLE", "EphemeronLE", "ThunderbirdLE", "TritonLE", "WintersGateLE",
          "WorldofSleepersLE"]


def closest_on_seg(p, a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    L2 = dx * dx + dy * dy
    t = 0.0 if L2 == 0 else max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / L2))
    return a[0] + dx * t, a[1] + dy * t


def path_with(mesh: NavMesh, start, goal, model):
    ts, tg = mesh.locate(*start), mesh.locate(*goal)
    if ts is None or tg is None:
        return None
    if mesh.comp[ts] != mesh.comp[tg]:
        return mesh.path(start, goal, 0.0)          # 小孤岛的处理沿用原实现
    if ts == tg:
        return [goal]
    P = mesh.P
    cen = lambda t: tuple(sum(P[k][j] for k in mesh.tv[t]) / 3 for j in (0, 1))
    gbest, came, pos = {ts: 0.0}, {}, {ts: start}
    heap = [(math.dist(start, goal), 0.0, ts)]
    while heap:
        f, g, t = heapq.heappop(heap)
        if t == tg:
            break
        if g > gbest.get(t, math.inf):
            continue
        v = mesh.tv[t]
        for i in range(3):
            n = mesh.tn[t][i]
            if n == -1:
                continue
            a, b = P[v[(i + 1) % 3]], P[v[(i + 2) % 3]]
            if model == "midpoint":
                q = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
            elif model == "centroid":
                q = cen(n) if n != tg else goal
            else:
                q = closest_on_seg(pos[t], a, b)
            ng = g + math.dist(pos[t], q)
            if ng < gbest.get(n, math.inf) - 1e-12:
                gbest[n], came[n], pos[n] = ng, (t, i), q
                heapq.heappush(heap, (ng + math.dist(q, goal), ng, n))
    if tg not in came:
        return None
    portals, t = [], tg
    while t != ts:
        pt, i = came[t]
        v = mesh.tv[pt]
        portals.append((P[v[(i + 2) % 3]], P[v[(i + 1) % 3]]))
        t = pt
    portals.reverse()
    return funnel(start, goal, portals)[1:]


def main():
    models = ["midpoint", "centroid", "portal"]
    rows = {m: [] for m in models}
    per_map = []
    for name in LADDER:
        mesh = pickle.loads((D / f"{name}_navmesh.pkl").read_bytes())
        meta = json.loads((D / f"{name}.json").read_text(encoding="utf-8"))
        line = [name]
        for m in models:
            errs = []
            for q in meta["queries"]:
                if not q["d"]:
                    continue
                a, b = tuple(q["a"]), tuple(q["b"])
                pts = path_with(mesh, a, b, m)
                if pts is None:
                    continue
                errs.append((path_length(a, pts) - q["d"]) / q["d"])
            rows[m] += errs
            ab = sorted(abs(e) for e in errs)
            line.append(f"{m}: 中位 {st.median(ab) * 100:.2f}% 90% {ab[int(len(ab) * .9)] * 100:.1f}% >5% {sum(e > .05 for e in ab)}")
        per_map.append("  ".join(line))
    print("\n".join(per_map))
    print("\n== 7 张图合计")
    for m in models:
        errs = rows[m]
        ab = sorted(abs(e) for e in errs)
        shorter = sum(e < -0.02 for e in errs)
        longer = sum(e > 0.02 for e in errs)
        print(f"  {m:9s} n={len(errs)}  中位 {st.median(ab) * 100:.2f}%  90% {ab[int(len(ab) * .9)] * 100:.2f}%  "
              f">5% 的点对 {sum(e > .05 for e in ab)}  比游戏短 2%+ 的 {shorter}  比游戏长 2%+ 的 {longer}")


if __name__ == "__main__":
    main()
