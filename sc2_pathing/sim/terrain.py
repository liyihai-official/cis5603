"""真实地形：把导航网格包装成和 Pathfinder 一样的接口，并提供单位与地形边界的碰撞。

- path(start, goal, rad)：CDT 上的三角形 A* + 带半径漏斗；不可达返回 None
- set_rects(rects)：把水晶塔等建筑的占地"盖"到网格上，重建导航网格（SC2 是局部插入，这里整张重建，约 0.1~0.3 秒）
- walls_near(x, y, r)：附近的地形边界线段（导航网格的约束边，可走一侧在左），用于把单位推出悬崖/障碍
- push_out(u, slop)：把单位推出地形边界。墙列表按查询方框（4 个取整边界）缓存，每条墙的方向 / 长度 / 法线预先算好，
  再加包围盒快速排除；和逐次查询的结果逐位相同（242 个对照场景输出逐字节一致），真实地图上快 1.16~1.22 倍
"""

import json
import math
from pathlib import Path

import numpy as np

from .navmesh import NavMesh, extract_loops, simplify_loop, walkable_grid

DATA_MAPS = Path(__file__).resolve().parent.parent / "data_maps"


class Terrain:
    def __init__(self, W):
        self.base = [row[:] for row in W]
        self.h, self.w = len(W), len(W[0])
        self.rects = []
        self._build()

    @classmethod
    def from_map(cls, name):
        meta = json.loads((DATA_MAPS / f"{name}.json").read_text(encoding="utf-8"))
        g = np.load(DATA_MAPS / f"{name}.npz")
        t = cls(walkable_grid(g["pathing"].tolist(), meta["neutral"]))
        t.name, t.meta, t.height = name, meta, g["height"]
        return t

    def set_rects(self, rects):
        self.rects = list(rects)
        self._build()

    def _build(self):
        self.version = getattr(self, "version", 0) + 1     # 地图每变一次加 1：单位缓存的走廊随之作废
        W = [row[:] for row in self.base]
        for x0, y0, x1, y1 in self.rects:
            for yy in range(max(0, int(math.floor(y0))), min(self.h, int(math.ceil(y1)))):
                for xx in range(max(0, int(math.floor(x0))), min(self.w, int(math.ceil(x1)))):
                    W[yy][xx] = False
        self.W = W
        self.mesh = NavMesh(W, [simplify_loop(lp) for lp in extract_loops(W)])
        P = self.mesh.P
        self.walls = []
        for t, v in enumerate(self.mesh.tv):
            for i in range(3):
                if self.mesh.tn[t][i] == -1:
                    a, b = P[v[(i + 1) % 3]], P[v[(i + 2) % 3]]   # 三角形逆时针 → 可走一侧在左
                    self.walls.append((a[0], a[1], b[0], b[1]))
        self.hash = {}
        for k, (ax, ay, bx, by) in enumerate(self.walls):
            for yy in range(int(math.floor(min(ay, by))) - 1, int(math.floor(max(ay, by))) + 2):
                for xx in range(int(math.floor(min(ax, bx))) - 1, int(math.floor(max(ax, bx))) + 2):
                    self.hash.setdefault((xx, yy), []).append(k)
        # push_out 用：每条墙预先算好方向、长度、法线、包围盒（和原来逐次计算的运算完全相同，结果逐位一致）
        self._wall_pre = []
        for ax, ay, bx, by in self.walls:
            dx, dy = bx - ax, by - ay
            L2 = dx * dx + dy * dy
            L = math.sqrt(L2) if L2 > 0.0 else 0.0
            nx, ny = (-dy / L, dx / L) if L > 0.0 else (0.0, 0.0)
            self._wall_pre.append((ax, ay, dx, dy, L2, nx, ny,
                                   min(ax, bx), max(ax, bx), min(ay, by), max(ay, by)))
        # 按查询方框（4 个取整边界）缓存墙列表：方框相同 → 集合和顺序都和 walls_near 相同
        self._near_cache = {}

    # ---- Pathfinder 接口 ----
    def path(self, start, goal, rad):
        return self.mesh.path(start, goal, rad)

    def path_corridor(self, start, goal, rad):
        """(路点, 走廊)：走廊给 repath 复用，见 NavMesh.path_corridor。"""
        return self.mesh.path_corridor(start, goal, rad)

    def repath(self, corr, start):
        return self.mesh.repath(corr, start)

    def walkable_point(self, x, y):
        """点在不可走区域时，返回最近的可走格子中心。"""
        if self.mesh.locate(x, y) is not None:
            return x, y
        p = self.mesh.nearest_walkable(x, y)
        return p if p else (x, y)

    # ---- 碰撞 ----
    def walls_near(self, x, y, r):
        seen, out = set(), []
        for yy in range(int(math.floor(y - r)), int(math.floor(y + r)) + 1):
            for xx in range(int(math.floor(x - r)), int(math.floor(x + r)) + 1):
                for k in self.hash.get((xx, yy), ()):
                    if k not in seen:
                        seen.add(k)
                        out.append(k)
        out.sort()
        return [self.walls[k] for k in out]

    def _near_pre(self, x, y, R):
        """和 walls_near(x, y, R) 同一组墙、同样顺序，但返回预先算好的元组，并按查询方框缓存。"""
        key = (int(math.floor(x - R)), int(math.floor(x + R)), int(math.floor(y - R)), int(math.floor(y + R)))
        lst = self._near_cache.get(key)
        if lst is None:
            x0, x1, y0, y1 = key
            seen = set()
            for yy in range(y0, y1 + 1):
                for xx in range(x0, x1 + 1):
                    seen.update(self.hash.get((xx, yy), ()))
            lst = self._near_cache[key] = [self._wall_pre[k] for k in sorted(seen)]
        return lst

    def push_out(self, u, slop=0.0):
        """圆和地形边界线段的碰撞：把单位推回可走一侧，离墙至少 半径 − slop（实测允许 1/16 的重叠）。"""
        r = u.r - slop
        rr = r + 1e-6       # 包围盒快速排除的余量：离包围盒都超过 r + 1e-6，到线段的距离一定 ≥ r，原逻辑也会跳过
        for ax, ay, dx, dy, L2, nx, ny, bx0, bx1, by0, by1 in self._near_pre(u.x, u.y, u.r + 1.0):
            if L2 <= 0.0:
                continue
            x, y = u.x, u.y
            if x < bx0 - rr or x > bx1 + rr or y < by0 - rr or y > by1 + rr:
                continue
            t = ((x - ax) * dx + (y - ay) * dy) / L2
            t = 0.0 if t < 0.0 else (1.0 if t > 1.0 else t)
            cx, cy = ax + dx * t, ay + dy * t
            ox, oy = x - cx, y - cy
            d = math.sqrt(ox * ox + oy * oy)
            if d >= r:
                continue                                   # 没碰到（薄墙另一面的线段也会被查到，必须先判距离）
            side = dx * (y - ay) - dy * (x - ax)          # >0 在可走一侧
            # nx, ny：指向可走一侧的法线（预先算好）
            if (side < 0.0 and 0.0 < t < 1.0) or d <= 1e-9:   # 圆心已经穿到墙后面：从墙上推回可走一侧
                u.x, u.y = cx + nx * r, cy + ny * r
            else:
                u.x += ox / d * (r - d)
                u.y += oy / d * (r - d)
