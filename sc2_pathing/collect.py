r"""
SC2 寻路轨迹采集脚本（ground truth）

在空白平地图上用调试指令刷出单位和障碍，下一条群体移动指令，
逐 game loop 记录所有被测单位的坐标，导出 CSV + 元数据 JSON + 静态寻路网格。

用法（在项目根目录）：
    .\.venv\Scripts\python.exe sc2_pathing\collect.py --scenario choke
    .\.venv\Scripts\python.exe sc2_pathing\collect.py --list
"""

import argparse
import csv
import json
import sys
import time
from pathlib import Path

import numpy as np
from s2clientprotocol import raw_pb2 as raw_pb
from s2clientprotocol import sc2api_pb2 as sc_pb
from sc2 import maps
from sc2.ids.ability_id import AbilityId
from sc2.bot_ai import BotAI
from sc2.data import Difficulty, Race
from sc2.ids.unit_typeid import UnitTypeId
from sc2.main import run_game
from sc2.player import Bot, Computer
from sc2.position import Point2

OUT_DIR = Path(__file__).resolve().parent / "data"

# 所有坐标都是相对地图中心的偏移（单位：格）
# grid = (列数, 行数, 间距)，单位按网格逐个刷出，初始位置可复现
SCENARIOS = {
    "open": dict(
        desc="空地：24 只小狗从左侧网格移动到右侧一点，无障碍",
        unit=UnitTypeId.ZERGLING, grid=(6, 4, 1.0), spawn=(-12, 0), target=(12, 0), wall=False,
    ),
    "choke": dict(
        desc="窄口：中间一堵水晶塔墙，正中留 2 格宽缺口，24 只小狗穿过",
        unit=UnitTypeId.ZERGLING, grid=(6, 4, 1.0), spawn=(-12, 0), target=(12, 0), wall=True,
    ),
    "box_out": dict(
        desc="Magic Box：分散阵型，目标点在包围盒外（预期：保持阵型平移）",
        unit=UnitTypeId.ZERGLING, grid=(4, 3, 2.0), spawn=(-10, 0), target=(10, 0), wall=False,
    ),
    "box_in": dict(
        desc="Magic Box：分散阵型，目标点在包围盒内（预期：向一点汇聚）",
        unit=UnitTypeId.ZERGLING, grid=(4, 3, 2.0), spawn=(-10, 0), target=(-9, 1), wall=False,
    ),
}

SETTLE_LOOPS = 16      # 刷出后等待多少 loop 再下指令（让单位稳定）
IDLE_END_LOOPS = 32    # 全体空闲持续多少 loop 视为结束
MAX_LOOPS = 1200       # 指令后最多记录多少 loop（Faster 速度下约 54 秒）


