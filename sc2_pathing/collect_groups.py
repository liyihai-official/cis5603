r"""
多群组寻路/推挤实验采集：每个场景由若干"群组"组成，每组有自己的单位类型、初始网格、指令（move / hold / 无）。
每个 move 群组各发一条群体指令（等同于分别框选右键）。

验证视频里关于推挤的说法：
  - 两个单位都在动时，快的被推开得比慢的多
  - 闲置单位会被推开，且不会自动回到原位
  - Hold 的单位原则上不能被穿过，但硬挤能挤开一点
  - 快单位会自然绕开/超过慢单位

对照设计：小狗（速度 4.13）vs 陆战队员（速度 3.15），碰撞半径都是 0.375，主要差别只在速度。

用法：
    .\.venv\Scripts\python.exe sc2_pathing\collect_groups.py --list
    .\.venv\Scripts\python.exe sc2_pathing\collect_groups.py --scenario cross_speed
"""

import argparse
import csv
import json
import math
import sys
import time
from pathlib import Path

import numpy as np
from s2clientprotocol import raw_pb2 as raw_pb
from s2clientprotocol import sc2api_pb2 as sc_pb
from sc2 import maps
from sc2.bot_ai import BotAI
from sc2.data import Difficulty, Race
from sc2.ids.ability_id import AbilityId
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.main import run_game
from sc2.player import Bot, Computer
from sc2.position import Point2

OUT_DIR = Path(__file__).resolve().parent / "data_groups"

