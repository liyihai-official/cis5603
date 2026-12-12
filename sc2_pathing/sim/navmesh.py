"""真实地形导航网格：网格 → 边界多边形 → 约束（保形）Delaunay 三角剖分 → Jump and Walk + 三角形 A* + 带半径漏斗。

对应视频里的五步：
  1. 地图表示：CDT。从寻路网格提取可走/不可走边界，规则的 1:1 台阶改成真正的 45° 斜线（"横竖斜扫一遍"），
     共线合并后作为约束边；Bowyer–Watson 增量 Delaunay，缺失的约束边在中点插点直到全部出现（保形 Delaunay）。
     判定全部用精确整数（坐标 × 2^16），网格点大量四点共圆，用浮点会出错。
  2. 点定位：Jump and Walk —— 每个格子缓存一个三角形，先跳到缓存的三角形，再沿着目标所在的那条边一路走过去。
  3. A*：在三角形之间跑，代价用穿过的边的中点估计，启发式是到终点的直线距离；宽度 < 2r 的边不能过。
     （注意：SC2 自己的 A* 也不保证最短，有些点对游戏给的路比真正可走的最短路长约 10%）
  4. 漏斗：把每条边两端各往里缩 r，再跑 Mononen 的 simple stupid funnel，拐点离障碍顶点约 r。
"""

import math
import random

SCALE = 1 << 16          # 精确整数坐标的放大倍数（可以支持 16 层中点细分）
SUPER = 1 << 30
SMALL_COMPONENT = 4      # 三角形数 ≤ 这个值的连通块当作"小孤岛"


def _dist(a, b):
    """两点距离，只用 − × + sqrt。不用 math.dist（CPython 里是带补偿求和的专门算法）和 ** 2（调用 C 库 pow，
    Windows 上不总等于 x*x）：模拟器只用 + − × ÷ sqrt，换语言 / 换平台才能逐位一致（C++ 版 sim_cpp 依赖这一点）。"""
    dx, dy = a[0] - b[0], a[1] - b[1]
    return math.sqrt(dx * dx + dy * dy)


# ---------------- 精确几何谓词（整数）----------------
def orient(ax, ay, bx, by, cx, cy):
    return (bx - ax) * (cy - ay) - (by - ay) * (cx - ax)


def incircle(ax, ay, bx, by, cx, cy, dx, dy):
    """abc 逆时针时，d 严格在外接圆内 → 正。"""
    adx, ady = ax - dx, ay - dy
    bdx, bdy = bx - dx, by - dy
    cdx, cdy = cx - dx, cy - dy
    ad = adx * adx + ady * ady
    bd = bdx * bdx + bdy * bdy
    cd = cdx * cdx + cdy * cdy
    return adx * (bdy * cd - bd * cdy) - ady * (bdx * cd - bd * cdx) + ad * (bdx * cdy - bdy * cdx)


# ---------------- 1. 网格 → 边界 ----------------
def walkable_grid(pathing, neutral):
    """API 的寻路网格只标出自己视野内的矿/气，这里把所有矿（2x1）、气（3x3）、瞭望塔（2x2）补上。"""
    h, w = len(pathing), len(pathing[0])
    W = [[bool(pathing[y][x]) for x in range(w)] for y in range(h)]

    def block(x0, y0, x1, y1):
        for yy in range(max(0, y0), min(h, y1)):
            for xx in range(max(0, x0), min(w, x1)):
                W[yy][xx] = False

    for n in neutral:
        t, x, y = n["type"], n["x"], n["y"]
        if "MineralField" in t:
            block(int(round(x)) - 1, int(math.floor(y)), int(round(x)) + 1, int(math.floor(y)) + 1)
        elif "Geyser" in t:
            block(int(math.floor(x)) - 1, int(math.floor(y)) - 1, int(math.floor(x)) + 2, int(math.floor(y)) + 2)
        elif t == "XelNagaTower":
            block(int(round(x)) - 1, int(round(y)) - 1, int(round(x)) + 1, int(round(y)) + 1)
    return W


