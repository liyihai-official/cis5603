"""世界与每 loop 的更新。规则全部来自实测（见笔记"复现用的推挤规则汇总"）：

1. 移动：沿路点以满速前进（实测加速度可忽略），每 REPLAN_EVERY 个 loop 重新寻路（真实地形上若还在上次 A* 的走廊里，
   只重跑漏斗：CORRIDOR_REUSE）
2. 碰撞（每 loop 松弛 RELAX_ITERS 轮）：
   - 两个移动单位、方向不同（迎面 / 交叉）：垂直于相对速度方向侧滑，直到横向间距 = 半径和；位移按速度平方分配
     （实测：迎面 1v1 前进速度不变，只发生侧滑；分担比例 k≈2.27，取 2）
   - 两个移动单位、同向（夹角余弦 ≥ SAME_DIR_COS）：沿连心线分开，后面的多承担一些（SAME_DIR_REAR）。
     原来同向也用"垂直于相对速度"侧滑，并排汇合时相对速度是横向的，侧滑就变成了一前一后，整组挤成一路纵队；
     实测 SC2 的群体是 2 路左右的密集队伍
   - 移动单位之间也允许 1/16 重叠（MOVER_SLOP，实测行进中最近邻距离稳定在 0.69）
   - 移动 vs 闲置友军：闲置方让开（沿连心线），但每 loop 最多让开自己的速度那么多
     （实测被推的陆战队员以约自身速度 2.2 移动），让不完的部分由移动方承担
   - 移动 vs Hold 友军：移动方 AlliedPushPriority 严格更高 → Hold 方承担；否则移动方承担
   - 移动 vs 敌军（闲置或 Hold）：移动方承担（敌军不让）；被闲置敌军挡住累计 ENEMY_WAIT 个 loop 就原地站定、不再走
   - 两个静止单位：闲置之间各一半；Hold 不动
   - 接触容差：移动方 vs 推不动的单位、单位 vs 地形墙，都允许 1/16 的重叠（水晶塔矩形不允许）；
     后面有同向单位顶着时再多 1/16（PRESS_SLOP）
3. 汇聚到同一点的群体：碰到同一指令里已到达的单位、且离终点 ≤ ARRIVAL_K·r·√N + r，就算到达；
   到达后停下的单位被推开不走回去（ARRIVED_RETURN）
4. 卡住：离终点的最好距离 GIVE_UP_LOOPS 个 loop 没有进步 PROGRESS_EPS，就放弃（变闲置）
5. 被推开的静止单位：连续 RETURN_DELAY 个 loop 没被推、且离原位 > RETURN_DIST → 自己走回原位；
   ≤ RETURN_DIST 的小幅位移不回（原位更新为当前位置）
6. 群体移动：目标在包围盒外且包围盒（含单位半径）最长边 ≤ FORMATION_MAX_SIDE → 保持阵型（各自去 目标+偏移），否则汇聚
7. 看路：前方 LOOKAHEAD 内有推不动的单位挡在路线上，就朝它旁边的空隙走（不查寻路网；绕的方向第一次决定后保持，
   最多迭代 LOOKAHEAD_ITERS 次绕开相邻的阻挡者）；真被堵住 DETOUR_FLIP 个 loop 就换另一侧

8. 锁定与走开：自己不在走的单位站定 FLEE_DELAY 个 loop 后锁定边缘距离 ACQUIRE_RANGE 内最近的敌军；
   被锁定的若是没有武器的闲置单位（未钻地的寡妇雷），就从锁定者正背向走 FLEE_DIST 格，仍被锁定就再走一段

确定性：单位按 id 固定顺序处理，只用 + - * / sqrt。
"""

import math
import operator

from .pathing import Pathfinder