# 速度比 4.13 / 3.15 ≈ 1.31：交叉场景里两组离中心的距离按速度比放，让它们同时到达中心
SCENARIOS = {
    "cross_speed": dict(
        desc="交叉：8 只小狗向东、8 个陆战队员向北，同时到达中心（快 vs 慢，同半径）",
        groups=[
            dict(name="ling_E", unit=U.ZERGLING, grid=(4, 2, 0.8), spawn=(-10.5, 0), target=(10.5, 0), cmd="move"),
            dict(name="marine_N", unit=U.MARINE, grid=(2, 4, 0.8), spawn=(0, -8), target=(0, 8), cmd="move"),
        ],
    ),
    "cross_same": dict(
        desc="交叉对照：8 只小狗向东、8 只小狗向北（同速同半径）",
        groups=[
            dict(name="ling_E", unit=U.ZERGLING, grid=(4, 2, 0.8), spawn=(-10.5, 0), target=(10.5, 0), cmd="move"),
            dict(name="ling_N", unit=U.ZERGLING, grid=(2, 4, 0.8), spawn=(0, -10.5), target=(0, 10.5), cmd="move"),
        ],
    ),
    "overtake": dict(
        desc="超车：同一条线上，4 个陆战队员在前、4 只小狗在后，同向去同一目标",
        groups=[
            dict(name="marine_E", unit=U.MARINE, grid=(4, 1, 0.8), spawn=(-7, 0), target=(12, 0), cmd="move"),
            dict(name="ling_E", unit=U.ZERGLING, grid=(4, 1, 0.8), spawn=(-11, 0), target=(12, 0), cmd="move"),
        ],
    ),
    # 1 对 1 迎面：两条路线横向错开 0.3 格（小于两者半径和 0.75），必然发生接触；按速度比放起点让两者在中心相遇
    "duel_speed": dict(
        desc="迎面 1v1：1 只小狗向东、1 个陆战队员向西，横向错开 0.3（快 vs 慢，同半径）",
        groups=[
            dict(name="ling_E", unit=U.ZERGLING, grid=(1, 1, 0), spawn=(-8, 0), target=(8, 0), cmd="move"),
            dict(name="marine_W", unit=U.MARINE, grid=(1, 1, 0), spawn=(6.1, 0.3), target=(-10, 0.3), cmd="move"),
        ],
    ),
    "duel_same": dict(
        desc="迎面 1v1 对照：两只小狗迎面，横向错开 0.3（同速同半径）",
        groups=[
            dict(name="ling_E", unit=U.ZERGLING, grid=(1, 1, 0), spawn=(-8, 0), target=(8, 0), cmd="move"),
            dict(name="ling_W", unit=U.ZERGLING, grid=(1, 1, 0), spawn=(8, 0.3), target=(-8, 0.3), cmd="move"),
        ],
    ),
    # 堵口：x=0 处一堵水晶塔墙，正中留 2 格宽缺口，缺口里放守口单位；小狗必须穿过缺口
    # 2 个陆战队员（直径 0.75）站在缺口里只剩约 0.5 的空隙，小狗（直径 0.75）挤不过去
    # 2 个狂热者（半径 0.5，直径 1.0）正好把 2 格缺口完全堵死
    "hold_choke_marine": dict(
        desc="堵口：2 个 Hold 的陆战队员守 2 格缺口，8 只小狗要穿过",
        wall=True,
        groups=[
            dict(name="ling_E", unit=U.ZERGLING, grid=(4, 2, 0.8), spawn=(-10, 0), target=(10, 0), cmd="move"),
            dict(name="marine_hold", unit=U.MARINE, grid=(1, 2, 1.0), spawn=(0, 0), target=None, cmd="hold"),
        ],
    ),
    "idle_choke_marine": dict(
        desc="堵口对照：2 个闲置陆战队员站在 2 格缺口里，8 只小狗要穿过",
        wall=True,
        groups=[
            dict(name="ling_E", unit=U.ZERGLING, grid=(4, 2, 0.8), spawn=(-10, 0), target=(10, 0), cmd="move"),
            dict(name="marine_idle", unit=U.MARINE, grid=(1, 2, 1.0), spawn=(0, 0), target=None, cmd=None),
        ],
    ),
    "hold_choke_zealot": dict(
        desc="堵口：2 个 Hold 的狂热者完全堵死 2 格缺口，8 只小狗要穿过",
        wall=True,
        groups=[
            dict(name="ling_E", unit=U.ZERGLING, grid=(4, 2, 0.8), spawn=(-10, 0), target=(10, 0), cmd="move"),
            dict(name="zealot_hold", unit=U.ZEALOT, grid=(1, 2, 1.0), spawn=(0, 0), target=None, cmd="hold"),
        ],
    ),
    "idle_choke_zealot": dict(
        desc="堵口对照：2 个闲置狂热者完全堵住 2 格缺口，8 只小狗要穿过",
        wall=True,
        groups=[
            dict(name="ling_E", unit=U.ZERGLING, grid=(4, 2, 0.8), spawn=(-10, 0), target=(10, 0), cmd="move"),
            dict(name="zealot_idle", unit=U.ZEALOT, grid=(1, 2, 1.0), spawn=(0, 0), target=None, cmd=None),
        ],
    ),
    # 大单位挤 Hold：4 格缺口，4 个狂热者（直径 1.0）排成一列正好堵死
    "hold4_ultralisk": dict(
        desc="大单位挤 Hold：1 只雷兽要穿过 4 个 Hold 狂热者堵死的 4 格缺口",
        wall=4,
        groups=[
            dict(name="ultra_E", unit=U.ULTRALISK, grid=(1, 1, 0), spawn=(-10, 0), target=(10, 0), cmd="move"),
            dict(name="zealot_hold", unit=U.ZEALOT, grid=(1, 4, 1.0), spawn=(0, 0), target=None, cmd="hold"),
        ],
    ),
    "hold4_thor": dict(
        desc="大单位挤 Hold：1 台雷神要穿过 4 个 Hold 狂热者堵死的 4 格缺口",
        wall=4,
        groups=[
            dict(name="thor_E", unit=U.THOR, grid=(1, 1, 0), spawn=(-10, 0), target=(10, 0), cmd="move"),
            dict(name="zealot_hold", unit=U.ZEALOT, grid=(1, 4, 1.0), spawn=(0, 0), target=None, cmd="hold"),
        ],
    ),
    "hold4_lings24": dict(
        desc="数量挤 Hold：24 只小狗要穿过 4 个 Hold 狂热者堵死的 4 格缺口",
        wall=4,
        groups=[
            dict(name="ling_E", unit=U.ZERGLING, grid=(6, 4, 0.8), spawn=(-10, 0), target=(10, 0), cmd="move"),
            dict(name="zealot_hold", unit=U.ZEALOT, grid=(1, 4, 1.0), spawn=(0, 0), target=None, cmd="hold"),
        ],
    ),
    "idle4_ultralisk": dict(
        desc="对照：1 只雷兽穿过 4 个闲置狂热者堵住的 4 格缺口",
        wall=4,
        groups=[
            dict(name="ultra_E", unit=U.ULTRALISK, grid=(1, 1, 0), spawn=(-10, 0), target=(10, 0), cmd="move"),
            dict(name="zealot_idle", unit=U.ZEALOT, grid=(1, 4, 1.0), spawn=(0, 0), target=None, cmd=None),
        ],
    ),
    "idle_push": dict(
        desc="推闲置：8 只小狗向东穿过 3x3 的闲置陆战队员方阵（无指令）",
        groups=[
            dict(name="ling_E", unit=U.ZERGLING, grid=(4, 2, 0.8), spawn=(-10, 0), target=(10, 0), cmd="move"),
            dict(name="marine_idle", unit=U.MARINE, grid=(3, 3, 0.8), spawn=(0, 0), target=None, cmd=None),
        ],
    ),
    "hold_push": dict(
        desc="推 Hold：同上，但陆战队员方阵处于 Hold 状态",
        groups=[
            dict(name="ling_E", unit=U.ZERGLING, grid=(4, 2, 0.8), spawn=(-10, 0), target=(10, 0), cmd="move"),
            dict(name="marine_hold", unit=U.MARINE, grid=(3, 3, 0.8), spawn=(0, 0), target=None, cmd="hold"),
        ],
    ),
}