def extract_loops(W):
    """沿可走/不可走的格子边界追踪有向边（可走一侧在左），串成闭环。"""
    h, w = len(W), len(W[0])

    def walk(x, y):
        return 0 <= x < w and 0 <= y < h and W[y][x]

    out = {}
    for y in range(h):
        for x in range(w):
            if not W[y][x]:
                continue
            if not walk(x, y - 1):
                out.setdefault((x, y), []).append((x + 1, y))
            if not walk(x + 1, y):
                out.setdefault((x + 1, y), []).append((x + 1, y + 1))
            if not walk(x, y + 1):
                out.setdefault((x + 1, y + 1), []).append((x, y + 1))
            if not walk(x - 1, y):
                out.setdefault((x, y + 1), []).append((x, y))
    loops = []
    for start in sorted(out):
        while out.get(start):
            loop = [start]
            prev = start
            cur = out[start].pop()
            while cur != start:
                loop.append(cur)
                nxt = out[cur]
                if len(nxt) == 1:
                    choice = nxt.pop()
                else:  # 对角相接的夹点：优先右转，让两个区域在夹点处分开
                    dx, dy = cur[0] - prev[0], cur[1] - prev[1]
                    right = (cur[0] + dy, cur[1] - dx)
                    choice = right if right in nxt else nxt[0]
                    nxt.remove(choice)
                prev, cur = cur, choice
            loops.append(loop)
    return loops


def simplify_loop(loop):
    """1:1 台阶（至少两级）改成 45° 斜线，再合并共线点。"""
    n = len(loop)
    if n < 4:
        return loop
    dirs = [(loop[(i + 1) % n][0] - loop[i][0], loop[(i + 1) % n][1] - loop[i][1]) for i in range(n)]
    keep = [True] * n
    i = 0
    while i < n:
        a, b = dirs[i], dirs[(i + 1) % n]
        if a[0] * b[0] + a[1] * b[1] == 0:           # 两个方向互相垂直
            j = i
            while j - i + 1 < n and dirs[(j + 1) % n] == (a if (j - i) % 2 == 1 else b):
                j += 1
            seg = j - i + 1                            # 交替的单位步数
            seg -= seg % 2                             # 只取完整的台阶
            if seg >= 4:
                for k in range(1, seg):
                    if k % 2 == 1:                     # 外角删掉；内角正好在斜线上，后面共线合并时会被去掉
                        keep[(i + k) % n] = False
                i += seg
                continue
        i += 1
    pts = [loop[i] for i in range(n) if keep[i]]
    # 共线合并
    changed = True
    while changed and len(pts) > 3:
        changed = False
        out = []
        m = len(pts)
        for i in range(m):
            p0, p1, p2 = pts[i - 1], pts[i], pts[(i + 1) % m]
            if (p1[0] - p0[0]) * (p2[1] - p1[1]) - (p1[1] - p0[1]) * (p2[0] - p1[0]) == 0:
                changed = True
                continue
            out.append(p1)
        if changed:
            pts = out
    return pts


