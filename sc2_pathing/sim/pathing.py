"""寻路：在"按单位半径膨胀后的矩形障碍"上建可见图，A* 求最短折线。

障碍都是轴对齐矩形（水晶塔 2x2）时这是精确最短路，等价于视频里"以障碍顶点为圆心、单位半径画圆，
两圆相交就过不去"的规则（这里用方形膨胀近似圆）。以后换复杂地形再改成 CDT + 漏斗。
只用 + - * / sqrt，保证跨平台逐位一致。
"""

import heapq
import math

EPS = 1e-6
CORNER_PAD = 1e-3  # 拐点稍微往外放，避免贴着障碍边判定成相交


def _dist(a, b):
    """两点距离，只用 − × + sqrt（不用 ** 2：它调用 C 库 pow，Windows 上不总等于 x*x，换语言就对不上）。"""
    dx, dy = a[0] - b[0], a[1] - b[1]
    return math.sqrt(dx * dx + dy * dy)


def seg_hits_rect(ax, ay, bx, by, r):
    """线段 a→b 是否穿过矩形 r=(x0,y0,x1,y1) 的内部（贴边不算）。Liang–Barsky。"""
    x0, y0, x1, y1 = r[0] + EPS, r[1] + EPS, r[2] - EPS, r[3] - EPS
    dx, dy = bx - ax, by - ay
    t0, t1 = 0.0, 1.0
    for p, q in ((-dx, ax - x0), (dx, x1 - ax), (-dy, ay - y0), (dy, y1 - ay)):
        if p == 0.0:
            if q < 0.0:
                return False
        else:
            t = q / p
            if p < 0.0:
                if t > t1:
                    return False
                if t > t0:
                    t0 = t
            else:
                if t < t0:
                    return False
                if t < t1:
                    t1 = t
    return t1 - t0 > EPS


def inside(x, y, r):
    return r[0] + EPS < x < r[2] - EPS and r[1] + EPS < y < r[3] - EPS


class Pathfinder:
    def __init__(self, rects, bounds):
        self.rects = list(rects)          # 原始障碍矩形
        self.bounds = bounds              # 可走区域 (x0,y0,x1,y1)
        self._cache = {}                  # 半径 -> (膨胀矩形, 节点, 邻接表)

    def _graph(self, rad):
        key = round(rad, 4)
        if key in self._cache:
            return self._cache[key]
        inf = [(r[0] - rad, r[1] - rad, r[2] + rad, r[3] + rad) for r in self.rects]
        bx0, by0, bx1, by1 = (self.bounds[0] + rad, self.bounds[1] + rad, self.bounds[2] - rad, self.bounds[3] - rad)
        nodes = []
        for r in inf:
            for x, y in ((r[0] - CORNER_PAD, r[1] - CORNER_PAD), (r[2] + CORNER_PAD, r[1] - CORNER_PAD),
                         (r[0] - CORNER_PAD, r[3] + CORNER_PAD), (r[2] + CORNER_PAD, r[3] + CORNER_PAD)):
                if bx0 <= x <= bx1 and by0 <= y <= by1 and not any(inside(x, y, o) for o in inf):
                    nodes.append((x, y))
        adj = [[] for _ in nodes]
        for i in range(len(nodes)):
            for j in range(i + 1, len(nodes)):
                if self.clear(nodes[i], nodes[j], inf):
                    d = _dist(nodes[i], nodes[j])
                    adj[i].append((j, d))
                    adj[j].append((i, d))
        self._cache[key] = (inf, nodes, adj)
        return self._cache[key]

    @staticmethod
    def clear(a, b, inf):
        return not any(seg_hits_rect(a[0], a[1], b[0], b[1], r) for r in inf)

    def blocked_goal(self, goal, rad):
        inf, _, _ = self._graph(rad)
        return any(inside(goal[0], goal[1], r) for r in inf)

    def path(self, start, goal, rad):
        """返回路点列表（不含起点，最后一个是终点）。找不到路时直接返回 [goal]。"""
        inf, nodes, adj = self._graph(rad)
        if self.clear(start, goal, inf):
            return [goal]
        n = len(nodes)
        S, G = n, n + 1
        pts = nodes + [start, goal]

        def h(i):
            return _dist(pts[i], goal)

        start_edges = [(i, _dist(nodes[i], start)) for i in range(n) if self.clear(start, nodes[i], inf)]
        goal_vis = {i for i in range(n) if self.clear(nodes[i], goal, inf)}
        dist = {S: 0.0}
        prev = {}
        heap = [(h(S), 0.0, S)]
        while heap:
            f, g, u = heapq.heappop(heap)
            if u == G:
                break
            if g > dist.get(u, math.inf):
                continue
            edges = start_edges if u == S else adj[u]
            nbrs = list(edges)
            if u in goal_vis:
                nbrs.append((G, h(u)))
            for v, w in nbrs:
                ng = g + w
                if ng < dist.get(v, math.inf) - 1e-12:
                    dist[v] = ng
                    prev[v] = u
                    heapq.heappush(heap, (ng + h(v), ng, v))
        if G not in prev:
            return [goal]
        out, u = [], G
        while u != S:
            out.append(pts[u])
            u = prev[u]
        return out[::-1]
