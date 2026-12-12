r"""
交互沙盒：用复现出来的寻路/推挤规则（sim/）直接操作单位。支持平地和 7 张真实天梯图（CDT 导航网格）。

运行：
    .\.venv\Scripts\python.exe sc2_pathing\sandbox.py
    .\.venv\Scripts\python.exe sc2_pathing\sandbox.py --map ThunderbirdLE

操作：
  左键拖框 / 单击      选择单位（当前操控阵营的）；Shift 追加；双击选同类型
  右键                  移动（自动判断保持阵型 / 汇聚）
  H / S                 原地坚守 / 停止
  Tab                   切换操控阵营（蓝 = 玩家 1，红 = 玩家 2）
  1~9                   选要放置的单位类型（左侧面板也可以点）
  Q                     放单位工具：左键放 1 个，Shift+左键放 3x3 一组
  W                     放水晶塔工具：左键放置（对齐 2x2 网格），右键删除
  E                     删除工具：左键删除单位或水晶塔
  Esc                   回到选择工具
  空格 暂停/继续   .  单步   + / -  调速度
  P 路径   R 状态圈   G 网格   M 导航网格（真实地图）
  F5 清空   F6 2 格缺口墙   F7 4 格缺口墙   F8 Hold 方阵（平地）   F9 切换地图
  鼠标滚轮缩放，中键拖动平移（y 轴向上，和小地图一致）
"""

import argparse
import math
import sys
from pathlib import Path

import numpy as np
import pygame

sys.path.insert(0, str(Path(__file__).resolve().parent))
from sim.units import TYPES  # noqa: E402
from sim.world import HOLD, IDLE, MOVE, RETURN, World  # noqa: E402

FLAT_W, FLAT_H = 48, 32
MAPS = [None, "AcropolisLE", "DiscoBloodbathLE", "EphemeronLE", "ThunderbirdLE", "TritonLE", "WintersGateLE",
        "WorldofSleepersLE"]
LOOPS_PER_SEC = 22.4            # "Faster" 速度
PANEL_W = 230
WIN_W, WIN_H = 1400, 860
SPAWN_TYPES = ["ZERGLING", "MARINE", "ZEALOT", "ROACH", "STALKER", "SIEGETANK", "ULTRALISK", "THOR", "ARCHON",
               "REAPER", "HIGHTEMPLAR", "WIDOWMINE"]
NAMES_ZH = {"ZERGLING": "小狗", "MARINE": "陆战队员", "ZEALOT": "狂热者", "ROACH": "蟑螂", "STALKER": "追猎者",
            "SIEGETANK": "攻城坦克", "ULTRALISK": "雷兽", "THOR": "雷神", "ARCHON": "执政官", "REAPER": "死神",
            "HIGHTEMPLAR": "高阶圣堂", "WIDOWMINE": "寡妇雷"}
OWNER_COL = {1: (70, 140, 255), 2: (235, 75, 70)}
STATE_COL = {MOVE: (255, 255, 255), HOLD: (255, 210, 60), RETURN: (80, 230, 230)}
BG, GRID, WALL = (24, 26, 30), (38, 41, 47), (120, 124, 132)