# 用于摆放起点的名义速度（Faster 速度下的数值，Liquipedia），实际速度以记录数据为准
NOMINAL_SPEED = {"REAPER": 5.25, "ZERGLING": 4.13, "GHOST": 3.94, "BANELING": 3.5, "MARINE": 3.15,
                 "SCV": 3.94, "PROBE": 3.94, "DRONE": 3.94}


def make_duel(a: str, b: str, offset: float) -> tuple[str, dict]:
    """A 从西向东、B 从东向西，路线横向错开 offset；起点距中心按速度比放，让两者同时到达中心。"""
    va, vb = NOMINAL_SPEED[a], NOMINAL_SPEED[b]
    vmax = max(va, vb)
    da, db = 8 * va / vmax, 8 * vb / vmax
    name = f"duelx_{a.lower()}_{b.lower()}_o{offset:g}"
    return name, dict(
        desc=f"迎面 1v1：{a}（东行）vs {b}（西行），横向错开 {offset:g}",
        groups=[
            dict(name=f"{a.lower()}_E", unit=U[a], grid=(1, 1, 0), spawn=(-da, 0), target=(8, 0), cmd="move"),
            dict(name=f"{b.lower()}_W", unit=U[b], grid=(1, 1, 0), spawn=(db, offset), target=(-8, offset), cmd="move"),
        ],
    )


# 守口单位排列：正好把 4 格缺口堵死（半径 0.5 → 4 个；半径 1.0 → 2 个）
HOLDER_GRID = {"ZEALOT": (1, 4, 1.0), "THOR": (1, 2, 2.0), "ULTRALISK": (1, 2, 2.0), "ARCHON": (1, 2, 2.0)}


def make_squeeze(unit: str, holder: str = "ZEALOT") -> tuple[str, dict]:
    """任意 1 个单位去挤 4 格缺口里 Hold 的守口单位（默认 4 个狂热者，直径 1.0 × 4 正好堵死）。"""
    grid = HOLDER_GRID[holder]
    suffix = "" if holder == "ZEALOT" else f"_vs_{holder.lower()}"
    return f"squeeze_{unit.lower()}{suffix}", dict(
        desc=f"挤 Hold：1 个 {unit} 要穿过 {grid[1]} 个 Hold {holder} 堵死的 4 格缺口",
        wall=4,
        groups=[
            dict(name=f"{unit.lower()}_E", unit=U[unit], grid=(1, 1, 0), spawn=(-10, 0), target=(10, 0), cmd="move"),
            dict(name=f"{holder.lower()}_hold", unit=U[holder], grid=grid, spawn=(0, 0), target=None, cmd="hold"),
        ],
    )