class Recorder(BotAI):
    def __init__(self, name: str, cfg: dict, mode: str):
        super().__init__()
        self.name = name
        self.cfg = cfg
        self.mode = mode  # "group"：一条指令带全部 unit_tags（等同框选右键）；"individual"：每个单位单独一条
        self.phase = "spawn"
        self.rows = []
        self.settle = 0
        self.idle_streak = 0
        self.cmd_loop = None
        self.meta = {}

    async def on_start(self):
        self.client.game_step = 1  # 每个 game loop 都回调一次，逐帧记录
        c = self.game_info.map_center
        self.origin = Point2((round(c.x), round(c.y)))
        cols, rows, sp = self.cfg["grid"]
        sx, sy = self.cfg["spawn"]
        x0 = self.origin.x + sx - (cols - 1) * sp / 2
        y0 = self.origin.y + sy - (rows - 1) * sp / 2
        self.spawn_points = [Point2((x0 + i * sp, y0 + j * sp)) for j in range(rows) for i in range(cols)]
        self.spawn_center = self.origin + Point2(self.cfg["spawn"])
        self.target = self.origin + Point2(self.cfg["target"])
        # 墙：x = 中心，水晶塔 2x2，y 方向每 2 格一个，k=0 处留空 → 2 格宽缺口
        self.wall_points = (
            [Point2((self.origin.x, self.origin.y + 2 * k)) for k in range(-6, 7) if k != 0]
            if self.cfg["wall"] else []
        )

    def tracked(self):
        return self.units(self.cfg["unit"])

    def record(self, loop):
        for u in self.tracked():
            self.rows.append((loop, u.tag, u.type_id.name, round(u.position.x, 4), round(u.position.y, 4),
                              round(u.facing, 4), u.radius, int(u.is_idle)))

    async def on_step(self, iteration: int):
        if self.phase == "done":
            return
        loop = self.state.game_loop
        cfg = self.cfg

        if self.phase == "spawn":
            cmds = [[cfg["unit"], 1, p, 1] for p in self.spawn_points]
            cmds += [[UnitTypeId.PYLON, 1, p, 1] for p in self.wall_points]
            await self.client.debug_create_unit(cmds)
            self.meta["spawn_loop"] = loop
            self.phase = "settle"
            return

        self.record(loop)
        units = self.tracked()

        if self.phase == "settle":
            pylons_ok = self.structures(UnitTypeId.PYLON).amount >= len(self.wall_points)
            if units.amount >= len(self.spawn_points) and pylons_ok:
                self.settle += 1
            if self.settle >= SETTLE_LOOPS:
                dist = await self.client.query_pathing(self.spawn_center, self.target)
                await self.send_move(units)
                self.cmd_loop = loop
                ordered = sorted(units, key=lambda u: (round(u.position.y, 1), u.position.x))
                self.meta.update(
                    command_loop=loop,
                    query_pathing_distance=dist,
                    unit_index={str(u.tag): i for i, u in enumerate(ordered)},
                    start_positions={str(u.tag): [u.position.x, u.position.y] for u in units},
                )
                self.phase = "moving"
            return

        if self.phase == "moving":
            self.idle_streak = self.idle_streak + 1 if all(u.is_idle for u in units) else 0
            if self.idle_streak >= IDLE_END_LOOPS or loop - self.cmd_loop >= MAX_LOOPS:
                self.meta["end_loop"] = loop
                self.meta["end_reason"] = "idle" if self.idle_streak >= IDLE_END_LOOPS else "max_loops"
                self.save()
                self.phase = "done"
                await self.client.leave()

    async def send_move(self, units):
        # 不用 unit.move()：burnysc2 的 MOVE_MOVE 不在可合并列表里，会被拆成每单位一条指令
        def cmd(tags):
            c = raw_pb.ActionRawUnitCommand(ability_id=AbilityId.MOVE_MOVE.value, unit_tags=tags)
            c.target_world_space_pos.x = self.target.x
            c.target_world_space_pos.y = self.target.y
            return sc_pb.Action(action_raw=raw_pb.ActionRaw(unit_command=c))

        tags = sorted(u.tag for u in units)
        actions = [cmd(tags)] if self.mode == "group" else [cmd([t]) for t in tags]
        await self.client._execute(action=sc_pb.RequestAction(actions=actions))

    def save(self):
        OUT_DIR.mkdir(parents=True, exist_ok=True)
        stem = f"{self.name}_{self.mode}_{time.strftime('%Y%m%d_%H%M%S')}"
        with open(OUT_DIR / f"{stem}_traj.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["loop", "tag", "type", "x", "y", "facing", "radius", "is_idle"])
            w.writerows(self.rows)
        grid = self.game_info.pathing_grid.data_numpy  # [y][x]，开局时的静态网格（不含后刷的水晶塔）
        np.save(OUT_DIR / f"{stem}_pathing.npy", grid)
        pylons = [[p.position.x, p.position.y, p.footprint_radius] for p in self.structures(UnitTypeId.PYLON)]
        self.meta.update(
            scenario=self.name,
            command_mode=self.mode,
            desc=self.cfg["desc"],
            unit=self.cfg["unit"].name,
            map=self.game_info.map_name,
            map_size=[self.game_info.map_size.width, self.game_info.map_size.height],
            playable_area=[self.game_info.playable_area.x, self.game_info.playable_area.y,
                           self.game_info.playable_area.width, self.game_info.playable_area.height],
            origin=[self.origin.x, self.origin.y],
            target=[self.target.x, self.target.y],
            spawn_center=[self.spawn_center.x, self.spawn_center.y],
            grid=list(self.cfg["grid"]),
            pylons=pylons,
            loops_per_game_second=16,
        )
        with open(OUT_DIR / f"{stem}_meta.json", "w", encoding="utf-8") as f:
            json.dump(self.meta, f, ensure_ascii=False, indent=2)
        print(f"[saved] {OUT_DIR / stem}_*  rows={len(self.rows)}  end={self.meta['end_reason']}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--scenario", default="choke", choices=SCENARIOS)
    ap.add_argument("--mode", default="group", choices=["group", "individual"],
                    help="group=一条指令带全部单位（框选右键）；individual=每单位单独下指令")
    ap.add_argument("--map", default="Flat64")
    ap.add_argument("--realtime", action="store_true", help="按真实速度运行（便于肉眼观察）")
    ap.add_argument("--list", action="store_true")
    args = ap.parse_args()
    if args.list:
        for k, v in SCENARIOS.items():
            print(f"{k:8s} {v['desc']}")
        return
    run_game(
        maps.get(args.map),
        [Bot(Race.Zerg, Recorder(args.scenario, SCENARIOS[args.scenario], args.mode)),
         Computer(Race.Terran, Difficulty.VeryEasy)],
        realtime=args.realtime,
    )


if __name__ == "__main__":
    sys.exit(main())