class Sandbox:
    def __init__(self, map_name=None):
        pygame.init()
        pygame.display.set_caption("SC2 寻路复现沙盒")
        self.screen = pygame.display.set_mode((WIN_W, WIN_H), pygame.RESIZABLE)
        self.font = pygame.font.SysFont("microsoftyahei", 15)
        self.font_big = pygame.font.SysFont("microsoftyahei", 18, bold=True)
        self.clock = pygame.time.Clock()
        self.selected = []
        self.side = 1
        self.spawn_type = "ZERGLING"
        self.tool = "select"
        self.paused = False
        self.speed = 1.0
        self.acc = 0.0
        self.show_path = True
        self.show_debug = True
        self.show_grid = True
        self.show_mesh = False
        self.drag = None
        self.pan = None
        self.msg, self.msg_t = "", 0
        self.last_click = (0, None)
        self.marker = None
        self.load_map(map_name)

    # ---------- 地图 ----------
    def load_map(self, name):
        self.map_name = name
        self.pylons = set()
        self.selected = []
        self._terrain_img = None
        if name is None:
            self.map_w, self.map_h = FLAT_W, FLAT_H
            self.terrain = None
            self.world = World([], [], (0.0, 0.0, float(FLAT_W), float(FLAT_H)))
        else:
            from sim.terrain import Terrain
            self.flash(f"正在载入 {name} 并构建导航网格……")
            if hasattr(self, "world"):   # 从别的地图切过来时先画一帧提示；第一次启动还没有地图可画
                self.draw()
            self.terrain = Terrain.from_map(name)
            self.map_w, self.map_h = self.terrain.w, self.terrain.h
            self.world = World([], [], (0.0, 0.0, float(self.map_w), float(self.map_h)), terrain=self.terrain)
            self._build_terrain_image()
        self.fit_view()
        if name is None:
            self.preset_wall(2)
        else:
            sx, sy = self.terrain.meta["start_locations"][0]
            for i in range(4):
                for j in range(2):
                    self.world.add_unit(TYPES["ZERGLING"], 1, sx + 6 + i * 0.8, sy - 6 + j * 0.8)
            self.world.add_unit(TYPES["ULTRALISK"], 1, sx + 6, sy - 9)
            m = self.terrain.mesh
            self.flash(f"{name}：{len(m.tv)} 个三角形。框选单位，右键点地图另一头；按 M 看导航网格")

    def _build_terrain_image(self):
        W = np.array(self.terrain.W, dtype=bool)
        H = np.asarray(self.terrain.height, dtype=float)
        hn = (H - H.min()) / max(1.0, H.max() - H.min())
        rgb = np.zeros(W.shape + (3,), dtype=np.uint8)
        walk = (60 + 110 * hn)
        rgb[..., 0] = np.where(W, walk * 0.85, 18 + 20 * hn)
        rgb[..., 1] = np.where(W, walk * 0.9, 20 + 20 * hn)
        rgb[..., 2] = np.where(W, walk, 26 + 24 * hn)
        rgb = np.flipud(rgb)                      # 第 0 行是 y=0（下），屏幕上要放在最下面
        self._terrain_base = pygame.surfarray.make_surface(np.transpose(rgb, (1, 0, 2)))
        self._terrain_img = None

    def fit_view(self):
        sw, sh = self.screen.get_size()
        vw, vh = sw - PANEL_W, sh - 120
        self.scale = max(3.0, min(vw / self.map_w, vh / self.map_h) * 0.97)
        self.cam = [self.map_w / 2 - vw / 2 / self.scale, self.map_h / 2 + (vh / 2 + 40) / self.scale]

    # ---------- 坐标（y 轴向上）----------
    def w2s(self, x, y):
        return PANEL_W + (x - self.cam[0]) * self.scale, (self.cam[1] - y) * self.scale

    def s2w(self, sx, sy):
        return (sx - PANEL_W) / self.scale + self.cam[0], self.cam[1] - sy / self.scale

    # ---------- 场景 ----------
    def set_pylons(self):
        self.world.set_rects([(x - 1, y - 1, x + 1, y + 1) for x, y in sorted(self.pylons)])
        if self.terrain is not None:
            self._build_terrain_image()

    def clear(self):
        self.world.remove_units(list(self.world.units))
        self.selected = []
        self.pylons = set()
        self.set_pylons()   # 模拟里的障碍也要清掉，否则会留下看不见的墙

    def preset_wall(self, gap):
        if self.terrain is not None:
            self.flash("这个预设只用于平地（F9 切到平地）")
            return
        self.clear()
        cx, cy = self.map_w // 2, self.map_h // 2
        for s in (-1, 1):
            for j in range(7):
                self.pylons.add((cx, cy + s * (gap // 2 + 1 + 2 * j)))
        self.set_pylons()
        for i in range(4):
            for j in range(2):
                self.world.add_unit(TYPES["ZERGLING"], 1, cx - 12 + i * 0.8, cy - 0.4 + j * 0.8)
        self.flash(f"预设：{gap} 格缺口墙。框选小狗，右键点墙另一边")

    def preset_hold_block(self):
        if self.terrain is not None:
            self.flash("这个预设只用于平地（F9 切到平地）")
            return
        self.clear()
        cx, cy = self.map_w // 2, self.map_h // 2
        hold = [self.world.add_unit(TYPES["MARINE"], 1, cx + (i - 1) * 0.8, cy + (j - 1) * 0.8)
                for i in range(3) for j in range(3)]
        self.world.hold(hold)
        for i in range(4):
            for j in range(2):
                self.world.add_unit(TYPES["ZERGLING"], 1, cx - 10 + i * 0.8, cy - 0.4 + j * 0.8)
        self.world.add_unit(TYPES["ULTRALISK"], 1, cx - 14, cy)
        self.flash("预设：Hold 陆战队员方阵。全选后右键点方阵右边：小狗绕开，雷兽（推挤优先级 1）直接挤过去")

    def flash(self, text):
        self.msg, self.msg_t = text, pygame.time.get_ticks()

    # ---------- 选择与指令 ----------
    def unit_at(self, wx, wy, side=None):
        best = None
        for u in self.world.units:
            if side is not None and u.owner != side:
                continue
            d = math.hypot(u.x - wx, u.y - wy)
            if d <= u.r + 0.15 and (best is None or d < best[0]):
                best = (d, u)
        return best[1] if best else None

    def alive_selected(self):
        ids = {u.id for u in self.world.units}
        self.selected = [u for u in self.selected if u.id in ids and u.owner == self.side]
        return self.selected

    def command_move(self, wx, wy):
        sel = self.alive_selected()
        if not sel:
            return
        formation = self.world.move(sel, (wx, wy))
        if len(sel) > 1:
            self.flash("保持阵型移动" if formation else "汇聚到一点（目标在包围盒内，或阵型太散 > 6.0）")
        self.marker = (wx, wy, pygame.time.get_ticks())

    @staticmethod
    def pylon_cell(wx, wy):
        return int(round(wx)), int(round(wy))

    def pylon_hit(self, wx, wy):
        return next((p for p in sorted(self.pylons) if abs(p[0] - wx) <= 1 and abs(p[1] - wy) <= 1), None)

    # ---------- 事件 ----------
    def handle(self, ev):
        if ev.type == pygame.QUIT:
            return False
        if ev.type == pygame.VIDEORESIZE:
            self.screen = pygame.display.set_mode((ev.w, ev.h), pygame.RESIZABLE)
        if ev.type == pygame.KEYDOWN:
            return self.key(ev)
        if ev.type == pygame.MOUSEWHEEL:
            mx, my = pygame.mouse.get_pos()
            wx, wy = self.s2w(mx, my)
            self.scale = min(80.0, max(2.0, self.scale * (1.15 if ev.y > 0 else 1 / 1.15)))
            self.cam[0] = wx - (mx - PANEL_W) / self.scale
            self.cam[1] = wy + my / self.scale
        if ev.type == pygame.MOUSEBUTTONDOWN:
            mx, my = ev.pos
            if mx < PANEL_W:
                if ev.button == 1:
                    self.panel_click(mx, my)
                return True
            wx, wy = self.s2w(mx, my)
            shift = pygame.key.get_mods() & pygame.KMOD_SHIFT
            if ev.button == 2:
                self.pan = (mx, my, self.cam[0], self.cam[1])
            elif ev.button == 1:
                if self.tool == "select":
                    self.drag = (mx, my)
                elif self.tool == "spawn":
                    n = 3 if shift else 1
                    r = TYPES[self.spawn_type].radius
                    sp = max(0.8, 2 * r + 0.05)
                    for i in range(n):
                        for j in range(n):
                            self.world.add_unit(TYPES[self.spawn_type], self.side,
                                                wx + (i - (n - 1) / 2) * sp, wy + (j - (n - 1) / 2) * sp)
                elif self.tool == "pylon":
                    c = self.pylon_cell(wx, wy)
                    if 1 <= c[0] <= self.map_w - 1 and 1 <= c[1] <= self.map_h - 1:
                        self.pylons.add(c)
                        self.set_pylons()
                elif self.tool == "erase":
                    u = self.unit_at(wx, wy)
                    if u:
                        self.world.remove_units([u])
                    else:
                        hit = self.pylon_hit(wx, wy)
                        if hit:
                            self.pylons.discard(hit)
                            self.set_pylons()
            elif ev.button == 3:
                if self.tool == "pylon":
                    hit = self.pylon_hit(wx, wy)
                    if hit:
                        self.pylons.discard(hit)
                        self.set_pylons()
                else:
                    self.command_move(wx, wy)
        if ev.type == pygame.MOUSEBUTTONUP:
            if ev.button == 2:
                self.pan = None
            if ev.button == 1 and self.drag is not None:
                self.finish_select(ev.pos)
                self.drag = None
        if ev.type == pygame.MOUSEMOTION and self.pan is not None:
            mx, my = ev.pos
            px, py, cx, cy = self.pan
            self.cam[0] = cx - (mx - px) / self.scale
            self.cam[1] = cy + (my - py) / self.scale
        return True

    def finish_select(self, pos):
        x0, y0 = self.drag
        x1, y1 = pos
        shift = pygame.key.get_mods() & pygame.KMOD_SHIFT
        if abs(x1 - x0) < 4 and abs(y1 - y0) < 4:
            wx, wy = self.s2w(x1, y1)
            u = self.unit_at(wx, wy, self.side)
            now = pygame.time.get_ticks()
            if u and self.last_click[1] is u and now - self.last_click[0] < 350:   # 双击：选同类型
                picked = [o for o in self.world.units if o.owner == self.side and o.type is u.type]
            else:
                picked = [u] if u else []
            self.last_click = (now, u)
        else:
            (ax, ay), (bx, by) = self.s2w(x0, y0), self.s2w(x1, y1)
            ax, bx = min(ax, bx), max(ax, bx)
            ay, by = min(ay, by), max(ay, by)
            picked = [u for u in self.world.units
                      if u.owner == self.side and ax - u.r <= u.x <= bx + u.r and ay - u.r <= u.y <= by + u.r]
        if shift:
            have = {u.id for u in self.selected}
            self.selected += [u for u in picked if u.id not in have]
        else:
            self.selected = picked

    def key(self, ev):
        k = ev.key
        if k == pygame.K_SPACE:
            self.paused = not self.paused
        elif k == pygame.K_PERIOD:
            self.paused = True
            self.world.step()
        elif k in (pygame.K_PLUS, pygame.K_EQUALS, pygame.K_KP_PLUS):
            self.speed = min(8.0, self.speed * 2)
        elif k in (pygame.K_MINUS, pygame.K_KP_MINUS):
            self.speed = max(0.125, self.speed / 2)
        elif k == pygame.K_h:
            self.world.hold(self.alive_selected())
        elif k == pygame.K_s:
            self.world.stop(self.alive_selected())
        elif k == pygame.K_TAB:
            self.side = 2 if self.side == 1 else 1
            self.selected = []
            self.flash(f"现在操控：{'蓝方（玩家 1）' if self.side == 1 else '红方（玩家 2）'}")
        elif k == pygame.K_q:
            self.tool = "spawn"
        elif k == pygame.K_w:
            self.tool = "pylon"
        elif k == pygame.K_e:
            self.tool = "erase"
        elif k == pygame.K_ESCAPE:
            self.tool = "select"
        elif k == pygame.K_p:
            self.show_path = not self.show_path
        elif k == pygame.K_r:
            self.show_debug = not self.show_debug
        elif k == pygame.K_g:
            self.show_grid = not self.show_grid
        elif k == pygame.K_m:
            self.show_mesh = not self.show_mesh
            if self.terrain is None:
                self.flash("平地没有导航网格（F9 切到真实地图）")
        elif k == pygame.K_F5:
            self.clear()
            self.flash("已清空")
        elif k == pygame.K_F6:
            self.preset_wall(2)
        elif k == pygame.K_F7:
            self.preset_wall(4)
        elif k == pygame.K_F8:
            self.preset_hold_block()
        elif k == pygame.K_F9:
            i = MAPS.index(self.map_name)
            self.load_map(MAPS[(i + 1) % len(MAPS)])
        elif pygame.K_1 <= k <= pygame.K_9:
            i = k - pygame.K_1
            if i < len(SPAWN_TYPES):
                self.spawn_type = SPAWN_TYPES[i]
                self.tool = "spawn"
        return True

    # ---------- 面板 ----------
    def panel_rows(self):
        rows = [("title", f"地图（F9）"), ("map", None, self.map_name or "平地 48x32")]
        rows.append(("title", "工具"))
        for t, label in (("select", "选择 / 指令  Esc"), ("spawn", "放单位  Q"), ("pylon", "放水晶塔  W"),
                         ("erase", "删除  E")):
            rows.append(("tool", t, label))
        rows.append(("title", "阵营（Tab）"))
        rows.append(("side", 1, "蓝方 玩家 1"))
        rows.append(("side", 2, "红方 玩家 2"))
        rows.append(("title", "单位类型（1~9）"))
        for i, t in enumerate(SPAWN_TYPES):
            ut = TYPES[t]
            pp = "  推挤1" if ut.allied_pp else ""
            rows.append(("unit", t, f"{(str(i + 1) + ' ') if i < 9 else '  '}{NAMES_ZH[t]}  r{ut.radius:g} v{ut.speed:.2f}{pp}"))
        rows.append(("title", "预设场景"))
        for key, label in (("F5", "F5 清空"), ("F6", "F6 2 格缺口墙"), ("F7", "F7 4 格缺口墙"), ("F8", "F8 Hold 方阵"),
                           ("F9", "F9 切换地图")):
            rows.append(("preset", key, label))
        return rows

    def panel_click(self, mx, my):
        y = 10
        for row in self.panel_rows():
            h = 26 if row[0] == "title" else 22
            if y <= my < y + h:
                if row[0] == "tool":
                    self.tool = row[1]
                elif row[0] == "side":
                    if self.side != row[1]:
                        self.side, self.selected = row[1], []
                elif row[0] == "unit":
                    self.spawn_type, self.tool = row[1], "spawn"
                elif row[0] in ("preset", "map"):
                    key = "F9" if row[0] == "map" else row[1]
                    self.key(pygame.event.Event(pygame.KEYDOWN, key={"F5": pygame.K_F5, "F6": pygame.K_F6,
                                                                     "F7": pygame.K_F7, "F8": pygame.K_F8,
                                                                     "F9": pygame.K_F9}[key]))
                return
            y += h

    # ---------- 绘制 ----------
    def draw(self):
        sc = self.screen
        sc.fill(BG)
        sw, sh = sc.get_size()
        tl = self.w2s(0, self.map_h)
        size = (self.map_w * self.scale, self.map_h * self.scale)
        if self.terrain is not None and getattr(self, "_terrain_base", None) is not None:
            if self._terrain_img is None or self._terrain_img[0] != self.scale:
                self._terrain_img = (self.scale, pygame.transform.scale(
                    self._terrain_base, (max(1, int(size[0])), max(1, int(size[1])))))
            sc.blit(self._terrain_img[1], tl)
        else:
            pygame.draw.rect(sc, (30, 33, 38), (tl[0], tl[1], size[0], size[1]))
        if self.show_grid and self.scale >= 12:
            for gx in range(self.map_w + 1):
                a, b = self.w2s(gx, 0), self.w2s(gx, self.map_h)
                pygame.draw.line(sc, GRID, a, b, 1)
            for gy in range(self.map_h + 1):
                a, b = self.w2s(0, gy), self.w2s(self.map_w, gy)
                pygame.draw.line(sc, GRID, a, b, 1)
        pygame.draw.rect(sc, (90, 94, 102), (tl[0], tl[1], size[0], size[1]), 2)
        if self.show_mesh and self.terrain is not None:
            m = self.terrain.mesh
            P = m.P
            for t, v in enumerate(m.tv):
                for i in range(3):
                    n = m.tn[t][i]
                    if n != -1 and n < t:
                        continue
                    a, b = self.w2s(*P[v[(i + 1) % 3]]), self.w2s(*P[v[(i + 2) % 3]])
                    pygame.draw.line(sc, (255, 140, 30) if n == -1 else (70, 130, 200), a, b, 1)
        for px, py in self.pylons:
            a = self.w2s(px - 1, py + 1)
            pygame.draw.rect(sc, WALL, (a[0], a[1], 2 * self.scale, 2 * self.scale))
            pygame.draw.rect(sc, (80, 84, 92), (a[0], a[1], 2 * self.scale, 2 * self.scale), 1)
        sel_ids = {u.id for u in self.selected}
        if self.show_path:
            for u in self.world.units:
                if u.moving and u.path and (u.id in sel_ids or len(sel_ids) == 0):
                    pts = [self.w2s(u.x, u.y)] + [self.w2s(*p) for p in u.path]
                    pygame.draw.lines(sc, (90, 220, 110) if u.state == MOVE else (80, 200, 200), False, pts, 1)
                    if u.goal:
                        pygame.draw.circle(sc, (90, 220, 110), self.w2s(*u.goal), 3)
        for u in self.world.units:
            c = self.w2s(u.x, u.y)
            rr = max(2, u.r * self.scale)
            pygame.draw.circle(sc, OWNER_COL[u.owner], c, rr)
            if self.show_debug:
                ring = STATE_COL.get(u.state)
                if ring:
                    pygame.draw.circle(sc, ring, c, rr, 2 if rr > 3 else 1)
                if u.state in (IDLE, HOLD) and math.hypot(u.x - u.home[0], u.y - u.home[1]) > 0.05:
                    pygame.draw.line(sc, (80, 230, 230), c, self.w2s(*u.home), 1)
            if u.id in sel_ids:
                pygame.draw.circle(sc, (90, 255, 120), c, rr + 3, 2)
        if self.marker and pygame.time.get_ticks() - self.marker[2] < 600:
            pygame.draw.circle(sc, (90, 255, 120), self.w2s(self.marker[0], self.marker[1]), 8, 2)
        if self.drag is not None:
            mx, my = pygame.mouse.get_pos()
            r = pygame.Rect(min(self.drag[0], mx), min(self.drag[1], my), abs(mx - self.drag[0]), abs(my - self.drag[1]))
            pygame.draw.rect(sc, (90, 255, 120), r, 1)
        mx, my = pygame.mouse.get_pos()
        if mx > PANEL_W:
            wx, wy = self.s2w(mx, my)
            if self.tool == "pylon":
                cx, cy = self.pylon_cell(wx, wy)
                a = self.w2s(cx - 1, cy + 1)
                pygame.draw.rect(sc, (200, 200, 120), (a[0], a[1], 2 * self.scale, 2 * self.scale), 1)
            elif self.tool == "spawn":
                pygame.draw.circle(sc, OWNER_COL[self.side], (mx, my), max(2, TYPES[self.spawn_type].radius * self.scale), 1)
        self.draw_panel(sh)
        self.draw_hud(sw, sh)
        pygame.display.flip()

    def draw_panel(self, sh):
        sc = self.screen
        pygame.draw.rect(sc, (32, 35, 40), (0, 0, PANEL_W, sh))
        y = 10
        for row in self.panel_rows():
            if row[0] == "title":
                sc.blit(self.font_big.render(row[1], True, (200, 205, 215)), (12, y + 2))
                y += 26
                continue
            active = (row[0] == "tool" and self.tool == row[1]) or (row[0] == "side" and self.side == row[1]) or \
                     (row[0] == "unit" and self.spawn_type == row[1]) or row[0] == "map"
            if active:
                pygame.draw.rect(sc, (55, 62, 75), (6, y, PANEL_W - 12, 21), border_radius=4)
            col = OWNER_COL[row[1]] if row[0] == "side" else (225, 228, 235)
            sc.blit(self.font.render(row[2], True, col), (16, y + 1))
            y += 22

    def draw_hud(self, sw, sh):
        sc = self.screen
        w = self.world
        n_move = sum(1 for u in w.units if u.state == MOVE)
        lines = [f"loop {w.loop}   游戏时间 {w.loop / 16:.1f}s   速度 x{self.speed:g}{'   [暂停]' if self.paused else ''}",
                 f"单位 {len(w.units)}（移动中 {n_move}）   已选 {len(self.alive_selected())}   水晶塔 {len(self.pylons)}"
                 + (f"   导航网格 {len(self.terrain.mesh.tv)} 个三角形" if self.terrain is not None else "")]
        if self.selected:
            u = self.selected[0]
            lines.append(f"首个选中：{NAMES_ZH.get(u.type.name, u.type.name)}  状态 {u.state}  "
                         f"({u.x:.2f}, {u.y:.2f})  卡住计数 {u.stuck}")
        lines.append("左键框选  右键移动  H 坚守  S 停止  Tab 换阵营  空格 暂停  . 单步  +/- 速度  P 路径  R 状态  M 导航网格  F9 换地图  滚轮缩放  中键平移")
        lines.append("圈色：白=移动  黄=Hold  青=回位中   青线=被推开后离原位   绿线=路径   网格里橙线=地形边界（约束边）")
        for i, t in enumerate(lines):
            sc.blit(self.font.render(t, True, (215, 218, 225)), (PANEL_W + 12, sh - 22 * (len(lines) - i) - 6))
        if self.msg and pygame.time.get_ticks() - self.msg_t < 4000:
            sc.blit(self.font_big.render(self.msg, True, (255, 230, 120)), (PANEL_W + 12, 10))

    # ---------- 主循环 ----------
    def run(self, max_frames=None, script=None):
        frame = 0
        running = True
        while running:
            dt = self.clock.tick(60) / 1000.0
            for ev in pygame.event.get():
                running = self.handle(ev) and running
            if script:
                script(self, frame)
            if not self.paused:
                self.acc += dt * LOOPS_PER_SEC * self.speed
                n = 0
                while self.acc >= 1.0 and n < 40:
                    self.world.step()
                    self.acc -= 1.0
                    n += 1
                if n >= 40:
                    self.acc = 0.0   # 算不过来时丢弃积压，避免越积越多
            self.draw()
            frame += 1
            if max_frames and frame >= max_frames:
                break
        pygame.quit()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--map", default=None, choices=[m for m in MAPS if m])
    Sandbox(ap.parse_args().map).run()