def make_formation(cols: int, rows: int, sp: float, unit: str = "ZERGLING") -> tuple[str, dict]:
    """阵型阈值扫描：一组单位按 cols×rows、间距 sp 排开，群体移动到正东 20 格（目标在包围盒外）。"""
    return f"form_{unit.lower()}_{cols}x{rows}_sp{sp:g}", dict(
        desc=f"阵型：{cols}x{rows} 个 {unit}，间距 {sp:g}，群体移动到 20 格外",
        groups=[dict(name=f"{unit.lower()}_E", unit=U[unit], grid=(cols, rows, sp), spawn=(-10, 0), target=(10, 0),
                     cmd="move")],
    )


def make_trip(map_key: str, x0, y0, x1, y1, unit: str = "ZERGLING", cols: int = 4, rows: int = 2,
              count_tag: bool = False) -> tuple[str, dict]:
    """真实地图上的长距离移动：一组单位在绝对坐标 (x0,y0) 排开，群体移动到 (x1,y1)。
    count_tag：数量梯度实验用，名字改成 count_<图>_<单位>_n<数量>_<坐标>，不和 trip_ 混在一起。"""
    coords = f"{int(x0)}_{int(y0)}_{int(x1)}_{int(y1)}"
    name = (f"count_{map_key}_{unit.lower()}_n{cols * rows}_{coords}" if count_tag
            else f"trip_{map_key}_{unit.lower()}_{coords}")
    return name, dict(
        desc=f"{map_key}：{cols}x{rows} 个 {unit} 从 ({x0:g},{y0:g}) 移动到 ({x1:g},{y1:g})",
        absolute=True, map_key=map_key,
        groups=[dict(name=f"{unit.lower()}_trip", unit=U[unit], grid=(cols, rows, 2 * TYPES_R.get(unit, 0.375) + 0.05),
                     spawn=(x0, y0), target=(x1, y1), cmd="move")],
    )


TYPES_R = {"ZERGLING": 0.375, "MARINE": 0.375, "ZEALOT": 0.5, "ROACH": 0.5, "ULTRALISK": 1.0, "THOR": 1.0,
           "STALKER": 0.625, "HELLION": 0.625, "SIEGETANK": 0.875}


def make_mixed(map_key: str, x0, y0, x1, y1) -> tuple[str, dict]:
    """混编部队：8 小狗 + 4 蟑螂 + 1 雷兽，一条移动指令（joint）一起下。蟑螂、雷兽排在小狗后面（远离目标的一侧）。"""
    dx, dy = x1 - x0, y1 - y0
    L = (dx * dx + dy * dy) ** 0.5
    bx, by = -dx / L, -dy / L
    return f"trip_{map_key}_mixed_{int(x0)}_{int(y0)}_{int(x1)}_{int(y1)}", dict(
        desc=f"{map_key}：混编 8 小狗 + 4 蟑螂 + 1 雷兽，一条指令从 ({x0:g},{y0:g}) 到 ({x1:g},{y1:g})",
        absolute=True, map_key=map_key,
        groups=[
            dict(name="ling", unit=U.ZERGLING, grid=(4, 2, 0.8), spawn=(x0, y0), target=(x1, y1), cmd="move", joint="army"),
            dict(name="roach", unit=U.ROACH, grid=(2, 2, 1.05), spawn=(x0 + bx * 2.6, y0 + by * 2.6), target=(x1, y1),
                 cmd="move", joint="army"),
            dict(name="ultra", unit=U.ULTRALISK, grid=(1, 1, 0), spawn=(x0 + bx * 5.4, y0 + by * 5.4), target=(x1, y1),
                 cmd="move", joint="army"),
        ],
    )


