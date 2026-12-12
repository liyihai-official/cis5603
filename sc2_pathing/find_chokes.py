r"""
在真实地图的导航网格里自动找坡口 / 窄口。

候选 = 导航网格的内部边，要求：
  - 边长 1.8~3.6（窄口宽度）
  - 沿边的方向两端外侧都是不可走（确实是个口子，不是开阔地中间的一条边）
  - 沿穿过方向两侧 2~9 格都可走、出生区（半径 2.5）全可走
  - 两侧出生点之间的寻路长度 < 18（最短路就是穿过这个口）
  - 离出生点 > 20、离矿/气 > 6
优先选有高度差的（坡道）。每张图取最多 N 个、彼此相距 > 20。

用法：
    py -3.12 sc2_pathing\find_chokes.py ThunderbirdLE AcropolisLE WorldofSleepersLE [--n 2]
"""

import json
import math
import pickle
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from sim.navmesh import path_length  # noqa: E402

D = Path(__file__).resolve().parent / "data_maps"


def find(name, n=2):
    mesh = pickle.loads((D / f"{name}_navmesh.pkl").read_bytes())
    meta = json.loads((D / f"{name}.json").read_text(encoding="utf-8"))
    H = np.load(D / f"{name}.npz")["height"]
    W = mesh.W
    h, w = len(W), len(W[0])

    def walk(x, y):
        return 0 <= int(x) < w and 0 <= int(y) < h and W[int(y)][int(x)]

    def area_ok(x, y, r=2.5):
        return all(walk(x + dx * 0.5, y + dy * 0.5) for dx in range(-int(2 * r), int(2 * r) + 1)
                   for dy in range(-int(2 * r), int(2 * r) + 1) if (dx * 0.5) ** 2 + (dy * 0.5) ** 2 <= r * r)

    starts = meta["start_locations"]
    blockers = [(q["x"], q["y"]) for q in meta["neutral"] if "Mineral" in q["type"] or "Geyser" in q["type"]
                or "Destructible" in q["type"] or "Tower" in q["type"]]

    def ray(x, y, dx, dy, maxd=12.0):
        d = 0.0
        while d < maxd and walk(x + dx * d, y + dy * d):
            d += 0.25
        return d

    # 离墙的格子距离（4 邻接 BFS），只在窄的地方找
    from collections import deque
    dist = [[-1] * w for _ in range(h)]
    q = deque()
    for y in range(h):
        for x in range(w):
            if not W[y][x]:
                dist[y][x] = 0
                q.append((x, y))
    while q:
        x, y = q.popleft()
        for xx, yy in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if 0 <= xx < w and 0 <= yy < h and dist[yy][xx] == -1:
                dist[yy][xx] = dist[y][x] + 1
                q.append((xx, yy))
    dirs = [(math.cos(k * math.pi / 8), math.sin(k * math.pi / 8)) for k in range(8)]
    cands = []
    for y in range(h):
        for x in range(w):
            if not W[y][x] or dist[y][x] > 2:
                continue
            px, py = x + 0.5, y + 0.5
            best = None
            for tx, ty in dirs:   # 最窄的方向 = 窄口宽度方向
                wd = ray(px, py, tx, ty) + ray(px, py, -tx, -ty)
                if best is None or wd < best[0]:
                    best = (wd, tx, ty)
            wd, tx, ty = best
            if not 1.8 <= wd <= 3.6:
                continue
            nx, ny = -ty, tx
            if ray(px, py, nx, ny) < 9.0 or ray(px, py, -nx, -ny) < 9.0:
                continue
            # 把中心挪到宽度方向的正中间
            off = (ray(px, py, tx, ty) - ray(px, py, -tx, -ty)) / 2
            cx, cy = px + tx * off, py + ty * off
            if any(math.dist((cx, cy), s) < 20 for s in starts) or any(math.dist((cx, cy), b) < 5 for b in blockers):
                continue
            cands.append((wd, cx, cy, nx, ny))
    # 只保留局部最窄的点，再做寻路检查
    final = []
    for wd, cx, cy, nx, ny in sorted(cands):
        if any(math.dist((cx, cy), (o[3], o[4])) < 6 for o in final):
            continue
        A, B = (cx - nx * 8, cy - ny * 8), (cx + nx * 8, cy + ny * 8)
        if not (area_ok(*A) and area_ok(*B)):
            continue
        pts = mesh.path(A, B, 0.375)
        if not pts or path_length(A, pts) > 18:
            continue
        dh = abs(int(H[int(cy + ny * 4), int(cx + nx * 4)]) - int(H[int(cy - ny * 4), int(cx - nx * 4)]))
        final.append((-(dh > 4), -dh, wd, cx, cy, nx, ny))
    cands = final
    cands.sort()
    out = []
    for c in cands:
        if all(math.dist((c[3], c[4]), (o[3], o[4])) > 20 for o in out):
            out.append(c)
        if len(out) >= n:
            break
    return [dict(map=name, c=[round(c[3], 3), round(c[4], 3)], n=[round(c[5], 4), round(c[6], 4)], width=round(c[2], 3),
                 ramp=bool(-c[0]), dh=-c[1]) for c in out]


def main():
    args = sys.argv[1:]
    n = int(args[args.index("--n") + 1]) if "--n" in args else 2
    names = [a for a in args if not a.startswith("--") and not a.isdigit()]
    allc = []
    for name in names:
        cs = find(name, n)
        for c in cs:
            print(f"{c['map']}: 中心 {c['c']} 方向 {c['n']} 宽 {c['width']}  {'坡道' if c['ramp'] else '平地窄口'}（高度差 {c['dh']}）")
        allc += cs
    (D / "chokes.json").write_text(json.dumps(allc, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"[saved] {D / 'chokes.json'}  共 {len(allc)} 个")


if __name__ == "__main__":
    main()