IDLE, MOVE, HOLD, RETURN = "idle", "move", "hold", "return"
LOOPS_PER_GAME_SECOND = 16
FORMATION_MAX_SIDE = 6.0   # 含半径的包围盒最长边（小狗 5.95 保持 / 6.05 汇聚，蟑螂 6.0 保持 / 6.2 汇聚）
LOOKAHEAD = 2.5
LOOKAHEAD_ITERS = 6
DETOUR_TIE = 0.5           # 两侧绕行路程差小于这个值，就往自己已经偏向的一侧绕
RETURN_DIST = 1.1
RETURN_DELAY = 2
GIVE_UP_LOOPS = 260
PROGRESS_EPS = 0.25
REPLAN_EVERY = 8
RELAX_ITERS = 3
HARD_ITERS = 4
SPEED_EXP = 2          # 避让分担 ∝ 速度^SPEED_EXP
# 接触容差（实测）：单个单位顶着推不动的单位时，圆心距离停在 半径和 − 1/16（26 组挤 Hold 全部如此）；
# 小狗贴地形斜墙时离墙线 0.315~0.323 ≈ 半径 0.375 − 1/16。没有这个容差，真实地图窄口两端"狂热者和墙之间"的缝
# 在模拟里比 SC2 窄约 0.1，小狗挤不过去（Hold 堵口误差 2.88 → 0.75）。
# 水晶塔（平地的矩形障碍）不加容差：加了以后挤 Hold 场景变差（0.32 → 0.43）。
# 被后面的同向单位顶着时再多压进 PRESS_SLOP（实测拥挤时最多压进 0.12~0.17）：窄口里正需要压进 0.117 的那一侧要靠它。
WALL_SLOP = 1.0 / 16
RECT_SLOP = 0.0
HOLD_SLOP = 1.0 / 16
SAME_DIR_COS = 0.4     # 两个移动单位本 loop 位移方向夹角余弦 ≥ 这个值算"同向"（None = 关闭）
PRESS_SLOP = 1.0 / 16  # 后面有同向单位顶着时，对推不动的单位再多的容差
SAME_DIR_REAR = 0.5    # 同向时推挤分配偏向后面单位的程度：1 = 正后方的全由后面承担，0 = 各一半
MOVER_SLOP = 1.0 / 16  # 两个移动单位之间的容差
ARRIVED_RETURN = False  # 移动指令到达后停下的单位，被推开后要不要走回停下的位置（实测 48 只汇聚：被推开中位 2.4，只有 3~9 只走回）
DETOUR_FLIP = 16       # 绕行时连续这么多 loop 没进展就换另一侧绕（0 = 不换）
ARRIVAL_K = 1.2      # 汇聚到达半径 = ARRIVAL_K · r · √N + r（实测 48 只小狗最后挤成半径 ≈3.5 的圆，原来的 2 太大）
# 闲置敌军走开（实测见笔记"闲置敌军走开"）：任何单位自己不在走（闲置 / Hold；被推不算动）FLEE_DELAY 个 loop 后，
# 锁定 ACQUIRE_RANGE 内最近的敌方单位（一次一个；目标超出 KEEP_RANGE 或自己开始走才放开）。被锁定的若是没有武器的
# 闲置单位，就接到一条真正的移动指令：从锁定者正背向走 FLEE_DIST 格（满速、每段正好 5.00），到了就停、不回原位；
# 走完时仍被锁定就沿同一方向再走一段。13 段实测的方向和"背向锁定者"的误差都 < 0.01°。
# 走过身边的敌军（不站定）、友军都不会触发。
FLEE_DIST = 5.0
# 距离按边缘算（圆心距 − 两者半径和；高阶圣堂 + 寡妇雷 = 0.875）。实测圆心距：
#   开始锁定：4 / 6 / 6.71 / 6.83 会，7.0 / 8 不会 → 边缘 6.0
#   保持锁定（走完一段还接着走）：7.03 会，7.15 / 7.69 不会 → 边缘 6.16~6.28 之间，取 6.2
ACQUIRE_RANGE = 6.0
KEEP_RANGE = 6.2
FLEE_DELAY = 10        # 实测站定 10~12 loop 后（拥挤中第一次 4~5 loop）
# 被闲置敌军挡住的移动单位：接触累计 ENEMY_WAIT 个 loop 后就不再挤、原地站定（之后不再继续走，即使路通了），
# 站定后照常锁定 → 敌方寡妇雷走开。实测站定在接触后 115~145 loop，之后一直不动，50~100 loop 后才报告闲置；
# 被 Hold 敌军 / Hold 友军挡住时不会这样，一直挤到放弃（410~440 loop）。
ENEMY_WAIT = 130
ENEMY_WAIT_GAP = 8     # 接触中断超过这么多 loop，累计清零
PAIR_MARGIN = 1.0      # 空间网格的余量（只影响速度，不影响结果）
# 走廊式重算（真实地形）：定期重算时若单位还在上次 A* 的三角形走廊里，只对剩下的边重跑漏斗，不跑 A*；
# 被挤出走廊、目标 / 半径 / 地图变了才重跑完整 A*。第一次寻路和原来完全相同
CORRIDOR_REUSE = True
# 候选碰撞对每 loop 只找一次、7 轮共用（余量放大到 SHARED_MARGIN，单位移动过多时当场重找；结果逐位不变）
SHARE_PAIRS = True
SHARED_MARGIN = 1.5
# 静止单位休眠：两个"睡着"的单位（静止、不和谁重叠、附近没有移动单位）之间的候选对不检查；某一轮里睡着的单位被推动了，
# 就恢复这一轮的改动、用完整列表按原顺序重做（结果逐位不变）。另外三项同样逐位不变的加速：
#   候选对跨 loop 复用（单位离建表位置都不超过 (SHARED_MARGIN − PAIR_MARGIN)/2 就不重找）、
#   不接触的单位对在循环里先判距离跳过、地形推出按位置记忆化（上次在这个位置推出时没动，就跳过）
SLEEP = True
PAIRS_ACROSS_LOOPS = True
STATIC_MEMO = True
INLINE_SKIP = True