def make_choke(map_key: str, cx, cy, nx, ny, width, kind) -> tuple[str, dict]:
    """坡口/窄口交互。c = 窄口中心，n = 穿过窄口的方向（单位向量），width = 窄口宽度。
    kind: hold  —— 狂热者 Hold 横排堵住窄口，8 只小狗要穿过
          idle  —— 同上但狂热者闲置
          headon —— 两队各 8 只小狗从两侧同时穿过窄口（同一阵营）"""
    tx, ty = -ny, nx
    m = max(1, math.ceil(width / 1.0 - 1e-6))   # 狂热者直径 1.0，排满整个窄口宽度
    groups = [dict(name="ling_A", unit=U.ZERGLING, grid=(4, 2, 0.8), spawn=(cx - nx * 8, cy - ny * 8),
                   target=(cx + nx * 8, cy + ny * 8), cmd="move")]
    if kind in ("hold", "idle"):
        for k in range(m):
            off = (k - (m - 1) / 2) * 1.0
            groups.append(dict(name=f"zealot_{kind}", unit=U.ZEALOT, grid=(1, 1, 0),
                               spawn=(cx + tx * off, cy + ty * off), target=None, cmd="hold" if kind == "hold" else None))
    else:
        groups.append(dict(name="ling_B", unit=U.ZERGLING, grid=(4, 2, 0.8), spawn=(cx + nx * 8, cy + ny * 8),
                           target=(cx - nx * 8, cy - ny * 8), cmd="move"))
    return f"choke_{map_key}_{kind}_{int(cx)}_{int(cy)}", dict(
        desc=f"{map_key}：窄口 ({cx:g},{cy:g}) 宽 {width:.1f}，{ {'hold': 'Hold 狂热者堵口', 'idle': '闲置狂热者堵口', 'headon': '两队小狗对穿'}[kind]}",
        absolute=True, map_key=map_key, choke=dict(c=[cx, cy], n=[nx, ny], width=width), groups=groups)

SETTLE_LOOPS = 16
IDLE_END_LOOPS = 32
POST_LOOPS = 96  # 移动单位全部停下后再观察 6 游戏秒，看被推开的单位会不会回位
MAX_LOOPS = 1200


def grid_points(center: Point2, grid):
    cols, rows, sp = grid
    x0 = center.x - (cols - 1) * sp / 2
    y0 = center.y - (rows - 1) * sp / 2
    return [Point2((x0 + i * sp, y0 + j * sp)) for j in range(rows) for i in range(cols)]