def split_at_vertices(segments, vertex_set):
    """约束边中间如果正好经过别的顶点（格点），在那里切开，否则保形细分永远对不齐。"""
    res = []
    for a, b in segments:
        dx, dy = b[0] - a[0], b[1] - a[1]
        g = math.gcd(abs(dx), abs(dy))
        cuts = [a]
        for k in range(1, g):
            p = (a[0] + dx // g * k, a[1] + dy // g * k)
            if p in vertex_set:
                cuts.append(p)
        cuts.append(b)
        res += list(zip(cuts, cuts[1:]))
    return res


# ---------------- 2. Delaunay（Bowyer–Watson）+ 保形约束恢复 ----------------
class Delaunay:
    def __init__(self):
        self.P = [(-SUPER, -SUPER), (SUPER, -SUPER), (0, SUPER)]
        self.V = [[0, 1, 2]]
        self.N = [[-1, -1, -1]]
        self.alive = [True]
        self.last = 0
        self.index = {}

    def locate(self, px, py):
        t = self.last
        P, V, N = self.P, self.V, self.N
        while True:
            v = V[t]
            for i in range(3):
                a, b = P[v[(i + 1) % 3]], P[v[(i + 2) % 3]]
                if orient(a[0], a[1], b[0], b[1], px, py) < 0:
                    t = N[t][i]
                    break
            else:
                return t

    def insert(self, p):
        if p in self.index:
            return self.index[p]
        P, V, N = self.P, self.V, self.N
        pi = len(P)
        P.append(p)
        self.index[p] = pi
        px, py = p
        t0 = self.locate(px, py)
        cav = {t0}
        stack = [t0]
        while stack:
            t = stack.pop()
            for n in N[t]:
                if n != -1 and n not in cav:
                    a, b, c = (P[k] for k in V[n])
                    if incircle(a[0], a[1], b[0], b[1], c[0], c[1], px, py) > 0:
                        cav.add(n)
                        stack.append(n)
        first, second, new = {}, {}, []
        for t in sorted(cav):
            v = V[t]
            for i in range(3):
                n = N[t][i]
                if n == -1 or n not in cav:
                    a, b = v[(i + 1) % 3], v[(i + 2) % 3]
                    nt = len(V)
                    V.append([a, b, pi])
                    N.append([-1, -1, n])
                    self.alive.append(True)
                    if n != -1:
                        nn = N[n]
                        nn[nn.index(t)] = nt
                    first[a] = nt
                    second[b] = nt
                    new.append(nt)
            self.alive[t] = False
        for nt in new:
            a, b, _ = V[nt]
            N[nt][0] = first[b]     # 对着 a 的边 (b, p)：另一侧是以 b 开头的新三角形
            N[nt][1] = second[a]    # 对着 b 的边 (p, a)：另一侧是以 a 结尾的新三角形
        self.last = new[0]
        return pi

    def edges(self):
        es = set()
        for t, v in enumerate(self.V):
            if self.alive[t]:
                for i in range(3):
                    a, b = v[i], v[(i + 1) % 3]
                    es.add((a, b) if a < b else (b, a))
        return es


def build_cdt(points, segments, max_rounds=20, seed=1):
    """points/segments 用的是格子坐标（整数）。返回 (Delaunay, 约束边集合, 未能恢复的约束数)。"""
    d = Delaunay()
    pts = sorted(set(points))
    random.Random(seed).shuffle(pts)
    for x, y in pts:
        d.insert((x * SCALE, y * SCALE))
    segs = set()
    for a, b in segments:
        ia, ib = d.index[(a[0] * SCALE, a[1] * SCALE)], d.index[(b[0] * SCALE, b[1] * SCALE)]
        segs.add((ia, ib) if ia < ib else (ib, ia))
    missing = []
    for _ in range(max_rounds):
        es = d.edges()
        missing = sorted(s for s in segs if s not in es)
        if not missing:
            break
        for a, b in missing:
            pa, pb = d.P[a], d.P[b]
            if (pa[0] + pb[0]) % 2 or (pa[1] + pb[1]) % 2:
                continue   # 精度用完了
            m = d.insert(((pa[0] + pb[0]) // 2, (pa[1] + pb[1]) // 2))
            segs.discard((a, b))
            segs.add((a, m) if a < m else (m, a))
            segs.add((m, b) if m < b else (b, m))
    return d, segs, len(missing)


# ---------------- 3./4. 导航网格 ----------------
class NavMesh:
    def __init__(self, W, loops):
        self.W = W
        self.h, self.w = len(W), len(W[0])
        segments, verts = [], []
        for lp in loops:
            verts += lp
            segments += list(zip(lp, lp[1:] + lp[:1]))
        segments = split_at_vertices(segments, set(verts))
        d, segs, self.unrecovered = build_cdt(verts, segments)
        P = [(x / SCALE, y / SCALE) for x, y in d.P]
        keep, tris = {}, []
        for t, v in enumerate(d.V):
            if not d.alive[t] or min(v) < 3:
                continue
            (ax, ay), (bx, by), (cx, cy) = (P[k] for k in v)
            gx, gy = (ax + bx + cx) / 3, (ay + by + cy) / 3
            if 0 <= int(gx) < self.w and 0 <= int(gy) < self.h and W[int(gy)][int(gx)]:
                keep[t] = len(tris)
                tris.append(t)
        self.P = P
        self.tv = [tuple(d.V[t]) for t in tris]
        self.tn = []
        for t in tris:
            row = []
            for i in range(3):
                n = d.N[t][i]
                a, b = d.V[t][(i + 1) % 3], d.V[t][(i + 2) % 3]
                e = (a, b) if a < b else (b, a)
                row.append(keep[n] if n in keep and e not in segs else -1)
            self.tn.append(tuple(row))
        self.n_vertices = len(set(v for tv in self.tv for v in tv))
        self._build_jump_table()
        self._build_components()

    def _build_components(self):
        """连通块编号与大小。只有 1~3 个三角形的小块通常是被障碍包住或只靠对角相接的几个格子。"""
        self.comp = [-1] * len(self.tv)
        self.comp_size = []
        for s in range(len(self.tv)):
            if self.comp[s] != -1:
                continue
            cid = len(self.comp_size)
            self.comp[s] = cid
            st, n = [s], 0
            while st:
                u = st.pop()
                n += 1
                for v in self.tn[u]:
                    if v != -1 and self.comp[v] == -1:
                        self.comp[v] = cid
                        st.append(v)
            self.comp_size.append(n)

    def snap_to_component(self, p, cid, max_r=8):
        """把点挪到指定连通块里最近的格子中心（用于落在小孤岛里的点）。"""
        x, y = int(p[0]), int(p[1])
        best = None
        for r in range(0, max_r + 1):
            for yy in range(max(0, y - r), min(self.h, y + r + 1)):
                for xx in range(max(0, x - r), min(self.w, x + r + 1)):
                    t = self.jump[yy][xx]
                    if t != -1 and self.comp[t] == cid:
                        ex, ey = xx + 0.5 - p[0], yy + 0.5 - p[1]
                        d = ex * ex + ey * ey
                        if best is None or d < best[0]:
                            best = (d, (xx + 0.5, yy + 0.5), t)
            if best:
                return best[1], best[2]
        return None, None

    # ----- Jump and Walk -----
    def _contains(self, t, x, y, eps=1e-9):
        P = self.P
        v = self.tv[t]
        for i in range(3):
            a, b = P[v[(i + 1) % 3]], P[v[(i + 2) % 3]]
            if (b[0] - a[0]) * (y - a[1]) - (b[1] - a[1]) * (x - a[0]) < -eps:
                return False
        return True

    def _build_jump_table(self):
        """把每个三角形光栅化：格子中心落在哪个三角形里，就记哪个（同一连通区域里，走起来才不会撞墙）。"""
        self.jump = [[-1] * self.w for _ in range(self.h)]
        P = self.P
        for t, v in enumerate(self.tv):
            xs = [P[k][0] for k in v]
            ys = [P[k][1] for k in v]
            for yy in range(max(0, int(min(ys))), min(self.h, int(max(ys)) + 1)):
                for xx in range(max(0, int(min(xs))), min(self.w, int(max(xs)) + 1)):
                    if self.jump[yy][xx] == -1 and self._contains(t, xx + 0.5, yy + 0.5):
                        self.jump[yy][xx] = t

    def locate(self, x, y):
        """返回包含点的三角形；点不在可走区域时返回 None。
        Jump and Walk：先跳到格子缓存的三角形，再朝目标一条边一条边走；走不通就暴力查找兜底。"""
        cx, cy = min(max(int(x), 0), self.w - 1), min(max(int(y), 0), self.h - 1)
        t = self.jump[cy][cx]
        if t == -1:   # 格子中心不在可走区域（比如被斜线切掉一半的格子），看看周围格子
            t = next((self.jump[yy][xx] for yy in range(max(0, cy - 1), min(self.h, cy + 2))
                      for xx in range(max(0, cx - 1), min(self.w, cx + 2)) if self.jump[yy][xx] != -1), -1)
        P = self.P
        if t != -1:
            for _ in range(200):
                v = self.tv[t]
                for i in range(3):
                    a, b = P[v[(i + 1) % 3]], P[v[(i + 2) % 3]]
                    if (b[0] - a[0]) * (y - a[1]) - (b[1] - a[1]) * (x - a[0]) < -1e-12:
                        t = self.tn[t][i]
                        break
                else:
                    return t
                if t == -1:
                    break
        # 兜底：只查附近的三角形
        for t, v in enumerate(self.tv):
            if self._contains(t, x, y):
                return t
        return None

    def nearest_walkable(self, x, y):
        """点不在可走区域时，找最近的三角形重心附近的点（用于点在悬崖/障碍上的指令）。"""
        best = None
        cx, cy = int(x), int(y)
        for r in range(0, 12):
            for yy in range(max(0, cy - r), min(self.h, cy + r + 1)):
                for xx in range(max(0, cx - r), min(self.w, cx + r + 1)):
                    if self.W[yy][xx]:
                        ex, ey = xx + 0.5 - x, yy + 0.5 - y
                        d = ex * ex + ey * ey
                        if best is None or d < best[0]:
                            best = (d, (xx + 0.5, yy + 0.5))
            if best:
                return best[1]
        return None

    # ----- A* + 漏斗 -----
    def path(self, start, goal, rad):
        return self.path_corridor(start, goal, rad)[0]

    def repath(self, corr, start):
        """走廊式重算：起点还在上次 A* 的走廊里，就只对剩下的那段边从当前位置重跑漏斗（不跑 A*）。
        不在走廊里（被挤出去了）或定位失败返回 None，调用方改跑完整 A*。"""
        ts = self.locate(*start)
        if ts is None:
            return None
        j = corr["index"].get(ts)
        if j is None:
            return None
        if j == len(corr["tris"]) - 1:
            return [corr["goal"]]
        return funnel(start, corr["goal"], corr["portals"][j:])[1:]

    def path_corridor(self, start, goal, rad):
        """返回 (路点, 走廊)。走廊 = 起点到终点穿过的三角形序列和对应的（已按半径收缩的）边，给 repath 复用；
        起点要先走到可走区域、起终点在同一个三角形、不可达时走廊为 None。路点和原来的 path() 完全相同。"""
        ts = self.locate(*start)
        if ts is None:
            # 起点在我们的可走区域外一点点（台阶改斜线会切掉半格，游戏里那里其实能站）：先走到最近的可走点
            s2 = self.nearest_walkable(*start)
            if s2 is None:
                return None, None
            rest = self.path(s2, goal, rad)
            return (None if rest is None else [s2] + rest), None
        tg = self.locate(*goal)
        if tg is None:
            g2 = self.nearest_walkable(*goal)
            if g2 is None:
                return None, None
            goal, tg = g2, self.locate(*g2)
        if ts is None or tg is None:
            return None, None
        if self.comp[ts] != self.comp[tg]:
            # 一端落在只有几个三角形的小孤岛里：挪到另一端所在的连通块（游戏里这些地方是连通的）
            if self.comp_size[self.comp[tg]] <= SMALL_COMPONENT:
                g2, t2 = self.snap_to_component(goal, self.comp[ts])
                if g2 is not None:
                    goal, tg = g2, t2
            elif self.comp_size[self.comp[ts]] <= SMALL_COMPONENT:
                s2, t2 = self.snap_to_component(start, self.comp[tg])
                if s2 is not None:
                    start, ts = s2, t2
            if self.comp[ts] != self.comp[tg]:
                return None, None
        if ts == tg:
            return [goal], None
        P = self.P
        import heapq
        gbest = {ts: 0.0}
        came = {}
        pos = {ts: start}
        heap = [(_dist(start, goal), 0.0, ts)]
        while heap:
            f, g, t = heapq.heappop(heap)
            if t == tg:
                break
            if g > gbest.get(t, math.inf):
                continue
            v = self.tv[t]
            for i in range(3):
                n = self.tn[t][i]
                if n == -1:
                    continue
                a, b = P[v[(i + 1) % 3]], P[v[(i + 2) % 3]]
                if _dist(a, b) < 2 * rad:
                    continue
                # 代价：到穿过的边的中点。试过"边上最近点"（astar_cost_experiment.py）：路径长度对照略好
                # （90% 误差 3.92%→3.56%），但 22 条真实轨迹反而更差（平均 2.5→3.0），差异主要来自
                # 近似等长的两条路线选哪条——和三角剖分怎么分有关，换代价模型只是换了一批"碰对"的点对
                mid = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
                ng = g + _dist(pos[t], mid)
                if ng < gbest.get(n, math.inf) - 1e-12:
                    gbest[n] = ng
                    came[n] = (t, i)
                    pos[n] = mid
                    heapq.heappush(heap, (ng + _dist(mid, goal), ng, n))
        if tg not in came:
            return None, None   # 不可达
        portals, tris = [], []
        t = tg
        while t != ts:
            pt, i = came[t]
            v = self.tv[pt]
            right, left = P[v[(i + 1) % 3]], P[v[(i + 2) % 3]]   # 从三角形里朝这条边看：逆时针的先后 = 右、左
            portals.append(self._shrink(left, right, rad))
            tris.append(t)
            t = pt
        portals.reverse()
        tris.append(ts)
        tris.reverse()            # [ts, t1, ..., tg]；portals[j] 是 tris[j] 和 tris[j+1] 之间的边
        corr = dict(tris=tris, index={t: j for j, t in enumerate(tris)}, portals=portals, goal=goal)
        return funnel(start, goal, portals)[1:], corr

    @staticmethod
    def _shrink(left, right, rad):
        if rad <= 0:
            return left, right
        dx, dy = right[0] - left[0], right[1] - left[1]
        L = math.sqrt(dx * dx + dy * dy)
        if L <= 2 * rad:
            m = ((left[0] + right[0]) / 2, (left[1] + right[1]) / 2)
            return m, m
        ux, uy = dx / L, dy / L
        return (left[0] + ux * rad, left[1] + uy * rad), (right[0] - ux * rad, right[1] - uy * rad)


def _closest_on_seg(p, a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    L2 = dx * dx + dy * dy
    t = 0.0 if L2 == 0.0 else max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / L2))
    return a[0] + dx * t, a[1] + dy * t


def _orient(a, b, c):
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def funnel(start, goal, portals):
    """Mononen 的 simple stupid funnel（y 轴向上的标准朝向）。portals: [(left, right), ...]"""
    ps = [(start, start)] + portals + [(goal, goal)]
    pts = [start]
    apex, L, R = start, start, start
    ai = li = ri = 0
    i = 1
    while i < len(ps):
        l, r = ps[i]
        if _orient(apex, R, r) >= 0:                      # 右边界收紧
            if apex == R or _orient(apex, L, r) < 0:
                R, ri = r, i
            else:                                         # 越过左边界：左端点成为新拐点
                pts.append(L)
                apex, ai = L, li
                L = R = apex
                li = ri = ai
                i = ai + 1
                continue
        if _orient(apex, L, l) <= 0:                      # 左边界收紧
            if apex == L or _orient(apex, R, l) > 0:
                L, li = l, i
            else:
                pts.append(R)
                apex, ai = R, ri
                L = R = apex
                li = ri = ai
                i = ai + 1
                continue
        i += 1
    if pts[-1] != goal:
        pts.append(goal)
    out = [pts[0]]
    for p in pts[1:]:
        if p != out[-1]:
            out.append(p)
    return out


def path_length(start, pts):
    total, prev = 0.0, start
    for p in pts:
        total += math.dist(prev, p)
        prev = p
    return total