class Unit:
    def __init__(self, uid, tag, utype, owner, x, y, radius=None):
        self.id, self.tag, self.type, self.owner = uid, tag, utype, owner
        self.x, self.y = x, y
        self.r = radius if radius is not None else utype.radius
        self.v = utype.speed / LOOPS_PER_GAME_SECOND
        self.pp = utype.allied_pp
        self.state = IDLE
        self.base_state = IDLE      # RETURN 结束后回到的状态（闲置或 Hold）
        self.goal = None
        self.path = []
        self.cmd = None
        self.converge = False
        self.home = (x, y)
        self.leash = True           # 被推开后会不会走回原位（移动指令到达后停下的单位不会，见 ARRIVED_RETURN）
        self.pushed = False
        self.pressed = False        # 本 loop 后面有同向的移动单位顶着（对推不动的单位多 PRESS_SLOP 容差）
        self.budget = 0.0        # 本 loop 还能被推开多远（= 自身速度）
        self.unpushed = 0
        self.best = math.inf
        self.stuck = 0
        self.since_plan = 0
        self.dx = self.dy = 0.0
        self.px, self.py = x, y      # 本 loop 开始时的位置（防穿透用）
        self.detour_side = None      # 看路绕行时选定的方向（+1 左 / -1 右），前方畅通后清空
        self.moved = 0.0             # 上个 loop 实际移动的距离
        self.blocked = 0             # 绕行时连续几乎没动的 loop 数
        self.still = 0               # 连续站定的 loop 数
        self.eblock = False          # 本 loop 顶着闲置的敌军
        self.ewait = 0               # 被闲置敌军挡住的累计 loop 数
        self.ewait_gap = 0
        self.acq = 0                 # 站定且没有目标，已经多少 loop
        self.target = None           # 锁定的敌方单位
        self.ax = self.ay = None     # 候选对建表时的位置
        self.sx = self.sy = None     # 上次地形推出时没动的位置（记忆化）
        self.awake = True            # 休眠分类：醒着
        self.rx = self.ry = None     # 休眠分类时的位置
        self.corridor = None         # 上次完整 A* 的三角形走廊（真实地形）
        self.corridor_key = None     # (终点, 半径, 地图版本)：任何一项变了走廊就作废
        self.flee_src = None         # 正在躲的锁定者（这一段走完时仍被它锁定，就沿同一方向再走一段）
        self.flee_dir = None

    @property
    def moving(self):
        return self.state in (MOVE, RETURN)


_ID = operator.attrgetter("id")


def _dist(ax, ay, bx, by):
    return math.sqrt((ax - bx) * (ax - bx) + (ay - by) * (ay - by))