class GroupRecorder(BotAI):
    def __init__(self, name: str, cfg: dict, seed):
        super().__init__()
        self.name, self.cfg, self.seed = name, cfg, seed
        self.phase = "spawn"
        self.rows = []
        self.settle = 0
        self.idle_streak = 0
        self.post = 0
        self.tag_group = {}
        self.meta = {}

    async def on_start(self):
        self.client.game_step = 1
        c = self.game_info.map_center
        # absolute：spawn/target 直接是地图坐标（真实地图用）
        self.origin = Point2((0, 0)) if self.cfg.get("absolute") else Point2((round(c.x), round(c.y)))
        for g in self.cfg["groups"]:
            g["_center"] = self.origin + Point2(g["spawn"])
            g["_points"] = grid_points(g["_center"], g["grid"])
            g["_target"] = self.origin + Point2(g["target"]) if g["target"] else None
        self.types = {g["unit"] for g in self.cfg["groups"]}
        # 墙：x = 原点，水晶塔 2x2，缺口居中，两侧各 6 个水晶塔。wall=True 或 2 → 2 格缺口（与 collect.py 的 choke 相同），wall=4 → 4 格
        gap = self.cfg.get("wall")
        gap = 2 if gap is True else gap
        self.wall_points = ([Point2((self.origin.x, self.origin.y + s * (gap / 2 + 1 + 2 * j)))
                             for s in (-1, 1) for j in range(6)] if gap else [])

    def tracked(self):
        return self.units.filter(lambda u: u.type_id in self.types)

    def record(self, loop):
        for u in self.tracked():
            self.rows.append((loop, u.tag, self.tag_group.get(u.tag, ""), u.type_id.name,
                              round(u.position.x, 4), round(u.position.y, 4), round(u.facing, 4),
                              u.radius, int(u.is_idle)))

    async def raw(self, ability, tags, target=None):
        c = raw_pb.ActionRawUnitCommand(ability_id=ability.value, unit_tags=sorted(tags))
        if target is not None:
            c.target_world_space_pos.x, c.target_world_space_pos.y = target.x, target.y
        await self.client._execute(action=sc_pb.RequestAction(
            actions=[sc_pb.Action(action_raw=raw_pb.ActionRaw(unit_command=c))]))

    async def on_step(self, iteration: int):
        if self.phase == "done":
            return
        loop = self.state.game_loop
        groups = self.cfg["groups"]

        if self.phase == "spawn":
            cmds = [[g["unit"], 1, p, 1] for g in groups for p in g["_points"]]
            cmds += [[U.PYLON, 1, p, 1] for p in self.wall_points]
            await self.client.debug_create_unit(cmds)
            self.meta["spawn_loop"] = loop
            self.phase = "settle"
            return

        self.record(loop)
        units = self.tracked()

        if self.phase == "settle":
            need = {}
            for g in groups:
                need[g["unit"]] = need.get(g["unit"], 0) + len(g["_points"])
            pylons_ok = self.structures(U.PYLON).amount >= len(self.wall_points)
            if pylons_ok and all(units.of_type(t).amount >= n for t, n in need.items()):
                self.settle += 1
            if self.settle < SETTLE_LOOPS:
                return
            # 按"类型相同且离出生中心最近"给每个单位分组
            for u in units:
                cand = [g for g in groups if g["unit"] == u.type_id]
                self.tag_group[u.tag] = min(cand, key=lambda g: u.distance_to(g["_center"]))["name"]
            done_joint, done_name = set(), set()
            for g in groups:
                if g["name"] in done_name:
                    continue
                done_name.add(g["name"])
                if g.get("joint"):
                    # 混编：同一个 joint 的所有群组合成一条指令（等同于一起框选后右键）
                    if g["joint"] in done_joint:
                        continue
                    done_joint.add(g["joint"])
                    names = {x["name"] for x in groups if x.get("joint") == g["joint"]}
                    tags = [t for t, n in self.tag_group.items() if n in names]
                else:
                    tags = [t for t, n in self.tag_group.items() if n == g["name"]]
                if g["cmd"] == "move":
                    await self.raw(AbilityId.MOVE_MOVE, tags, g["_target"])
                elif g["cmd"] == "hold":
                    await self.raw(AbilityId.HOLDPOSITION_HOLD, tags)
            self.meta.update(
                command_loop=loop,
                start_positions={str(u.tag): [u.position.x, u.position.y] for u in units},
                tag_group={str(t): n for t, n in self.tag_group.items()},
            )
            self.phase = "moving"
            return

        movers = [u for u in units if self.tag_group.get(u.tag) in
                  {g["name"] for g in groups if g["cmd"] == "move"}]
        if self.phase == "moving":
            self.idle_streak = self.idle_streak + 1 if all(u.is_idle for u in movers) else 0
            if self.idle_streak >= IDLE_END_LOOPS:
                self.meta["movers_idle_loop"] = loop - IDLE_END_LOOPS
                self.phase = "post"
            elif loop - self.meta["command_loop"] >= MAX_LOOPS:
                self.meta["movers_idle_loop"] = None
                self.phase = "post"
            return

        if self.phase == "post":
            self.post += 1
            if self.post >= POST_LOOPS:
                self.meta["end_loop"] = loop
                self.save()
                self.phase = "done"
                await self.client.leave()

    def unit_attributes(self, t) -> list[str]:
        # 游戏数据里的单位属性（Light / Armored / Biological / Mechanical / Massive ...）
        try:
            return [getattr(a, "name", str(a)) for a in self.game_data.units[t.value].attributes]
        except Exception as e:  # noqa: BLE001
            return [f"<error: {e}>"]

    def save(self):
        OUT_DIR.mkdir(parents=True, exist_ok=True)
        seed_tag = f"s{self.seed}" if self.seed is not None else "srand"
        stem = f"{self.name}_{seed_tag}_{time.strftime('%Y%m%d_%H%M%S')}"
        with open(OUT_DIR / f"{stem}_traj.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["loop", "tag", "group", "type", "x", "y", "facing", "radius", "is_idle"])
            w.writerows(self.rows)
        np.save(OUT_DIR / f"{stem}_pathing.npy", self.game_info.pathing_grid.data_numpy)
        self.meta.update(
            scenario=self.name,
            random_seed=self.seed,
            desc=self.cfg["desc"],
            map=self.game_info.map_name,
            map_key=self.cfg.get("map_key", "Flat64"),
            origin=[self.origin.x, self.origin.y],
            choke=self.cfg.get("choke"),
            groups=[dict(name=g["name"], unit=g["unit"].name, grid=list(g["grid"]), cmd=g["cmd"],
                         joint=g.get("joint"),
                         attributes=self.unit_attributes(g["unit"]),
                         center=[g["_center"].x, g["_center"].y],
                         target=[g["_target"].x, g["_target"].y] if g["_target"] else None)
                    for g in self.cfg["groups"]],
            loops_per_game_second=16,
            pylons=[[p.position.x, p.position.y, p.footprint_radius] for p in self.structures(U.PYLON)],
            wall_x=self.origin.x if self.wall_points else None,
        )
        with open(OUT_DIR / f"{stem}_meta.json", "w", encoding="utf-8") as f:
            json.dump(self.meta, f, ensure_ascii=False, indent=2)
        print(f"[saved] {OUT_DIR / stem}_*  rows={len(self.rows)}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--scenario", default="cross_speed", choices=SCENARIOS)
    ap.add_argument("--duel", nargs=2, metavar=("A", "B"), choices=list(NOMINAL_SPEED),
                    help="任意两种单位的 1v1 迎面，如 --duel ZERGLING MARINE（覆盖 --scenario）")
    ap.add_argument("--offset", type=float, default=0.3, help="--duel 时两条路线的横向错开距离")
    ap.add_argument("--squeeze", metavar="UNIT",
                    help="任意单位挤 4 格缺口里 Hold 的守口单位，如 --squeeze ROACH（覆盖 --scenario）")
    ap.add_argument("--holder", default="ZEALOT", choices=list(HOLDER_GRID), help="--squeeze 时的守口单位")
    ap.add_argument("--formation", nargs=3, metavar=("COLS", "ROWS", "SP"),
                    help="阵型阈值扫描：如 --formation 4 3 1.6（覆盖 --scenario）")
    ap.add_argument("--unit", default="ZERGLING", help="--formation / --trip 时的单位类型")
    ap.add_argument("--trip", nargs=5, metavar=("MAP", "X0", "Y0", "X1", "Y1"),
                    help="真实地图上的长距离移动，如 --trip ThunderbirdLE 29.5 53.5 90.5 99.5（覆盖 --map）")
    ap.add_argument("--grid", nargs=2, type=int, default=[4, 2], metavar=("COLS", "ROWS"), help="--trip 的阵型")
    ap.add_argument("--count-tag", action="store_true", help="--trip 的名字带上数量（count_ 前缀，数量梯度实验用）")
    ap.add_argument("--mixed", nargs=5, metavar=("MAP", "X0", "Y0", "X1", "Y1"),
                    help="混编部队（8 小狗 + 4 蟑螂 + 1 雷兽，一条指令）的长距离移动")
    ap.add_argument("--choke", nargs=7, metavar=("MAP", "CX", "CY", "NX", "NY", "WIDTH", "KIND"),
                    help="窄口交互：KIND = hold / idle / headon")
    ap.add_argument("--seed", type=int, default=None,
                    help="游戏随机种子；不指定时每局随机，同样输入也会得到不同结果")
    ap.add_argument("--map", default="Flat64")
    ap.add_argument("--realtime", action="store_true")
    ap.add_argument("--list", action="store_true")
    args = ap.parse_args()
    if args.list:
        for k, v in SCENARIOS.items():
            print(f"{k:12s} {v['desc']}")
        return
    if args.duel:
        name, cfg = make_duel(*args.duel, args.offset)
    elif args.mixed:
        mk, *xy = args.mixed
        name, cfg = make_mixed(mk, *map(float, xy))
        args.map = mk
    elif args.choke:
        mk, cx, cy, nx, ny, wd, kind = args.choke
        name, cfg = make_choke(mk, float(cx), float(cy), float(nx), float(ny), float(wd), kind)
        args.map = mk
    elif args.trip:
        mk, *xy = args.trip
        name, cfg = make_trip(mk, *map(float, xy), unit=args.unit.upper(), cols=args.grid[0], rows=args.grid[1],
                              count_tag=args.count_tag)
        args.map = mk
    elif args.formation:
        c, r, s = args.formation
        name, cfg = make_formation(int(c), int(r), float(s), args.unit.upper())
    elif args.squeeze:
        name, cfg = make_squeeze(args.squeeze.upper(), args.holder)
    else:
        name, cfg = args.scenario, SCENARIOS[args.scenario]
    run_game(
        maps.get(args.map),
        [Bot(Race.Zerg, GroupRecorder(name, cfg, args.seed)),
         Computer(Race.Terran, Difficulty.VeryEasy)],
        realtime=args.realtime,
        random_seed=args.seed,
    )


if __name__ == "__main__":
    sys.exit(main())