class World:
    def __init__(self, units, rects, bounds, terrain=None):
        """terrain：sim.terrain.Terrain（真实地图的 CDT 导航网格）；None 时用平地 + 矩形障碍的可见图。"""
        self.units = sorted(units, key=lambda u: u.id)
        self.rects = list(rects)
        self.bounds = bounds
        self.terrain = terrain
        if terrain is not None:
            if self.rects:
                terrain.set_rects(self.rects)
            self.pf = terrain
        else:
            self.pf = Pathfinder(self.rects, bounds)
        self.loop = 0
        self._cmd = 0
        self.groups = {}
        self.pair_rebuilds = 0      # 共用候选对因单位移动过多而重找的次数（统计用）
        self.sleep_rollbacks = 0    # 睡着的单位被推动、整轮恢复重做的次数（统计用）
        self._plist = None          # 跨 loop 复用的候选对 [(a, b, 半径和²)]
        self._cls = None            # 休眠分类的缓存

    # ---------- 指令 ----------
    def move(self, units, target):
        units = sorted(units, key=lambda u: u.id)
        self._cmd += 1
        tx, ty = target
        xs, ys = [u.x for u in units], [u.y for u in units]
        x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        inside = x0 <= tx <= x1 and y0 <= ty <= y1
        ox0 = min(u.x - u.r for u in units)
        ox1 = max(u.x + u.r for u in units)
        oy0 = min(u.y - u.r for u in units)
        oy1 = max(u.y + u.r for u in units)
        formation = len(units) > 1 and not inside and max(ox1 - ox0, oy1 - oy0) <= FORMATION_MAX_SIDE
        for u in units:
            u.goal = (tx + u.x - cx, ty + u.y - cy) if formation else (tx, ty)
            u.converge = len(units) > 1 and not formation
            u.state, u.base_state = MOVE, IDLE
            u.path, u.since_plan = [], 0
            u.cmd, u.best, u.stuck = self._cmd, math.inf, 0
            u.detour_side = u.flee_src = None
        self.groups[self._cmd] = units
        return formation

    def hold(self, units):
        for u in units:
            u.state = u.base_state = HOLD
            u.goal, u.path, u.home = None, [], (u.x, u.y)
            u.detour_side = u.flee_src = None
            u.leash = True

    def stop(self, units):
        for u in units:
            u.state = u.base_state = IDLE
            u.goal, u.path, u.home = None, [], (u.x, u.y)
            u.detour_side = u.flee_src = None
            u.leash = True

    # ---------- 动态编辑（交互沙盒用）----------
    def add_unit(self, utype, owner, x, y):
        uid = (self.units[-1].id + 1) if self.units else 0
        if self.terrain is not None:
            x, y = self.terrain.walkable_point(x, y)
        u = Unit(uid, f"u{uid}", utype, owner, x, y)
        self.units.append(u)   # id 递增，列表保持有序
        self._static(u)
        self._plist = self._cls = None
        return u

    def remove_units(self, units):
        dead = {u.id for u in units}
        self.units = [u for u in self.units if u.id not in dead]
        self._plist = self._cls = None
        for k in list(self.groups):
            self.groups[k] = [u for u in self.groups[k] if u.id not in dead]

    def set_rects(self, rects):
        self.rects = list(rects)
        if self.terrain is not None:
            self.terrain.set_rects(self.rects)
        else:
            self.pf = Pathfinder(self.rects, self.bounds)
        for u in self.units:
            u.path = []          # 障碍变了，所有人下个 loop 重新寻路
            u.sx = u.sy = None   # 地形推出的记忆作废
            self._static(u)
        self._cls = None

    # ---------- 每 loop 更新 ----------
    # ---------- 空间网格（只查附近的单位；遍历顺序仍按 id，结果和逐对检查逐位相同）----------
    def _build_grid(self, units=None, margin=PAIR_MARGIN):
        """格子边长 = 2·最大半径 + 余量，这样找接触对只需看 3×3 个格子。"""
        units = self.units if units is None else units
        self._maxr = max((u.r for u in self.units), default=0.0)
        cell = self._cell = 2.0 * self._maxr + margin
        g = {}
        for u in units:
            k = (math.floor(u.x / cell), math.floor(u.y / cell))
            u.cell = k
            c = g.get(k)
            if c is None:
                g[k] = [u]
            else:
                c.append(u)
        self._grid = g

    def _near(self, x, y, rad):
        """网格里离 (x, y) 可能在 rad 以内的单位（按 id 排序；只按格子筛，调用方自己精确判断）。"""
        g, cell = self._grid, self._cell
        x0, x1 = math.floor((x - rad) / cell), math.floor((x + rad) / cell)
        y0, y1 = math.floor((y - rad) / cell), math.floor((y + rad) / cell)
        out = []
        for cx in range(x0, x1 + 1):
            for cy in range(y0, y1 + 1):
                c = g.get((cx, cy))
                if c:
                    out.extend(c)
        if len(out) > 1 and (x1 > x0 or y1 > y0):
            out.sort(key=_ID)
        return out

    def _pairs(self, margin=PAIR_MARGIN):
        """可能接触的单位对（圆心距 < 半径和 + margin），按 (i, j) 的原顺序。同时记下每个单位建表时的位置。"""
        self._build_grid(margin=margin)
        g, out, M = self._grid, [], margin
        for a in self.units:
            a.ax, a.ay = a.x, a.y
            cx, cy = a.cell
            ax, ay, ar, aid = a.x, a.y, a.r + M, a.id
            cand = []
            for k in ((cx - 1, cy - 1), (cx - 1, cy), (cx - 1, cy + 1), (cx, cy - 1), (cx, cy),
                      (cx, cy + 1), (cx + 1, cy - 1), (cx + 1, cy), (cx + 1, cy + 1)):
                c = g.get(k)
                if c is None:
                    continue
                for b in c:
                    if b.id > aid:
                        R = ar + b.r
                        dx, dy = ax - b.x, ay - b.y
                        if dx * dx + dy * dy < R * R:
                            cand.append(b)
            if cand:
                if len(cand) > 1:
                    cand.sort(key=_ID)
                for b in cand:
                    R = a.r + b.r             # 和 _resolve 里的半径和同样算法，平方后逐位相同
                    out.append((a, b, R * R))
        return out

    def _shared_pairs(self, pairs):
        """这一轮用的候选对，返回 (列表, 是否新建)。SHARE_PAIRS 关：每轮重找（余量 PAIR_MARGIN）。
        开：沿用上一份（同一 loop 的前几轮，PAIRS_ACROSS_LOOPS 时也包括以前的 loop），余量 SHARED_MARGIN；
        任一单位离建表时的位置超过 (SHARED_MARGIN − PAIR_MARGIN) / 2 就重找。这样每轮开始时，共用列表一定包含
        "每轮重找"会找到的全部单位对（建表时距离 ≤ 现在距离 + 两者移动之和 < 现在距离 + SHARED − PAIR），
        多出来的单位对不接触，_resolve 直接返回，没有副作用 —— 结果逐位相同。"""
        if not SHARE_PAIRS:
            return self._pairs(), True
        if pairs is not None:
            lim = (SHARED_MARGIN - PAIR_MARGIN) * 0.5
            lim2 = lim * lim
            for u in self.units:
                dx, dy = u.x - u.ax, u.y - u.ay
                if dx * dx + dy * dy > lim2:
                    break
            else:
                return pairs, False
            self.pair_rebuilds += 1
        return self._pairs(SHARED_MARGIN), True

    def _run_pairs(self, pairs, hard):
        """按顺序处理单位对；不接触的先跳过（和 _resolve 第一行的判断完全相同，省掉函数调用）。"""
        resolve = self._resolve
        if not INLINE_SKIP:
            for a, b, _ in pairs:
                resolve(a, b, hard)
            return
        for a, b, R2 in pairs:
            dx, dy = a.x - b.x, a.y - b.y
            if dx * dx + dy * dy < R2:
                resolve(a, b, hard)

    def _classify(self, pairs):
        """休眠分类。醒着 = 在移动、或和移动单位是候选邻居、或和谁重叠。两个睡着的单位之间的候选对是"冷"的：
        它们都不动、互不重叠，处理了也什么都不做。返回 (热列表, 热列表涉及的睡着单位, 全部睡着单位)；
        没有冷对时返回 None。分类只影响速度：分错了由 step 里的恢复重做兜底，结果不变。"""
        U = self.units
        nmov = 0
        for u in U:
            u.awake = u.moving
            if u.awake:
                nmov += 1
        moving = nmov > 0
        if nmov * 2 > len(U):
            # 一半以上在走：可睡的单位很少，分类和恢复重做的开销划不来，不休眠
            self._cls = None
            for u in U:
                u.awake = True
            return None
        # 缓存：同一份候选对、前后都没有移动单位、所有单位都没动过 → 分类不变
        c = self._cls
        if c is not None and c[0] is pairs and not moving and not c[1]:
            for u in U:
                if u.x != u.rx or u.y != u.ry:
                    break
            else:
                for u in c[4]:
                    u.awake = True
                return c[3]
        for a, b, R2 in pairs:      # 第一层：移动单位的候选邻居、互相重叠的单位（只看状态和位置，和扫描顺序无关）
            if a.moving or b.moving:
                a.awake = b.awake = True
            else:
                dx, dy = a.x - b.x, a.y - b.y
                if dx * dx + dy * dy < R2:
                    a.awake = b.awake = True
        if moving:
            # 第二层：第一层的邻居也醒着。离移动单位很近的停止单位常被连带推动，判成睡着只会频繁触发恢复重做
            first = {u.id for u in U if u.awake}
            for a, b, _ in pairs:
                if a.id in first or b.id in first:
                    a.awake = b.awake = True
        hot = [p for p in pairs if p[0].awake or p[1].awake]
        asleep = [u for u in U if not u.awake]
        for u in U:
            u.rx, u.ry = u.x, u.y
        if len(hot) == len(pairs) or not asleep:
            res = None
        else:
            seen = set()
            edge = []
            for a, b, _ in hot:
                for u in (a, b):
                    if not u.awake and u.id not in seen:
                        seen.add(u.id)
                        edge.append(u)
            ends = {}
            for a, b, _ in hot:
                ends[a.id] = a
                ends[b.id] = b
            res = (hot, edge, asleep, list(ends.values()))
        self._cls = (pairs, moving, None, res, [u for u in U if u.awake])
        return res

    def _static_memo(self, u):
        """地形 / 矩形 / 边界推出只取决于位置：上次在这个位置推出时没动，就跳过（结果逐位相同）。"""
        if STATIC_MEMO and u.x == u.sx and u.y == u.sy:
            return
        x, y = u.x, u.y
        self._static(u)
        if u.x == x and u.y == y:
            u.sx, u.sy = x, y

    def step(self):
        self.loop += 1
        U = self.units
        # 看路只关心静止单位，它们在这个阶段不动；本阶段刚到达而变静止的单位记在 _new_static 里另外补上
        self._build_grid([u for u in U if not u.moving])
        self._new_static = []
        for u in U:
            u.pushed = False
            u.pressed = False
            u.eblock = False
            u.budget = u.v
            u.dx = u.dy = 0.0
            u.moved = _dist(u.x, u.y, u.px, u.py)
            u.px, u.py = u.x, u.y
            if u.moving:
                self._advance(u)
        # RELAX_ITERS 轮松弛 + HARD_ITERS 轮硬约束（推不动的接触：Hold / 敌军 / 让路额度用完，最后单独解几轮，
        # 防止被后面的单位挤穿）。候选对各轮共用（SHARE_PAIRS，见 _shared_pairs）；睡着的单位之间不检查（SLEEP）
        pairs = self._plist if (SHARE_PAIRS and PAIRS_ACROSS_LOOPS) else None
        cls = None
        for k in range(RELAX_ITERS + HARD_ITERS):
            pairs, rebuilt = self._shared_pairs(pairs)
            hard = k >= RELAX_ITERS
            if SLEEP and SHARE_PAIRS and (k == 0 or rebuilt):
                cls = self._classify(pairs)
            if cls is not None:
                hot, edge, asleep, ends = cls
                # 只有热列表涉及的单位会在这一轮被改动：先存下它们的状态，以便恢复
                snap = [(u, u.x, u.y, u.budget, u.pushed, u.pressed, u.eblock) for u in ends]
                self._run_pairs(hot, hard)
                for u in edge:
                    if u.x != u.rx or u.y != u.ry:
                        # 睡着的单位被醒着的邻居推动了：它和其他睡着单位的冷对可能接触了，
                        # 恢复这一轮、用完整列表按原顺序重做，这个 loop 剩下的轮次都不再休眠
                        for v, x, y, bud, pu, pr, eb in snap:
                            v.x, v.y, v.budget, v.pushed, v.pressed, v.eblock = x, y, bud, pu, pr, eb
                        self._run_pairs(pairs, hard)
                        self.sleep_rollbacks += 1
                        cls = None
                        break
            else:
                self._run_pairs(pairs, hard)
            for u in U:
                self._static_memo(u)
            if cls is not None:
                for u in cls[2]:
                    if u.x != u.rx or u.y != u.ry:      # 推出时睡着的单位动了：剩下的轮次不再休眠
                        cls = None
                        break
        self._plist = pairs if SHARE_PAIRS else None
        self._build_grid()        # 之后位置不再变：到达判定、锁定都用这一份
        self._arrival_chain()
        self._progress()
        self._return_home()
        self._acquire()

    def _advance(self, u):
        if not u.path or u.since_plan >= REPLAN_EVERY:
            p = None
            t = self.terrain
            if (CORRIDOR_REUSE and t is not None and u.path and u.corridor is not None
                    and u.corridor_key == (u.goal, u.r, t.version)):
                p = t.repath(u.corridor, (u.x, u.y))       # 还在走廊里：只重跑漏斗
            if p is None:
                if t is not None:
                    p, u.corridor = t.path_corridor((u.x, u.y), u.goal, u.r)
                else:
                    p, u.corridor = self.pf.path((u.x, u.y), u.goal, u.r), None
                if p:
                    u.corridor_key = (p[-1], u.r, t.version if t is not None else 0)
            if not p:                       # 不可达：原地停下
                self._arrive(u)
                return
            u.path = p
            u.goal = p[-1]                  # 地形寻路可能把点在悬崖上的终点挪到最近的可走处
            u.since_plan = 0
        u.since_plan += 1
        if u.detour_side is None:
            # 第一次遇到挡路：两侧都试一下，选总路程短的一侧，之后保持
            opts = []
            for s in (1.0, -1.0):
                c = self._look_ahead(u, s)
                if c is None:
                    break
                gx, gy = u.path[0]
                opts.append((_dist(u.x, u.y, *c) + _dist(c[0], c[1], gx, gy), s, c))
            if not opts:
                detour, u.detour_side = None, None
            else:
                # 试过"两侧差不多长时往自己偏向的一侧绕"（_preferred_side）：Hold 窄口的通过数没有改善，
                # 平地绕 Hold 方阵反而变差（0.21→0.34），所以仍取最短的一侧（并列时取先试的左侧）
                best = min(opts, key=lambda o: o[0])
                detour, u.detour_side = best[2], best[1]
        else:
            # 绕行时真被堵住（上个 loop 几乎没动）累计 DETOUR_FLIP 个 loop：换另一侧试试。走向另一侧的路上不累计
            u.blocked = u.blocked + 1 if u.moved < 0.3 * u.v else 0
            if DETOUR_FLIP and u.blocked >= DETOUR_FLIP:
                u.detour_side, u.blocked = -u.detour_side, 0
            detour = self._look_ahead(u, u.detour_side)
            if detour is None:
                u.detour_side = None
        if detour is not None:
            # 朝空隙走一步；不弹出真正的路点
            dx, dy = detour[0] - u.x, detour[1] - u.y
            dl = math.sqrt(dx * dx + dy * dy)
            if dl > 1e-9:
                s = min(u.v, dl) / dl
                u.dx, u.dy = dx * s, dy * s
                u.x += u.dx
                u.y += u.dy
            return
        budget, x, y = u.v, u.x, u.y
        while budget > 0.0 and u.path:
            wx, wy = u.path[0]
            d = _dist(x, y, wx, wy)
            if d <= budget:
                x, y, budget = wx, wy, budget - d
                u.path.pop(0)
            else:
                x += (wx - x) / d * budget
                y += (wy - y) / d * budget
                budget = 0.0
        u.dx, u.dy = x - u.x, y - u.y
        u.x, u.y = x, y
        if not u.path:
            self._arrive(u)

    def _blocks(self, u, o):
        """o 是否是 u 推不动的静止单位。"""
        if o is u or o.moving:
            return False
        if o.owner != u.owner:
            return True
        return o.state == HOLD and u.pp <= o.pp

    def _preferred_side(self, u):
        """单位相对挡路者在路线左侧还是右侧：返回 +1（往左绕）或 -1（往右绕）。正对时固定往左。"""
        tx, ty = u.path[0]
        dx, dy = tx - u.x, ty - u.y
        L = math.sqrt(dx * dx + dy * dy) or 1.0
        ux, uy = dx / L, dy / L
        hit = None
        for o in self.units:
            if self._blocks(u, o):
                wx, wy = o.x - u.x, o.y - u.y
                t = wx * ux + wy * uy
                lat = wx * -uy + wy * ux
                if 0.0 < t <= LOOKAHEAD + o.r and abs(lat) < u.r + o.r and (hit is None or t < hit[0]):
                    hit = (t, lat)
        if hit is None:
            return 1.0
        return -1.0 if hit[1] > 0.0 else 1.0   # 挡路者在左边 → 往右绕

    def _look_ahead(self, u, side):
        """前方 LOOKAHEAD 内若有推不动的单位挡路，返回往 side 一侧绕到它旁边的点；否则 None。"""
        tx, ty = u.path[0]
        cand = None
        # 挡路者离 u 不超过 √((LOOKAHEAD+r)² + (u.r+r)²) < LOOKAHEAD + u.r + 2r；再加本阶段别的单位可能走过的余量
        near = self._near(u.x, u.y, LOOKAHEAD + u.r + 2 * self._maxr + PAIR_MARGIN)
        if self._new_static:
            near = sorted(near + self._new_static, key=_ID)
        for _ in range(LOOKAHEAD_ITERS):
            dx, dy = tx - u.x, ty - u.y
            L = math.sqrt(dx * dx + dy * dy)
            if L < 1e-9:
                return cand
            ux, uy = dx / L, dy / L
            reach = min(L, LOOKAHEAD)
            hit, best_t = None, math.inf
            for o in near:
                if not self._blocks(u, o):
                    continue
                wx, wy = o.x - u.x, o.y - u.y
                t = wx * ux + wy * uy
                if t <= 0.0 or t > reach + o.r:
                    continue
                lat = wx * -uy + wy * ux
                if abs(lat) < u.r + o.r and t < best_t:
                    hit, best_t, hit_lat = o, t, lat
            if hit is None:
                return cand
            nx, ny = -uy * side, ux * side
            gap = u.r + hit.r + 0.05
            tx, ty = hit.x + nx * gap, hit.y + ny * gap
            cand = (tx, ty)
        return cand

    def _arrive(self, u):
        self._new_static.append(u)     # 只在 _advance 里调用：本 loop 之后的单位看路时它已经是静止的
        if u.state == RETURN:
            u.state = u.base_state
        else:
            u.state = u.base_state = IDLE
            u.home = (u.x, u.y)
            u.leash = ARRIVED_RETURN
        u.goal, u.path = None, []
        u.unpushed = 0

    # ---------- 碰撞 ----------
    def _resolve(self, a, b, hard_only=False):
        dx, dy = a.x - b.x, a.y - b.y
        R = a.r + b.r
        d2 = dx * dx + dy * dy
        if d2 >= R * R:
            return
        d = math.sqrt(d2)
        am, bm = a.moving, b.moving
        if hard_only:
            # 只处理"移动方 vs 推不动的静止方"
            if am == bm:
                return
            mover, other = (a, b) if am else (b, a)
            ally = mover.owner == other.owner
            if ally and (other.state == IDLE and other.budget > 0.0 or
                         other.state == HOLD and mover.pp > other.pp):
                return
            self._push_out(mover, other, R - self._slop(mover))
            return
        if am and bm:
            R -= MOVER_SLOP              # 移动单位之间也允许 1/16 重叠（实测行进中最近邻距离 0.69 = 0.75 − 1/16）
            if d >= R:
                return
            if SAME_DIR_COS is not None:
                la = math.sqrt(a.dx * a.dx + a.dy * a.dy)
                lb = math.sqrt(b.dx * b.dx + b.dy * b.dy)
                if la > 1e-9 and lb > 1e-9 and (a.dx * b.dx + a.dy * b.dy) >= SAME_DIR_COS * la * lb:
                    # 同向而行：沿连心线分开。并排时横向推开（各走各的道），前后时全由后面的承担（跟随、不超车）
                    hx, hy = a.dx / la + b.dx / lb, a.dy / la + b.dy / lb
                    hl = math.sqrt(hx * hx + hy * hy)
                    f = ((dx * hx + dy * hy) / (d * hl)) if d > 1e-9 and hl > 1e-9 else 0.0
                    if f > 0.0:
                        a.pressed = True       # a 在前、被 b 顶着
                    elif f < 0.0:
                        b.pressed = True
                    self._push(a, b, dx, dy, d, R, 0.5 - 0.5 * f * SAME_DIR_REAR)
                    return
            pa, pb = a.v * a.v, b.v * b.v      # v^SPEED_EXP（SPEED_EXP = 2）；不用 **，它调用 C 库 pow
            wa = pa / (pa + pb)
            rvx, rvy = a.dx - b.dx, a.dy - b.dy
            rl = math.sqrt(rvx * rvx + rvy * rvy)
            if rl > 1e-9:
                nx, ny = -rvy / rl, rvx / rl
                lat = dx * nx + dy * ny
                if lat < 0.0:
                    nx, ny, lat = -nx, -ny, -lat
                # 每次最多侧滑当前重叠深度那么多：迎面时随着距离缩短分几个 loop 完成（实测约 4 loop），
                # 也避免拥挤时一次侧滑过大把单位"弹穿"Hold 单位
                need = min(R - lat, R - d)
                a.x += nx * need * wa
                a.y += ny * need * wa
                b.x -= nx * need * (1.0 - wa)
                b.y -= ny * need * (1.0 - wa)
                return
            self._push(a, b, dx, dy, d, R, wa)
            return
        if not am and not bm:
            if a.state == HOLD and b.state == HOLD:
                return
            wa = 0.0 if a.state == HOLD else (1.0 if b.state == HOLD else 0.5)
            self._push(a, b, dx, dy, d, R, wa)
            return
        mover, other = (a, b) if am else (b, a)
        ally = mover.owner == other.owner
        other_yields = ally and (other.state == IDLE or (other.state == HOLD and mover.pp > other.pp))
        if not other_yields:
            if not ally and other.state == IDLE:
                mover.eblock = True
            self._push_out(mover, other, R - self._slop(mover))
            return
        # 让路方每 loop 最多让开自身速度那么多，剩下的由移动方承担
        ov = R - d
        give = min(ov, other.budget)
        other.budget -= give
        w_other = give / ov if ov > 0.0 else 1.0
        self._push(a, b, dx, dy, d, R, (1.0 - w_other) if am else w_other)

    @staticmethod
    def _slop(mover):
        return HOLD_SLOP + (PRESS_SLOP if mover.pressed else 0.0)

    @staticmethod
    def _push_out(mover, other, R):
        """把移动方推出推不动的单位（R = 半径和 − 容差）：方向取"本 loop 开始时它在哪一侧"，不会被挤穿到另一侧。
        沿方向 n 走 t，使 |p + n·t − o| = R：t = −(w·n) + sqrt((w·n)² − |w|² + R²)，w = p − o。"""
        wx, wy = mover.x - other.x, mover.y - other.y
        if wx * wx + wy * wy >= R * R:
            return
        sx, sy = mover.px - other.x, mover.py - other.y
        sl = math.sqrt(sx * sx + sy * sy)
        if sl < 1e-9:
            sx, sy = mover.x - other.x, mover.y - other.y
            sl = math.sqrt(sx * sx + sy * sy)
            if sl < 1e-9:
                sx, sy, sl = 1.0, 0.0, 1.0
        nx, ny = sx / sl, sy / sl
        wx, wy = mover.x - other.x, mover.y - other.y
        wn = wx * nx + wy * ny
        disc = wn * wn - (wx * wx + wy * wy) + R * R
        if disc <= 0.0:
            return
        t = -wn + math.sqrt(disc)
        if t > 0.0:
            mover.x += nx * t
            mover.y += ny * t

    @staticmethod
    def _push(a, b, dx, dy, d, R, wa):
        if d < 1e-9:
            nx, ny = 1.0, 0.0
        else:
            nx, ny = dx / d, dy / d
        ov = R - d
        if wa > 0.0:
            a.x += nx * ov * wa
            a.y += ny * ov * wa
            if not a.moving:
                a.pushed = True
        if wa < 1.0:
            b.x -= nx * ov * (1.0 - wa)
            b.y -= ny * ov * (1.0 - wa)
            if not b.moving:
                b.pushed = True

    def _static(self, u):
        if self.terrain is not None:   # 真实地形：水晶塔已经盖进导航网格，和地形边界一起处理
            self.terrain.push_out(u, WALL_SLOP)
            bx0, by0, bx1, by1 = self.bounds
            u.x = min(max(u.x, bx0 + u.r), bx1 - u.r)
            u.y = min(max(u.y, by0 + u.r), by1 - u.r)
            return
        r = u.r - RECT_SLOP
        for x0, y0, x1, y1 in self.rects:
            cx = min(max(u.x, x0), x1)
            cy = min(max(u.y, y0), y1)
            ddx, ddy = u.x - cx, u.y - cy
            dd = math.sqrt(ddx * ddx + ddy * ddy)
            if dd >= r:
                continue
            if dd > 1e-9:
                u.x += ddx / dd * (r - dd)
                u.y += ddy / dd * (r - dd)
            else:  # 圆心在矩形里：推到最近的边外
                opts = [(u.x - x0, x0 - r, None), (x1 - u.x, x1 + r, None),
                        (u.y - y0, None, y0 - r), (y1 - u.y, None, y1 + r)]
                _, nx, ny = min(opts, key=lambda o: o[0])
                if nx is not None:
                    u.x = nx
                else:
                    u.y = ny
        bx0, by0, bx1, by1 = self.bounds
        u.x = min(max(u.x, bx0 + u.r), bx1 - u.r)
        u.y = min(max(u.y, by0 + u.r), by1 - u.r)

    # ---------- 到达 / 放弃 / 回位 ----------
    def _arrival_chain(self):
        for u in self.units:
            if u.state != MOVE or not u.converge:
                continue
            group = self.groups[u.cmd]
            lim = ARRIVAL_K * u.r * math.sqrt(len(group)) + u.r
            if _dist(u.x, u.y, *u.goal) > lim:
                continue
            for o in self._near(u.x, u.y, u.r + self._maxr + 0.05):   # 只看是否存在，顺序不影响结果
                if o is not u and o.cmd == u.cmd and o.state != MOVE and \
                        _dist(u.x, u.y, o.x, o.y) <= u.r + o.r + 0.05:
                    u.state = u.base_state = IDLE
                    u.home, u.goal, u.path = (u.x, u.y), None, []
                    u.leash = ARRIVED_RETURN
                    break

    def _progress(self):
        for u in self.units:
            if not u.moving:
                u.ewait = u.ewait_gap = 0
                continue
            if u.eblock:
                u.ewait += 1
                u.ewait_gap = 0
            else:
                u.ewait_gap += 1
                if u.ewait_gap > ENEMY_WAIT_GAP:
                    u.ewait = 0
            dg = _dist(u.x, u.y, *u.goal)
            if dg < u.best - PROGRESS_EPS:
                u.best, u.stuck = dg, 0
            else:
                u.stuck += 1
                if u.stuck >= GIVE_UP_LOOPS or (ENEMY_WAIT and u.ewait >= ENEMY_WAIT):
                    returning = u.state == RETURN
                    u.state = u.base_state if returning else IDLE
                    if not returning:
                        u.base_state = IDLE
                    u.home, u.goal, u.path = (u.x, u.y), None, []

    def _acquire(self):
        """站定的单位锁定范围内最近的敌方单位（一次一个）；被锁定的若是没有武器的闲置单位，就从它正背向走开。"""
        for o in self.units:
            o.still = o.still + 1 if not o.moving else 0     # 自己没在走（被推不算动）
            t = o.target
            if t is not None and (o.still == 0 or t.owner == o.owner or
                                  _dist(o.x, o.y, t.x, t.y) - o.r - t.r > KEEP_RANGE):
                o.target, o.acq = None, 0         # 自己动了、或目标出了范围：放开，重新计时
                if t.flee_src is o:
                    t.flee_src = None
                t = None
            if o.still == 0:
                o.acq = 0
                continue
            if t is None:
                o.acq += 1
                if o.acq < FLEE_DELAY:
                    continue
                best, bd = None, ACQUIRE_RANGE
                for u in self._near(o.x, o.y, ACQUIRE_RANGE + o.r + self._maxr):
                    if u.owner != o.owner:
                        d = _dist(o.x, o.y, u.x, u.y) - o.r - u.r
                        if d <= bd:
                            best, bd = u, d
                o.target = t = best
                if t is None:
                    continue
            if t.state == IDLE and t.type.unarmed:
                # 第一次被锁定：背向锁定者；之后（上一段走完时仍在它范围内）沿同一方向再走一段
                if t.flee_src is o and t.flee_dir is not None:
                    fx, fy = t.flee_dir
                else:
                    fx, fy = t.x - o.x, t.y - o.y
                    fl = math.sqrt(fx * fx + fy * fy)
                    fx, fy = (fx / fl, fy / fl) if fl > 1e-9 else (1.0, 0.0)
                t.goal = (t.x + fx * FLEE_DIST, t.y + fy * FLEE_DIST)
                t.state, t.base_state = MOVE, IDLE
                t.path, t.since_plan, t.converge = [], 0, False
                t.best, t.stuck, t.detour_side = math.inf, 0, None
                t.flee_src, t.flee_dir = o, (fx, fy)

    def _return_home(self):
        for u in self.units:
            if u.state not in (IDLE, HOLD):
                continue
            if u.pushed:
                u.unpushed = 0
                continue
            u.unpushed += 1
            if u.unpushed < RETURN_DELAY:
                continue
            if u.leash and _dist(u.x, u.y, *u.home) > RETURN_DIST:
                u.state, u.goal, u.path = RETURN, u.home, []
                u.best, u.stuck = math.inf, 0
            else:
                u.home = (u.x, u.y)
